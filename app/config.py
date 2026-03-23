import os

from pydantic_settings import BaseSettings


class DevelopmentConfig(BaseSettings):
    DEBUG: bool = False
    DATABASE_URL: str = ""  # Heroku provides this directly
    DB_HOST: str = ""
    DB_PORT: str = ""
    DB_NAME: str = ""
    DB_USER: str = ""
    DB_PASSWORD: str = ""
    SECRET_KEY: str = ""
    PERMIT_URL: str = ""
    PERMIT_TOKEN: str = ""
    SUPER_ADMIN_ID: str = ""
    SUPER_ADMIN_EMAIL: str = ""
    SUPER_ADMIN_USERNAME: str = ""
    SUPER_ADMIN_PASSWORD: str = ""
    SENTRY_SDK: str = ""
    # S3Storage
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_S3_USE_SSL: str = ""
    AWS_STORAGE_BUCKET_NAME: str = ""
    AWS_BUCKET_REGION: str = ""
    AWS_BUCKET_NAME: str = ""

    # Email server details
    SMTP_HOST: str = ""
    SMTP_PORT: str = ""
    SMTP_EMAIL: str = ""
    SMTP_PASS: str = ""
    HRMS_LINK: str = ""

    SWAGGER_USERNAME: str = ""
    SWAGGER_PASSWORD: str = ""

    LATITUDE: float = 0.0
    LONGITUDE: float = 0.0

    MASTER_OTP: str = ""

    API_KEY_CONFIG_LIST:  list = []

    class Config:
        env_file = ".env"
        extra = "allow"

    @property
    def SQLALCHEMY_DATABASE_URI(self):
        # Heroku provides DATABASE_URL as postgres:// — SQLAlchemy requires postgresql://
        if self.DATABASE_URL:
            return self.DATABASE_URL.replace("postgres://", "postgresql://", 1)
        return f"postgresql://{self.DB_USER}:{self.DB_PASSWORD}@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"

    @property
    def swagger_username(self):
        return self.SWAGGER_USERNAME

    @property
    def swagger_password(self):
        return self.SWAGGER_PASSWORD


settings = DevelopmentConfig()
