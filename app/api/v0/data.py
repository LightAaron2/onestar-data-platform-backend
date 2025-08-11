from fastapi import APIRouter

router = APIRouter(prefix="/api/v0")

@router.get("/data", tags=["Status"])
async def get_data():
    data =  [{
                'id': '1',
                'name': '坐标X',
                'value': '-1.20',
                'time': '2017-10-01 14:10',
            },ß
            {
                'id': '2',
                'name': '坐标Y',
                'value': '-0.300',
                'time': '2017-10-01 14:05',
            },
            {
                'id': '3',
                'name': '坐标Z',
                'value': '-0.01',
                'time': '2017-10-01 13:05',
            }]
    return {"data": {'xyzData': data}}
    


@router.post("/login/account", tags=["Status"])
async def get_data():
    return {
        "status": 'ok',
        "auto_login": 1,
        "currentAuthority": 'user'
      }

@router.get("/ping", tags=["Ping"])
async def connect_check():
    return {"sucesss": "pong","ip:port": "127.0.0.1:8888"}