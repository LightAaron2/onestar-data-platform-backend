#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
此版本slam和视频流可动态传输至前端
本地数据采集后端（FastUMI 简化版）
* 通过 WebSocket 控制开始 / 停止采集
* 采集视频帧 + SLAM 位姿到 HDF5
"""
import cv2, uuid, json, time, logging, threading, signal, os, sys
import h5py, numpy as np
from collections import deque
import matplotlib.pyplot as plt

# ============ ROS2 相关 ============  # ROS2 ADD
import rclpy                     # ROS2 ADD
from rclpy.executors import MultiThreadedExecutor  # ROS2 ADD
from rclpy.qos import QoSProfile                   # ROS2 ADD

from sensor_msgs.msg import Image
from geometry_msgs.msg import PoseStamped

# ============ 基本配置 ============
plt.rcParams['font.family'] = 'Noto Sans CJK JP'
plt.rcParams['axes.unicode_minus'] = False

logging.basicConfig(level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ---------- 采集相关全局状态 ----------
recording_enabled = False
record_lock       = threading.Lock()
h5f = None
img_ds = img_ts_ds = pose_ds = pose_ts_ds = None
_last_record_path = None

# ---------- 退出标志 ----------
exit_flag = False
def signal_handler(sig, _):
    global exit_flag
    logger.warning("收到信号 %s, 即将退出…", sig)
    exit_flag = True
signal.signal(signal.SIGINT,  signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# ---------- SLAM 数据缓存 ----------
slam_buf  = deque(maxlen=200)  # 多留一些
slam_lock = threading.Lock()

# “最新一帧”与条件变量（长轮询、SSE）
_latest_slam = None
_cond        = threading.Condition()

# ========== 运行模式 ==========
# 0: 本地模拟（未启用）  1: ROS1（未启用）  2: ROS2
env = '2'                                           # ROS2 ADD
topic_pose = "/xv_sdk/SN250801DR48FP25001085/pose"  # SLAM话题  ROS2 ADD
topic_rgb  = "/xv_sdk/SN250801DR48FP25001085/rgb/image"  # RGB视频话题  ROS2 ADD
topic_tof = "/xv_sdk/SN250801DR48FP25001085/tof/depth/image_rect_raw"  # TOF 深度图话题  ROS2 ADD

# ========== ROS2 全局上下文 ==========
rclpy_node = None            # ROS2 ADD
rclpy_executor = None        # ROS2 ADD
rclpy_spin_thread = None     # ROS2 ADD
qos_sensor = QoSProfile(depth=10) if env == '2' else None  # ROS2 ADD
subs = []                    # 订阅句柄收集，便于销毁       # ROS2 ADD

# ---------- 摄像头订阅与帧抓取 ----------
def create_camera(idx, topic):
    cam = {"idx": idx, "topic": topic, "_frm": None, "_lock": threading.Lock()}
    cam["depth_scale_min"] = 0.0       # ADD: TOF 线性拉伸缓存
    cam["depth_scale_max"] = 1.0       # ADD
    cam["depth_scale_cnt"] = 0         # ADD
    def on_img(msg):
        try:
            data = np.frombuffer(msg.data, np.uint8)
            if msg.encoding in ('bgr8', 'rgb8'):
                img = data.reshape(msg.height, msg.width, 3)
                if msg.encoding == 'rgb8':
                    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            elif msg.encoding in ('mono16', '16UC1', '16SC1'):  # ADD: TOF/深度常见编码
                # ★ TOF/深度常见编码：16位
                bytes_pp = 2
                dtype = np.uint16
                w_eff = msg.step // bytes_pp if getattr(msg, 'step', 0) else msg.width
                depth16 = np.frombuffer(msg.data, dtype).reshape(msg.height, w_eff)[:, :msg.width]

                # 线性拉伸 -> 8bit 便于 JPEG/MJPEG 预览；缓存区间减少CPU
                cam["depth_scale_cnt"] += 1
                if cam["depth_scale_cnt"] % 3 == 1 and depth16.size:
                    dmin, dmax = np.percentile(depth16, [1, 99])
                    if not np.isfinite(dmin) or not np.isfinite(dmax) or dmax <= dmin:
                        dmin, dmax = 0.0, 1.0
                    cam["depth_scale_min"], cam["depth_scale_max"] = float(dmin), float(dmax)

                dmin = cam["depth_scale_min"]; dmax = cam["depth_scale_max"]
                denom = max(dmax - dmin, 1.0)
                depth8 = np.clip((depth16.astype(np.float32) - dmin) * 255.0 / denom, 0, 255).astype(np.uint8)
                img = cv2.cvtColor(depth8, cv2.COLOR_GRAY2BGR)
                
            else:
                gray = data.reshape(msg.height, msg.width)
                img = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
            with cam["_lock"]:
                cam["_frm"] = img
        except Exception as e:
            logger.error("Camera%d 解码失败: %s", cam["idx"], e)
    def frame():
        with cam["_lock"]:
            return None if cam["_frm"] is None else cam["_frm"].copy()

    if env == '2':  # ROS2
        global rclpy_node
        sub = rclpy_node.create_subscription(Image, topic, on_img, qos_sensor)  # ROS2 ADD
        cam["sub"] = sub
        subs.append(sub)  # 收集             # ROS2 ADD
    else:
        # 其他模式未启用
        cam["sub"] = None

    cam["frame"] = frame
    return cam

# ---------- ROS SLAM 回调 ----------
def slam_cb(msg: PoseStamped):
    p, o = msg.pose.position, msg.pose.orientation
    rec  = [p.x, p.y, p.z, o.x, o.y, o.z, o.w]
    ts   = time.time()
    # 调试打印：到达就打
    # print("[SLAM] pose:", f"{p.x:.3f} {p.y:.3f} {p.z:.3f}  |  "
    #                       f"{o.x:.3f} {o.y:.3f} {o.z:.3f} {o.w:.3f}")  # ROS2 ADD

    with slam_lock:
        slam_buf.append((ts, rec))
    # 更新“最新一帧”并唤醒等待者
    with _cond:
        global _latest_slam
        _latest_slam = {"timestamp": ts, "data": rec}
        _cond.notify_all()

    _maybe_write(ts, rec)

# 对外 API —— 立即取最新一帧
def latest():
    with _cond:
        return None if _latest_slam is None else dict(_latest_slam)

# 对外 API —— 等待一帧“比 last_ts 更新”的数据（长轮询/SSE）
def wait_next(last_ts=None, timeout=2.0):
    deadline = time.time() + (timeout if timeout else 1e9)
    with _cond:
        while True:
            if _latest_slam and (last_ts is None or _latest_slam["timestamp"] > last_ts):
                return dict(_latest_slam)
            remain = deadline - time.time()
            if remain <= 0:
                return None
            _cond.wait(remain)

# ---------- ROS2 初始化/spin/退出 ----------
def ros_init_once():
    """初始化 rclpy、创建 node，并启动后台 executor 线程 spin。"""
    global rclpy_node, rclpy_executor, rclpy_spin_thread
    if env != '2':
        return
    if rclpy_node is not None:
        return
    try:
        if not rclpy.ok():
            rclpy.init(args=None)                                 # ROS2 ADD
        rclpy_node = rclpy.create_node('local_backend')           # ROS2 ADD
        logger.info("ROS2 节点已创建: local_backend")                # ROS2 ADD

        # 启动 executor 线程
        rclpy_executor = MultiThreadedExecutor()                  # ROS2 ADD
        rclpy_executor.add_node(rclpy_node)                       # ROS2 ADD
        rclpy_spin_thread = threading.Thread(target=rclpy_executor.spin, daemon=True)  # ROS2 ADD
        rclpy_spin_thread.start()                                 # ROS2 ADD
        logger.info("ROS2 executor 已启动（后台 spin 运行中）")          # ROS2 ADD
    except Exception as e:
        logger.warning("ROS2 初始化异常: %s", e)

def ros2_graceful_shutdown():
    """优雅退出：停 executor，销毁订阅与节点，shutdown。"""
    global rclpy_node, rclpy_executor, rclpy_spin_thread, subs
    try:
        if rclpy_executor is not None:
            try:
                rclpy_executor.shutdown()                         # ROS2 ADD
            except Exception as e:
                logger.debug("executor.shutdown 异常: %s", e)
        if rclpy_node is not None:
            # 显式销毁订阅（可选）
            for s in list(subs):
                try:
                    rclpy_node.destroy_subscription(s)            # ROS2 ADD
                except Exception:
                    pass
            subs.clear()
            try:
                rclpy_node.destroy_node()                         # ROS2 ADD
            except Exception as e:
                logger.debug("destroy_node 异常: %s", e)
        if rclpy.ok():
            try:
                rclpy.shutdown()                                  # ROS2 ADD
            except Exception as e:
                logger.debug("rclpy.shutdown 异常: %s", e)
        if rclpy_spin_thread and rclpy_spin_thread.is_alive():
            rclpy_spin_thread.join(timeout=2.0)                   # ROS2 ADD
    finally:
        rclpy_node = None
        rclpy_executor = None
        rclpy_spin_thread = None

# ---------- 服务封装 ----------
class SlamDataService():
    _inited = False
    _cam = None
    _last_jpg = None
    _last_jpg_lock = threading.Lock()

    @staticmethod
    def _ensure_init():
        if SlamDataService._inited:
            return
        ros_init_once()

        if env == '2':
            global rclpy_node
            # 位姿订阅
            sub_pose = rclpy_node.create_subscription(PoseStamped, topic_pose, slam_cb, qos_sensor)  # ROS2 ADD
            subs.append(sub_pose)  # 收集句柄                    # ROS2 ADD
            logger.info(f"已订阅位姿话题: {topic_pose}")           # ROS2 ADD
        else:
            logger.warning("当前 env 不是 ROS2，未订阅任何话题。")

        # 彩色图订阅
        try:
            SlamDataService._cam = create_camera(0, topic_rgb)
            logger.info(f"已订阅视频话题: {topic_rgb}")
        except Exception as e:
            logger.error("订阅视频失败: %s", e)
            SlamDataService._cam = None

        SlamDataService._inited = True
        logger.info("SlamDataService 初始化完成（已订阅 SLAM/Video）")

    @staticmethod
    def _get_frame_bgr():
        SlamDataService._ensure_init()
        cam = SlamDataService._cam
        if not cam:
            return None
        try:
            return cam["frame"]()
        except Exception:
            return None

    @staticmethod
    def video_latest_jpeg(quality: int = 80):
        frm = SlamDataService._get_frame_bgr()
        if frm is None:
            with SlamDataService._last_jpg_lock:
                return SlamDataService._last_jpg
        ok, buf = cv2.imencode(".jpg", frm, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
        if not ok:
            return None
        jpg = bytes(buf)
        with SlamDataService._last_jpg_lock:
            SlamDataService._last_jpg = jpg
        return jpg

    @staticmethod
    def video_mjpeg_generator(fps: float = 15.0, quality: int = 80):
        print("slam_data...SlamDataService.video_mjpeg_generator()......")
        boundary = b"--frame\r\n"
        interval = 1.0 / max(1.0, fps)
        while True:
            # print("video_mjpeg_generator()....while True loop..")
            jpg = SlamDataService.video_latest_jpeg(quality=quality)
            # print("jpg is;：",jpg)
            if jpg is None:

                time.sleep(0.05)
                continue
            yield boundary
            yield b"Content-Type: image/jpeg\r\n"
            yield f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
            yield jpg
            yield b"\r\n"
            time.sleep(interval)

    @staticmethod
    def latest():
        SlamDataService._ensure_init()
        return latest()

    @staticmethod
    def wait_next(last_ts=None, timeout=2.0):
        SlamDataService._ensure_init()
        return wait_next(last_ts, timeout)

    @staticmethod
    def start_recording():
        SlamDataService._ensure_init()
        return start_recording_internal()

    @staticmethod
    def stop_recording():
        return stop_recording_internal()

class TofService:
    """TOF 深度预览服务：订阅 topic_tof，输出最新JPEG与MJPEG流。"""
    _inited = False
    _cam = None
    _last_jpg = None
    _last_jpg_lock = threading.Lock()

    @staticmethod
    def _ensure_init():
        if TofService._inited:
            return
        ros_init_once()  # 复用全局 ROS2 初始化
        try:
            TofService._cam = create_camera(1, topic_tof)   # 订阅 TOF 话题
            logger.info(f"已订阅 TOF 话题: {topic_tof}")
        except Exception as e:
            logger.error("订阅 TOF 失败: %s", e)
            TofService._cam = None
        TofService._inited = True

    @staticmethod
    def _get_frame_bgr():
        TofService._ensure_init()
        cam = TofService._cam
        if not cam:
            return None
        try:
            return cam["frame"]()
        except Exception:
            return None

    @staticmethod
    def latest_jpeg(quality: int = 80):
        frm = TofService._get_frame_bgr()
        if frm is None:
            with TofService._last_jpg_lock:
                return TofService._last_jpg
        ok, buf = cv2.imencode(".jpg", frm, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
        if not ok:
            return None
        jpg = bytes(buf)
        with TofService._last_jpg_lock:
            TofService._last_jpg = jpg
        return jpg

    @staticmethod
    def mjpeg_generator(fps: float = 15.0, quality: int = 80):
        boundary = b"--frame\r\n"
        interval = 1.0 / max(1.0, fps)
        while True:
            jpg = TofService.latest_jpeg(quality=quality)
            if jpg is None:
                time.sleep(0.05)
                continue
            yield boundary
            yield b"Content-Type: image/jpeg\r\n"
            yield f"Content-Length: {len(jpg)}\r\n\r\n".encode("ascii")
            yield jpg
            yield b"\r\n"
            time.sleep(interval)

# ===== HDF5 工具与录制控制 =====
def _append_row(ds, value):
    n = ds.shape[0]
    ds.resize((n+1,) + ds.shape[1:])
    ds[n] = value

def _open_h5(H=1080, W=1920):
    global h5f, img_ds, img_ts_ds, pose_ds, pose_ts_ds, _last_record_path
    ts = time.strftime("%Y%m%d_%H%M%S")
    outd = "./recorded"
    os.makedirs(outd, exist_ok=True)
    path = os.path.join(outd, f"record_{ts}.hdf5")
    h5f = h5py.File(path, "w")
    img_ds     = h5f.create_dataset("images", (0, H, W, 3), maxshape=(None, H, W, 3), chunks=(1, H, W, 3), dtype="uint8", compression="gzip")
    img_ts_ds  = h5f.create_dataset("img_ts", (0,), maxshape=(None,), dtype="float64")
    pose_ds    = h5f.create_dataset("poses", (0, 7), maxshape=(None, 7), dtype="float32")
    pose_ts_ds = h5f.create_dataset("pose_ts", (0,), maxshape=(None,), dtype="float64")
    _last_record_path = path
    logger.info("HDF5 文件已创建: %s", h5f.filename)
    return path

def _close_h5():
    global h5f, img_ds, img_ts_ds, pose_ds, pose_ts_ds
    if h5f:
        h5f.close()
        logger.info("HDF5 已关闭")
    h5f = img_ds = img_ts_ds = pose_ds = pose_ts_ds = None

class _RecHelpers:
    @staticmethod
    def write(ts, rec, frame):
        if h5f is None:
            return
        with record_lock:
            _append_row(pose_ds, np.asarray(rec, dtype=np.float32))
            _append_row(pose_ts_ds, np.array(ts, dtype=np.float64))
            if frame is not None and img_ds is not None:
                H, W = img_ds.shape[1], img_ds.shape[2]
                if frame.shape[0] != H or frame.shape[1] != W:
                    frame = cv2.resize(frame, (W, H))
                _append_row(img_ds, frame.astype(np.uint8))
                _append_row(img_ts_ds, np.array(ts, dtype=np.float64))

def _maybe_write(ts, rec):
    if not recording_enabled or h5f is None:
        return
    try:
        frame = SlamDataService._get_frame_bgr() if hasattr(SlamDataService, '_get_frame_bgr') else None
        _RecHelpers.write(ts, rec, frame)
    except Exception as e:
        logger.warning("录制写入失败: %s", e)

def _get_frame_dims():
    frm = SlamDataService._get_frame_bgr() if hasattr(SlamDataService, '_get_frame_bgr') else None
    if frm is not None:
        return frm.shape[0], frm.shape[1]
    return 1080, 1920

def start_recording_internal():
    global recording_enabled
    if recording_enabled:
        return _last_record_path
    H, W = _get_frame_dims()
    path = _open_h5(H, W)
    recording_enabled = True
    return path

def stop_recording_internal():
    global recording_enabled
    if not recording_enabled:
        return _last_record_path
    recording_enabled = False
    path = _last_record_path
    _close_h5()
    return path

# ========== 脚本级打印检测（standalone 运行用） ==========  # ROS2 ADD
def print_detection_loop(interval=2.0):  # 每2秒打一条
    logger.info("启动打印检测循环…（Ctrl+C 退出）")
    last_print_topics = 0.0
    while not exit_flag:
        now = time.time()
        try:
            # 打印当前节点的 topic 列表（偶尔打一次，避免刷屏）
            if rclpy_node and (now - last_print_topics > 10.0):
                names = [n for n, _ in rclpy_node.get_topic_names_and_types()]
                logger.info("当前可见话题数: %d，举例: %s", len(names), ", ".join(names[:6]))
                last_print_topics = now

            # 打印 SLAM 最近一条
            with slam_lock:
                n = len(slam_buf)
                last_ts = slam_buf[-1][0] if n else None
            if last_ts:
                age = now - last_ts
                logger.info("SLAM缓冲: %d 条，最近 %.2fs 前到达%s", n, age,
                            " ✅" if age < 2.0 else " ⏳")
            else:
                logger.info("尚未收到 SLAM 数据 ⏳")
        except Exception as e:
            logger.warning("检测打印异常: %s", e)
        time.sleep(interval)

# ========== 仅脚本直接运行时才执行 ==========
if __name__ == "__main__":                    # ROS2 ADD
    try:
        SlamDataService._ensure_init()        # 订阅位姿/视频话题
        print_detection_loop()                # 持续打印检测
    finally:
        ros2_graceful_shutdown()              # 优雅退出
