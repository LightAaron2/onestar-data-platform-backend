from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    app_name: str = "OneStarDataPlatform-Server"
    version: str = "1.0.0"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
