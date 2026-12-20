from logging import getLogger
from typing import Literal

from dotenv import load_dotenv
from pydantic_settings import BaseSettings

log = getLogger(__name__)

load_dotenv()


class Settings(BaseSettings):
    # db
    DB_HOST: str
    DB_PORT: int
    DB_USER: str
    DB_PASS: str
    DB_NAME: str

    S3_ACCESS_KEY: str
    S3_SECRET_KEY: str
    S3_BUCKET: str
    S3_ENDPOINT_URL: str

    @property
    def DATABASE_URL_asyncpg(self) -> str:
        return f"postgresql+asyncpg://{self.DB_USER}:{self.DB_PASS}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    MODE: Literal["TEST", "DEV", "PROD"]

    # jwt
    PRIVATE_KEY: str = open("certs/private.pem", "r", encoding="utf-8").read()
    PUBLIC_KEY: str = open("certs/public.pem", "r", encoding="utf-8").read()
    ALGORITHM: str = "RS256"

    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # other
    RECORDS_COUNT_ON_PAGE: int = 10

    MAX_AVATAR_MEDIAFILE_SIZE: int = 2 * 1024 * 1024  # 2MB
    ALLOWED_AVATAR_MIME_TYPES: set = {"image/jpeg"}
    DEFAULT_AVATAR_KEY: str = "default_avatar.jpeg"

    MAX_POST_MEDIAFILE_SIZE: int = 5 * 1024 * 1024  # 5MB
    ALLOWED_POST_MIME_TYPES: set = {
        "image/jpeg",
        "image/png",
        "image/webp",
    }
    MAX_POST_MEDIAFILE_COUNT: int = 1


settings = Settings()

log.info("Были получены настройки приложения из виртуальной среды")
