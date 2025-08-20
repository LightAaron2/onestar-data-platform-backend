from fastapi import APIRouter
'''
公司本地Ubuntu运行得把下方代码 -- 去掉注释 -- 
'''
from ...service.slam_data import SlamDataService

import asyncio,time

router = APIRouter(prefix="/api/v0")

@router.get("/data", tags=["Data"])
async def get_data(mode: str = None):
    if mode == 'test':
        # data =  [{
        #             'id': '1',
        #             'name': '坐标X',
        #             'value': '-1.20',
        #             'time': '2017-10-01 14:10',
        #         },
        #         {
        #             'id': '2',
        #             'name': '坐标Y',
        #             'value': '-0.300',
        #             'time': '2017-10-01 14:05',
        #         },
        #         {
        #             'id': '3',
        #             'name': '坐标Z',
        #             'value': '-0.01',
        #             'time': '2017-10-01 13:05',
        #         }]
        xyzdata = [{
                    'id': '1',
                    'name': '坐标X',
                    'value': f"{0.01130703929811716:.4f}",
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time()))
                },
                {
                    'id': '2',
                    'name': '坐标Y',
                    'value': f"{-0.005105257034301758:.4f}",
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time()))
                },
                {
                    'id': '3',
                    'name': '坐标Z',
                    'value': f"{0.0746081992983818:.4f}",
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time()))
                }]
        qdata = [{
                    'id': '1',
                    'name': 'QX',
                    'value': f"{0.05501674834144487:.4f}",
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time()))
                },
                {
                    'id': '2',
                    'name': 'QY',
                    'value': f"{-0.37230435148686897:.4f}",
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time()))
                },
                {
                    'id': '3',
                    'name': 'QZ',
                    'value': f"{0.01900691652333873:.4f}",
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time()))
                },
                {
                    'id': '4',
                    'name': 'QW',
                    'value': f"{0.926283630639207:.4f}",
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(time.time()))
                }]
    else:
        ###### ###### ###### ######
        ###### ###### ###### ######
        
        #asyncio.run(Backend().run())
        '''
        公司本地Ubuntu运行得把下方代码 -- 去掉注释 -- 
        '''
        slamDataSource = SlamDataService.run()
        '''
        公司本地Ubuntu运行得把下方代码 -- 注释 ---
        '''
        # slamDataSource = {
        #                     "timestamp":1755485115.450345,
        #                     "data":[0.01130703929811716,
        #                     -0.005105257034301758,
        #                     0.0746081992983818,
        #                     0.05501674834144487,
        #                     -0.37230435148686897,
        #                     0.01900691652333873,
        #                     0.926283630639207]
        #                 }
        ###### ###### ###### ######
        ###### ###### ###### ######
        
        
        print("slamDataSourceis", slamDataSource)    
        xyzdata = [{
                    'id': '1',
                    'name': '坐标X',
                    'value': format(slamDataSource["data"][0], ".4f"),
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(slamDataSource["timestamp"]))
                },
                {
                    'id': '2',
                    'name': '坐标Y',
                    'value': format(slamDataSource["data"][1], ".4f"),
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(slamDataSource["timestamp"]))
                },
                {
                    'id': '3',
                    'name': '坐标Z',
                    'value': format(slamDataSource["data"][2], ".4f"),
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(slamDataSource["timestamp"]))
                }]
        qdata = [{
                    'id': '1',
                    'name': 'QX',
                    'value': format(slamDataSource["data"][3], ".4f"),
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(slamDataSource["timestamp"]))
                },
                {
                    'id': '2',
                    'name': 'QY',
                    'value': format(slamDataSource["data"][4], ".4f"),
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(slamDataSource["timestamp"]))
                },
                {
                    'id': '3',
                    'name': 'QZ',
                    'value': format(slamDataSource["data"][5], ".4f"),
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(slamDataSource["timestamp"]))
                },
                {
                    'id': '4',
                    'name': 'QW',
                    'value': format(slamDataSource["data"][6], ".4f"),
                    'time': time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(slamDataSource["timestamp"]))
                }]
    #路径是localhost:8888/api/v0/data
    #返回值是{"data": {'xyzData': data}}
    #data是一个列表，包含多个字典，每个字典有id、name、value和time四个键
    #例如：{"id": "1", "name: "坐标X", "value": "-1.20", "time": "2017-10-01 14:10"}
    #返回值的格式是{"data": {'xyzData': data}}   
    # return {"data": {'xyzData': data}}     
    return {"data": {'xyzData': xyzdata, 'qData': qdata}}
    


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