# OneStarDataPlatformApp

## Requirements

- Python 3.9+

## 安装依赖

```bash
pip install -r requirements.txt
```

## 运行服务

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8888
```

## 已有API

- **GET** `/api/v1/status` – Health check
