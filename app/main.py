from fastapi import FastAPI
from app.api.api_router import api_router
from app.core.config import Settings
from app.utils.loggers import get_logger
from fastapi.middleware.cors import CORSMiddleware
import os
import app.service.rospy_local as rospy 

settings = Settings()
logger = get_logger(__name__)

def create_app():
    app = FastAPI(title=settings.app_name, version=settings.version)
    app.include_router(api_router)
    return app

app = create_app()

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_ros_thread = None
@app.on_event("startup")
async def on_startup():
    is_local_test = os.environ.get('IS_LOCAL_TEST') == 'true'
    if is_local_test:
        # rospy.init_node("mock_node", anonymous=True)
        # # 后台守护线程，不阻塞热重载/退出
        # global _ros_thread
        pass
    logger.info("服务启动 - Starting application…")

@app.on_event("shutdown")
async def on_shutdown():
    is_local_test = os.environ.get('IS_LOCAL_TEST') == 'true'
    if is_local_test:
        # rospy.stop_spin()
        pass
    logger.info("服务停止 - Shutting down application…")
