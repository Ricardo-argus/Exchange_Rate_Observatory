from datetime import datetime, timezone
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from include.scripts.ingestao_moeda import _database_engine
from logging import getLogger

logger = getLogger(__name__)

# create currency dimension table metadata
metadata = sa.MetaData()

# define the currency dimension table structure in the database
currency_dimension = sa.Table(
    "currency_dimension", metadata,
    sa.Column("currency_code_id", sa.Integer, primary_key=True),
    sa.Column("currency_code", sa.String(10), nullable=False, unique=True),
    sa.Column("currency_name", sa.String(100), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
              default=lambda: datetime.now(timezone.utc)),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
              default=lambda: datetime.now(timezone.utc)),
)

# mapping of currency codes to their names
CURRENCY_NAMES = {
    "USD": "Dólar Americano",
    "EUR": "Euro",
    "GBP": "Libra Esterlina",
    "AUD": "Dólar Australiano",
    "CAD": "Dólar Canadense",
    "JPY": "Iene Japonês",
    "CHF": "Franco Suíço",
    "DKK": "Coroa Dinamarquesa",
    "SEK": "Coroa Sueca",
    "NOK": "Coroa Norueguesa"
}


# get currency dimension by code
def get_currency_dimension(currency_code):
    engine = _database_engine()
    try:
        with engine.connect() as connection:
            row = connection.execute(
                sa.select(currency_dimension).where(
                    currency_dimension.c.currency_code == currency_code.upper()
                )
            ).first()
            return dict(row._mapping) if row is not None else None
    finally:
        engine.dispose()

    logger.debug("Currency dimension script loaded and ready.")
    
# upsert currency dimension by code
def upsert_currency(currency_code, currency_name):
    engine = _database_engine()
    try:
        metadata.create_all(engine)
        statement = insert(currency_dimension).values(
            currency_code=currency_code.upper(), currency_name=currency_name
        )
        statement = statement.on_conflict_do_update(
            index_elements=["currency_code"],
            set_={"currency_name": statement.excluded.currency_name,
                  "updated_at": datetime.now(timezone.utc)},
        ).returning(currency_dimension.c.currency_code_id)
        with engine.begin() as connection:
            return connection.execute(statement).scalar_one()
    finally:
        engine.dispose()
    logger.debug("Currency upsert function defined and ready.")

# process a single currency type
def process_currency_type_data(currency_code):
    currency_code = currency_code.upper()
    if currency_code not in CURRENCY_NAMES:
        raise ValueError("Nome não configurado para a moeda {}".format(currency_code))
    result = upsert_currency(currency_code, CURRENCY_NAMES[currency_code])
    logger.debug("Processed currency code: %s", currency_code)
    return result
