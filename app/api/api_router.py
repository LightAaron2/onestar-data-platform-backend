from fastapi import APIRouter
from app.api.v1.status import router as status_router
from app.api.v0.data import router as data_router
from app.api.v0.hdf5_review import router as hdf5_router

api_router = APIRouter()
api_router.include_router(status_router)
api_router.include_router(data_router)
api_router.include_router(hdf5_router)
