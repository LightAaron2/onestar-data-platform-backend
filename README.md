# OneStarDataPlatformApp

## Requirements

- Python 3.9+
- Virtualenv

## Installation

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Running

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## API

- **GET** `/api/v1/health` – Health check
