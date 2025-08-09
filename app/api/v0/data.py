from fastapi import APIRouter

router = APIRouter(prefix="/api/v0")

@router.get("/data", tags=["Status"])
async def get_data():
    return {"x":'1.01', "y": '-0.87', "z": '-0.45'}