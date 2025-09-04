from fastapi import APIRouter
from fastapi.responses import StreamingResponse, Response, JSONResponse 
from typing import Optional  
from ...service.slam_data import SlamDataService
import time, json  
# ====== 新增导入用于下载文件 ======
from fastapi.responses import FileResponse  # ADD
import os         

# 参数
#去掉统一前缀，改为在每个路由上写“绝对路径”，这样可同时兼容 /api/v0 和 /test/api/v0
router = APIRouter()  # CHG

#记录上次下发帧时间，实现“有新帧才返回”的长轮询
_last_sent_ts = 0.0  # ADD

# ======= 录制控制（开始/停止） =======  # ADD
@router.post("/api/v0/record/start")          # ADD
@router.post("/test/api/v0/record/start")     # ADD
async def record_start():                      # ADD
    path = SlamDataService.start_recording()   # ADD
    return {"ok": bool(path), "file": path}    # ADD

@router.post("/api/v0/record/stop")           # ADD
@router.post("/test/api/v0/record/stop")      # ADD
async def record_stop():                       # ADD
    path = SlamDataService.stop_recording()    # ADD
    return {"ok": bool(path), "file": path}    # ADD

# ======= 下载最近保存的 HDF5 文件（通过 file 路径） =======  # ADD
@router.get("/api/v0/record/download")        # ADD
@router.get("/test/api/v0/record/download")   # ADD
async def record_download(file: str):          # ADD
    if not file or not os.path.exists(file):   # ADD
        return Response(status_code=404)       # ADD
    filename = os.path.basename(file)          # ADD
    return FileResponse(path=file, filename=filename, media_type="application/octet-stream")  # ADD


def _pack_table_payload(slam):  #工具函数
    ts = slam["timestamp"]
    d  = slam["data"]
    tstr = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    xyzdata = [
        {'id':'1','name':'坐标X','value':format(d[0], ".4f"),'time':tstr},
        {'id':'2','name':'坐标Y','value':format(d[1], ".4f"),'time':tstr},
        {'id':'3','name':'坐标Z','value':format(d[2], ".4f"),'time':tstr},
    ]
    qdata = [
        {'id':'1','name':'QX','value':format(d[3], ".4f"),'time':tstr},
        {'id':'2','name':'QY','value':format(d[4], ".4f"),'time':tstr},
        {'id':'3','name':'QZ','value':format(d[5], ".4f"),'time':tstr},
        {'id':'4','name':'QW','value':format(d[6], ".4f"),'time':tstr},
    ]
    return {"data": {'xyzData': xyzdata, 'qData': qdata}}

# ======= 数据：一次性获取（长轮询） =======
@router.get("/api/v0/data")
@router.get("/test/api/v0/data")
async def get_data(mode: Optional[str] = None):
    global _last_sent_ts
    slam = SlamDataService.wait_next(_last_sent_ts, timeout=5.0)  
    if slam is None:
        slam = SlamDataService.latest() or {"timestamp": time.time(), "data":[0]*7}
    _last_sent_ts = slam["timestamp"]
    return _pack_table_payload(slam)

# ======= 数据：SSE 推送 =======
@router.get("/api/v0/data/sse")
@router.get("/test/api/v0/data/sse")
async def get_data_sse():
    async def gen():
        last = 0.0
        while True:
            pkt = SlamDataService.wait_next(last, timeout=10.0)
            if pkt is None:
                yield f"event: keepalive\ndata: {json.dumps({'ts': time.time()})}\n\n"
                continue
            last = pkt["timestamp"]
            yield f"data: {json.dumps(pkt)}\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream")

# ======= 视频：最新快照 =======
@router.get("/api/v0/video/snapshot")
@router.get("/test/api/v0/video/snapshot")
async def get_video_snapshot():
    print("ENTER THE get_video_mjpeg() FUNCTION...")
    jpg = SlamDataService.video_latest_jpeg()
    if jpg is None:
        return Response(status_code=204)
    return Response(content=jpg, media_type="image/jpeg")

# ======= 视频：MJPEG 流 =======
@router.get("/api/v0/video/mjpeg")
@router.get("/test/api/v0/video/mjpeg")
async def get_video_mjpeg():
    print("ENTER THE get_video_mjpeg() FUNCTION...")
    boundary = "frame"
    headers = {"Content-Type": f"multipart/x-mixed-replace; boundary={boundary}"}
    return StreamingResponse(SlamDataService.video_mjpeg_generator(),
                             headers=headers)


# # ======= TOF：最新快照 =======
# @router.get("/api/v0/video/tof/snapshot")
# def api_tof_snapshot():
#     jpg = TofService.latest_jpeg()
#     if not jpg:
#         return Response(status_code=204)
#     return Response(content=jpg, media_type="image/jpeg")

# # ======= TOF：MJPEG 流 =======
# @router.get("/api/v0/video/tof/mjpeg")
# async def api_tof_mjpeg():
#     print("ENTER THE api_tof_mjpeg() FUNCTION...")
#     gen = TofService.mjpeg_generator(fps=15, quality=80)
#     return StreamingResponse(gen, media_type="multipart/x-mixed-replace; boundary=frame")                        

# 登录、ping
@router.post("/api/v0/login/account")       
@router.post("/test/api/v0/login/account")  
async def login_account():
    return {
        "status": 'ok',
        "auto_login": 1,
        "currentAuthority": 'user'
      }

@router.get("/api/v0/ping")                 
@router.get("/test/api/v0/ping")            
async def connect_check():
    return {"sucesss": "pong","ip:port": "127.0.0.1:8888"}

@router.get("/ping")
def ping():
    # 简单健康检查
    return JSONResponse({"ok": True, "ts": int(time.time())})

def _sse_iter():
    # 非严格 SSE：每秒发一条心跳，前端若没有消费也不报错
    try:
        while True:
            data = f'event: heartbeat\ndata: {int(time.time())}\n\n'
            yield data.encode("utf-8")
            time.sleep(1)
    except GeneratorExit:
        # 客户端断开
        return

@router.get("/data/stream")
def data_stream():
    # 若你还没对接真实数据，这个占位能避免 404
    return StreamingResponse(_sse_iter(), media_type="text/event-stream")
