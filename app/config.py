from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str

    JWT_SECRET: str
    JWT_ALG: str = "HS256"
    JWT_EXPIRES_MIN: int = 60

    CORS_ORIGINS: str = "http://localhost:3000"
    DEVICE_TOKEN: str

    STADIUM_ID: str = "everbank-001"
    STADIUM_NAME: str = "EverBank Stadium"
    STADIUM_TZ: str = "America/New_York"

    class Config:
        env_file = ".env"


settings = Settings()
