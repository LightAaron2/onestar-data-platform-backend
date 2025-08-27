import os
import base64
import cv2
import h5py
from typing import Generator
import re
from datetime import datetime
from fastapi import FastAPI, HTTPException, Query, Path
from fastapi import APIRouter
from fastapi.responses import StreamingResponse, Response, JSONResponse 

# 路径设置 
FILE_DIR = os.path.dirname(os.path.abspath(__file__))      # .../app/api/v0
APP_DIR = os.path.dirname(os.path.dirname(FILE_DIR))       # -> .../app
PROJECT_ROOT = os.path.dirname(APP_DIR)                    # -> .../   (与 app 同级)
DATA_DIR = os.path.join(PROJECT_ROOT, "recorded_data")     # -> .../recorded_data
os.makedirs(DATA_DIR, exist_ok=True)

print("DATA_DIR =", DATA_DIR)

router = APIRouter()  

# 安全拼接路径 
def _safe_filepath(filename: str) -> str:
    """
    防止目录穿越：仅允许访问 DATA_DIR 下的文件
    """
    # 规范化并拼接
    rel = os.path.normpath(filename)
    abs_dir = os.path.abspath(DATA_DIR)
    abs_file = os.path.abspath(os.path.join(DATA_DIR, rel))
    if not abs_file.startswith(abs_dir + os.sep) and abs_file != abs_dir:
        raise HTTPException(status_code=400, detail="Invalid filename")
    return abs_file

@router.get("/api/v0/files")
def list_hdf5_files():
    try:
        # 仅挑选 .h5 / .hdf5
        names = [f for f in os.listdir(DATA_DIR)
                 if f.lower().endswith((".h5", ".hdf5"))]
        parsed = []
        for fname in names:
            stem, _ = os.path.splitext(fname)  # record_YYYYMMDD_HHMMSS
            m = re.match(r"^record_(\d{8})_(\d{6})$", stem)
            if not m:
                # 如果有不符合命名规范的文件，这里可选择跳过或设为 None
                # 这里选择跳过，避免前端出错
                continue
            ymd, hms = m.groups()  # "20250822", "184008"
            dt = datetime.strptime(ymd + hms, "%Y%m%d%H%M%S")
            parsed.append({"_dt": dt, "name": fname})

        # 最新在前
        parsed.sort(key=lambda x: x["_dt"], reverse=True)
        result = [{
            "index": i+1,
            "name": item["name"],
            "date": item["_dt"].strftime("%Y-%m-%d %H:%M:%S")
        } for i, item in enumerate(parsed)]

        return result

    except FileNotFoundError:
        raise HTTPException(status_code=500, detail="DATA_DIR not found")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {e}")

# MJPEG 视频流 
def _mjpeg_generator(h5f: h5py.File) -> Generator[bytes, None, None]:
    """
    将 HDF5 中 images 数据集逐帧编码为 JPEG，并以 multipart/x-mixed-replace 输出
    """
    try:
        frames = h5f["images"]  # 期望形状: [N, H, W, C] 或 [N, H, W]
        for frame in frames:
            # OpenCV 期望 uint8；若数据不是 uint8，可在此处做转换
            if frame.dtype != "uint8":
                frame_to_encode = frame.astype("uint8", copy=False)
            else:
                frame_to_encode = frame

            # 灰度/单通道兼容
            if frame_to_encode.ndim == 2:
                pass  # 直接编码
            elif frame_to_encode.ndim == 3:
                # 假设是 HWC，且为 BGR/RGB 之一。多数情况下直接编码即可。
                pass
            else:
                # 维度异常
                continue

            ok, jpeg = cv2.imencode(".jpg", frame_to_encode)
            if not ok:
                # 跳过不可编码帧
                continue

            # 每帧前置边界 + 头
            yield b"--frame\r\n" \
                  b"Content-Type: image/jpeg\r\n\r\n" + jpeg.tobytes() + b"\r\n"
    finally:
        try:
            h5f.close()
        except Exception:
            pass

@router.get("/api/v0/hdf5/video/{filename}")
def video_stream(
    filename: str = Path(..., description="HDF5 文件名（需位于 DATA_DIR 下）")
):
    file_path = _safe_filepath(filename)
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="File not found")

    # 先打开并检查 images 数据集是否存在，再交给生成器处理
    h5f = h5py.File(file_path, "r")
    if "images" not in h5f:
        h5f.close()
        raise HTTPException(status_code=500, detail='Dataset "images" not found')

    return StreamingResponse(
        _mjpeg_generator(h5f),
        media_type="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-cache"}
    )


# -单帧数据（图像+位姿） 
@router.get("/api/v0/frame/{filename}")
def get_single_frame(
    filename: str = Path(..., description="HDF5 文件名（需位于 DATA_DIR 下）"),
    index: int = Query(0, ge=0, description="帧索引，从 0 开始")
):
    file_path = _safe_filepath(filename)
    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="File not found")

    try:
        with h5py.File(file_path, "r") as f:
            if "images" not in f or "poses" not in f:
                raise HTTPException(status_code=500, detail='Datasets "images" or "poses" not found')

            imgs = f["images"]
            poses = f["poses"]

            limit = min(len(imgs), len(poses))
            if index >= limit:
                # 416 Range Not Satisfiable 更贴切索引越界语义
                raise HTTPException(status_code=416, detail="Index out of range")

            frame = imgs[index]
            pose = poses[index]

            # 确保可编码
            if frame.dtype != "uint8":
                frame = frame.astype("uint8", copy=False)

            ok, buf = cv2.imencode(".jpg", frame)
            if not ok:
                raise HTTPException(status_code=500, detail="Image encode error")

            b64img = base64.b64encode(buf).decode("ascii")

            # 将 numpy 类型转成原生类型（list）
            pose_out = pose.tolist() if hasattr(pose, "tolist") else pose

            return {
                "index": index,
                "image": "data:image/jpeg;base64," + b64img,
                "pose": pose_out
            }

    except HTTPException:
        # 直接透传
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error: {e}")