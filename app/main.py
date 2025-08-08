from fastapi import FastAPI
from app.api.api_router import api_router
from app.core.config import Settings
from app.utils.loggers import get_logger
from fastapi.middleware.cors import CORSMiddleware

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

@app.on_event("startup")
async def on_startup():
    logger.info("服务启动 - Starting application…")

@app.on_event("shutdown")
async def on_shutdown():
    logger.info("服务停止 - Shutting down application…")
