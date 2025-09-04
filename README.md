# OneStarDataPlatformApp

## Requirements

- Python 3.9+

## 安装依赖

```bash
pip install -r requirements.txt
```

## 运行服务

```bash 
uvicorn app.main:app --reload --host 0.0.0.0 --port 8888 # 有 rospy环境

IS_LOCAL_TEST=true uvicorn app.main:app --reload --host 0.0.0.0 --port 8888  # 无 rospy环境 - Raymond

conda activate Test
cd data-open-platform-backend
python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8888

conda activate Test

python3 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8888
#Aaron
```

## 停止服务
```bash
Ctrl + C
```

## 开发进度

### 已有API

- **GET** `/api/v1/status` – 服务器运行 check

### 未做API

- **GET** `/api/v0/data` - 取数据


榜单：
详细榜单，呈现榜单内容在左侧，文章在右侧

概念掌握的还行