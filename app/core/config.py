from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    app_name: str = "OneStarDataPlatform-Server"
    version: str = "1.0.0"
    CORS_ORIGINS: List[str] = ["*"]
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
