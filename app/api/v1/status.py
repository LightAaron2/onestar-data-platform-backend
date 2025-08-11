from fastapi import APIRouter
from app.core.config import Settings

settings = Settings()
router = APIRouter(prefix="/api/v1")

@router.get("/status", tags=["Status"])
async def status_check():
    return {"status": "ok", "app_name": settings.app_name, "version": settings.version}

@router.get("/ping", tags=["Ping"])
async def connect_check():
    return {"pong": "127.0.0.1:8888"}

