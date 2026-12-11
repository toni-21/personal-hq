from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL, Engine, create_engine


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HQ_DB_")
    host: str = "db"
    name: str = "personal_hq"
    user: str = "hq_app"
    password: SecretStr


@lru_cache
def engine() -> Engine:
    config = Settings()
    url = URL.create(
        "postgresql+psycopg",
        username=config.user,
        password=config.password.get_secret_value(),
        host=config.host,
        database=config.name,
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_timeout=3,
        hide_parameters=True,
        connect_args={"connect_timeout": 3, "options": "-c statement_timeout=4000"},
    )
