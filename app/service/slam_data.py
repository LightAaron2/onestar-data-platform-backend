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

import rclpy

# 检查环境变量，判断是否是本地测试模式
is_local_test = os.environ.get('IS_LOCAL_TEST') == 'true'
env = 2
# true:本地测试  1:ros1 2:ros2 
rclpy_node = None
if env == '0':
    # print("Running in local test mode, using rospy_local.")
    # # 动态导入模拟模块
    # from . import rospy_local as rospy
    pass
elif env == '1':
    # print("Running in company, using ROS1 real rospy.")
    # # 导入真正的 rospy
    # import rospy
    pass
elif env == '2':
    print("Running in company, using ROS2 rclpy.")  # ROS2 ADD
    import rclpy  # ROS2 ADD
    from rclpy.executors import MultiThreadedExecutor  # ROS2 ADD
    from rclpy.qos import QoSProfile  # ROS2 ADD

from sensor_msgs.msg import Image
from geometry_msgs.msg import PoseStamped

plt.rcParams['font.family'] = 'Noto Sans CJK JP'
plt.rcParams['axes.unicode_minus'] = False

logging.basicConfig(level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# ---------- 采集相关全局状态 ----------  # ADD
recording_enabled = False  # ADD
record_lock       = threading.Lock()  # ADD
h5f = None  # ADD
img_ds = img_ts_ds = pose_ds = pose_ts_ds = None  # ADD
_last_record_path = None  # ADD

# ---------- 退出标志 ----------
exit_flag = False
def signal_handler(sig, _):
    global exit_flag
    logger.warning("收到信号 %s, 即将退出…", sig)
    exit_flag = True
signal.signal(signal.SIGINT,  signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# ---------- SLAM 数据缓存 ----------
slam_buf  = deque(maxlen=50)
slam_lock = threading.Lock()

# “最新一帧”与条件变量（长轮询、SSE）
_latest_slam = None
_cond        = threading.Condition()


# ========== ROS2 全局上下文（非本地测试时启用） ==========  # ROS2 ADD
if env == '2':
    rclpy_node = None            # ROS2 ADD
    rclpy_executor = None        # ROS2 ADD
    rclpy_spin_thread = None     # ROS2 ADD
    qos_sensor = QoSProfile(depth=10) if env == '2' else None  # ROS2 ADD


# ---------- 摄像头订阅与帧抓取 ----------
def create_camera(idx, topic):
    cam = {"idx": idx, "topic": topic, "_frm": None, "_lock": threading.Lock()}
    def on_img(msg):
        try:
            data = np.frombuffer(msg.data, np.uint8)
            if msg.encoding in ('bgr8', 'rgb8'):
                img = data.reshape(msg.height, msg.width, 3)
                if msg.encoding == 'rgb8':
                    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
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
    if env =='1':
        # cam["sub"] = rospy.Subscriber(topic, Image, on_img, queue_size=1)
        pass
    elif env == '2':
        global rclpy_node  # ROS2 ADD
        cam["sub"] = rclpy_node.create_subscription(Image, topic, on_img, qos_sensor)  # ROS2 ADD
    
    cam["frame"] = frame
    return cam

# ---------- ROS SLAM 回调 ----------
def slam_cb(msg: PoseStamped):
    p, o = msg.pose.position, msg.pose.orientation
    rec  = [p.x, p.y, p.z, o.x, o.y, o.z, o.w]
    ts   = time.time()

    with slam_lock:
        slam_buf.append((ts, rec))
    # 更新“最新一帧”并唤醒等待者
    with _cond:                              
        global _latest_slam                  
        _latest_slam = {"timestamp": ts, "data": rec}  
        _cond.notify_all()                  

    # 录制：若开启则落盘  # ADD
    _maybe_write(ts, rec)  # ADD

# 对外 API —— 立即取最新一帧
def latest():                                 
    with _cond:                               
        return None if _latest_slam is None else dict(_latest_slam)  

#对外 API —— 等待一帧“比 last_ts 更新”的数据（长轮询/SSE）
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

# ---------- ROS2 初始化与视频功能 ----------
def ros_init_once():
    global rclpy_node
    try:
        # rospy.init_node('local_backend', anonymous=True, disable_signals=True)
        if rclpy.ok():  # 已经初始化过
            return
        rclpy.init(args=None)  # ROS2 ADD
        rclpy_node = rclpy.create_node('local_backend')  # ROS2 ADD
    # except rospy.ROSException:
    except Exception as e:# ROS2 ADD
        logger.warning("ROS 可能已初始化，继续", e)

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
        if env == '1':
            # rospy.Subscriber("/xv_sdk/xv_dev/slam/visual_pose",
            #                 PoseStamped, slam_cb, queue_size=10)
            pass
        elif env == '2':
            global rclpy_node
            rclpy_node.create_subscription(PoseStamped,  # ROS2 ADD
                                           "/xv_sdk/xv_dev/slam/visual_pose",  # ROS2 ADD
                                           slam_cb,  # ROS2 ADD
                                           qos_sensor)  # ROS2 ADD

        # 你已有的视频话题（彩色图）
        try:
            SlamDataService._cam = create_camera(0, "/xv_sdk/xv_dev/color_camera/image_color")
            logger.info("已订阅视频话题: /xv_sdk/xv_dev/color_camera/image_color")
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
        boundary = b"--frame\r\n"
        interval = 1.0 / max(1.0, fps)
        while True:
            jpg = SlamDataService.video_latest_jpeg(quality=quality)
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
    def start_recording():  # ADD
        SlamDataService._ensure_init()  # ADD
        return start_recording_internal()  # ADD

    @staticmethod
    def stop_recording():  # ADD
        return stop_recording_internal()  # ADD


# ===== HDF5 工具与录制控制（最小入侵） =====  # ADD
def _append_row(ds, value):  # ADD
    n = ds.shape[0]          # ADD
    ds.resize((n+1,) + ds.shape[1:])  # ADD
    ds[n] = value            # ADD

def _open_h5(H=1080, W=1920):  # ADD
    global h5f, img_ds, img_ts_ds, pose_ds, pose_ts_ds, _last_record_path  # ADD
    ts = time.strftime("%Y%m%d_%H%M%S")  # ADD
    outd = "./recorded"  # ADD
    os.makedirs(outd, exist_ok=True)  # ADD
    path = os.path.join(outd, f"record_{ts}.hdf5")  # ADD
    h5f = h5py.File(path, "w")  # ADD
    img_ds     = h5f.create_dataset("images", (0, H, W, 3), maxshape=(None, H, W, 3), chunks=(1, H, W, 3), dtype="uint8", compression="gzip")  # ADD
    img_ts_ds  = h5f.create_dataset("img_ts", (0,), maxshape=(None,), dtype="float64")  # ADD
    pose_ds    = h5f.create_dataset("poses", (0, 7), maxshape=(None, 7), dtype="float32")  # ADD
    pose_ts_ds = h5f.create_dataset("pose_ts", (0,), maxshape=(None,), dtype="float64")  # ADD
    _last_record_path = path  # ADD
    logger.info("HDF5 文件已创建: %s", h5f.filename)  # ADD
    return path  # ADD

def _close_h5():  # ADD
    global h5f, img_ds, img_ts_ds, pose_ds, pose_ts_ds  # ADD
    if h5f:  # ADD
        h5f.close()  # ADD
        logger.info("HDF5 已关闭")  # ADD
    h5f = img_ds = img_ts_ds = pose_ds = pose_ts_ds = None  # ADD

class _RecHelpers:  # ADD
    @staticmethod
    def write(ts, rec, frame):  # ADD
        if h5f is None:  # ADD
            return  # ADD
        with record_lock:  # ADD
            _append_row(pose_ds, np.asarray(rec, dtype=np.float32))  # ADD
            _append_row(pose_ts_ds, np.array(ts, dtype=np.float64))  # ADD
            if frame is not None and img_ds is not None:  # ADD
                H, W = img_ds.shape[1], img_ds.shape[2]  # ADD
                if frame.shape[0] != H or frame.shape[1] != W:  # ADD
                    frame = cv2.resize(frame, (W, H))  # ADD
                _append_row(img_ds, frame.astype(np.uint8))  # ADD
                _append_row(img_ts_ds, np.array(ts, dtype=np.float64))  # ADD

def _maybe_write(ts, rec):  # ADD
    if not recording_enabled or h5f is None:  # ADD
        return  # ADD
    try:  # ADD
        frame = SlamDataService._get_frame_bgr() if hasattr(SlamDataService, '_get_frame_bgr') else None  # ADD
        _RecHelpers.write(ts, rec, frame)  # ADD
    except Exception as e:  # ADD
        logger.warning("录制写入失败: %s", e)  # ADD

def _get_frame_dims():  # ADD
    frm = SlamDataService._get_frame_bgr() if hasattr(SlamDataService, '_get_frame_bgr') else None  # ADD
    if frm is not None:  # ADD
        return frm.shape[0], frm.shape[1]  # ADD
    return 1080, 1920  # ADD

def start_recording_internal():  # ADD
    global recording_enabled  # ADD
    if recording_enabled:  # ADD
        return _last_record_path  # ADD
    H, W = _get_frame_dims()  # ADD
    path = _open_h5(H, W)  # ADD
    recording_enabled = True  # ADD
    return path  # ADD

def stop_recording_internal():  # ADD
    global recording_enabled  # ADD
    if not recording_enabled:  # ADD
        return _last_record_path  # ADD
    recording_enabled = False  # ADD
    path = _last_record_path  # ADD
    _close_h5()  # ADD
    return path  # ADD
