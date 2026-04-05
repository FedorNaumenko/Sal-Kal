from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql://salkal:salkal@localhost:5432/salkal"

    model_config = {"env_file": ".env"}


settings = Settings()
