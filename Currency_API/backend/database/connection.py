import os
from functools import lru_cache
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL
from logging import getLogger

logger = getLogger(__name__)

# Function to get a cached SQLAlchemy engine for the PostgreSQL database
@lru_cache(maxsize=1)
def get_engine() -> Engine:
    required = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_HOST", "POSTGRES_DB")
    missing = [key for key in required if not os.getenv(key)]
    if missing:
        logger.error("Variáveis de conexão PostgreSQL ausentes: %s", ", ".join(missing))
        raise RuntimeError(
            "Variáveis de conexão PostgreSQL ausentes: " + ", ".join(missing)
        )

    return create_engine(
        URL.create(
            drivername="postgresql+psycopg2",
            username=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.environ["POSTGRES_HOST"],
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            database=os.environ["POSTGRES_DB"],
        ),
        pool_pre_ping=True,
    )