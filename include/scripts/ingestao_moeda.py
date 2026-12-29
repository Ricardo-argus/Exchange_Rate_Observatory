import os
from datetime import date, datetime
from typing import Dict, List, Optional
import requests
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from include.scripts.schema_utils import rename_legacy_primary_key
from logging import getLogger

logger = getLogger(__name__)


# Mapping of currency codes to their respective database tables
TABLES_BY_CURRENCY = {
    "USD": "bronze_dol_cambio",
    "EUR": "bronze_euro_cambio",
    "GBP": "bronze_libra_cambio",
    "AUD": "bronze_dolar_australiano_cambio",
    "CAD": "bronze_dolar_canadense_cambio",
    "JPY": "bronze_iene_japones_cambio",
    "CHF": "bronze_franco_suico_cambio",
    "DKK": "bronze_coroa_dinamarquesa_cambio",
    "SEK": "bronze_coroa_sueca_cambio",
    "NOK": "bronze_coroa_norueguesa_cambio"
}

# Allowed bulletin types for filtering quotes
ALLOWED_BULLETINS = {"TODOS", "Abertura", "Fechamento", "Intermediário"}

# Create and return a database engine for PostgreSQL connection
def _database_engine():
    required = ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_HOST", "POSTGRES_DB")
    missing = [key for key in required if not os.getenv(key)]
    if missing:     
        raise RuntimeError(
            "Variáveis de conexão PostgreSQL ausentes: " + ", ".join(missing)
        )
    logger.debug("Database engine function defined for PostgreSQL connection.")

    return sa.create_engine(
        sa.engine.URL.create(
            drivername="postgresql+psycopg2",
            username=os.environ["POSTGRES_USER"],
            password=os.environ["POSTGRES_PASSWORD"],
            host=os.environ["POSTGRES_HOST"],
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            database=os.environ["POSTGRES_DB"],
        ),
        pool_pre_ping=True,
    )

# Parse a date string or return the default date if None
def _parse_date(value: Optional[str], default: date) -> date:
    if value is None:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        logger.debug("Date parsing failed for value: %s", value)

        raise ValueError("Use datas no formato AAAA-MM-DD.") from exc


# Parse a quote timestamp string into a datetime object
def _parse_quote_timestamp(value: str) -> datetime:
    timestamp_format = "%Y-%m-%d %H:%M:%S"
    if "." in value:
        timestamp_format += ".%f"
    return datetime.strptime(value, timestamp_format)

# Fetch currency quotes from the Central Bank API for a given period
def _fetch_quotes(currency: str, start_date: date, end_date: date) -> List[Dict[str, object]]:
    url = (
        "https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
        "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,"
        "dataFinalCotacao=@dataFinalCotacao)"
    )
    params = {
        "@moeda": "'{}'".format(currency),
        "@dataInicial": "'{}'".format(start_date.strftime("%m-%d-%Y")),
        "@dataFinalCotacao": "'{}'".format(end_date.strftime("%m-%d-%Y")),
        "$top": "10000",
        "$format": "json",
        "$select": "cotacaoCompra,cotacaoVenda,dataHoraCotacao,tipoBoletim",
        "$orderby": "dataHoraCotacao",
    }
    logger.debug("Fetching quotes from Central Bank API for currency: %s, start_date: %s, end_date: %s", currency, start_date, end_date)
    logger.debug("Request URL: %s", url)
    logger.debug("Request params: %s", params)

    response = requests.get(url, params=params, timeout=(10, 60))

    logger.debug("Received response with status code: %s", response.status_code)

    logger.debug("Raising for status if response indicates an error.")
    response.raise_for_status()
    
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("value"), list):

        logger.error("Unexpected response payload: %s", payload)
        raise ValueError("Resposta inesperada da API PTAX do Banco Central.")
    return payload["value"]


# Function to ingest currency data from the Central Bank API into the database
def ingest_currency_data(currency: str, start_date: Optional[str] = None, end_date: Optional[str] = None, bulletin: str = "TODOS",) -> int:
    if currency not in TABLES_BY_CURRENCY:
        raise ValueError("Moeda não suportada pelo pipeline: {}".format(currency))
    if bulletin not in ALLOWED_BULLETINS:
        raise ValueError("Tipo de boletim não suportado: {}".format(bulletin))

    today = date.today()

    start = _parse_date(start_date, today)

    end = _parse_date(end_date, today)

    logger.debug("Parsed start date: %s", start)
    if start > end:
        raise ValueError("A data inicial deve ser anterior à data final.")
    if end > today:
        raise ValueError("A data final não pode estar no futuro.")

    # Fetch raw quotes from the Central Bank API for the specified currency and date range
    raw_quotes = _fetch_quotes(currency, start, end)
    if bulletin != "TODOS":
        raw_quotes = [
            item for item in raw_quotes if item.get("tipoBoletim") == bulletin
        ]

    rows = [
        {
            "cotacao_compra": float(item["cotacaoCompra"]),
            "cotacao_venda": float(item["cotacaoVenda"]),
            "datahoracotacao": _parse_quote_timestamp(item["dataHoraCotacao"]),
            "tipoboletim": str(item["tipoBoletim"]),
        }
        for item in raw_quotes
    ]
    logger.debug("Prepared rows for insertion: %s", rows)
    
    # Prepare the metadata and table definition for the currency quotes
    metadata = sa.MetaData()

    # Define the table structure for the currency quotes in the database
    table = sa.Table(
        TABLES_BY_CURRENCY[currency],
        metadata,
        sa.Column("id_cambio", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("cotacao_compra", sa.Numeric(10, 4)),
        sa.Column("cotacao_venda", sa.Numeric(10, 4)),
        sa.Column("datahoracotacao", sa.TIMESTAMP, nullable=False, unique=True),
        sa.Column("tipoboletim", sa.String(50)),
    )

    engine = _database_engine()

    # Create the database engine for executing SQL statements
    try:
        metadata.create_all(engine)
        if not rows:
            with engine.begin() as connection:
                rename_legacy_primary_key(connection, table)
            return 0

        statement = insert(table).values(rows)
        statement = statement.on_conflict_do_update(
            index_elements=["datahoracotacao"],
            set_={
                "cotacao_compra": statement.excluded.cotacao_compra,
                "cotacao_venda": statement.excluded.cotacao_venda,
                "tipoboletim": statement.excluded.tipoboletim,
            },
        )
        with engine.begin() as connection:
            rename_legacy_primary_key(connection, table)
            connection.execute(statement)
            logger.debug("Executed insert statement for currency: %s", currency)
    finally:
        engine.dispose()

    return len(rows)