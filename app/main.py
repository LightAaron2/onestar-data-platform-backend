from fastapi import FastAPI
from app.api.api_router import api_router
from app.core.config import Settings
from app.core.logger import get_logger

settings = Settings()
logger = get_logger(__name__)

def create_app():
    app = FastAPI(title=settings.app_name, version=settings.version)
    app.include_router(api_router)
    return app

app = create_app()

@app.on_event("startup")
async def on_startup():
    logger.info("服务启动 - Starting application…")

@app.on_event("shutdown")
async def on_shutdown():
    logger.info("服务停止 - Shutting down application…")
