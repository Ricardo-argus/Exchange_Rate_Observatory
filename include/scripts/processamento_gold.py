import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from include.scripts.ingestao_moeda import _database_engine
from include.scripts.processamento_moeda import silver
from include.scripts.schema_utils import (
    ensure_numeric_columns, parse_start, rename_legacy_primary_key,
)
from logging import getLogger

logger = getLogger(__name__)

# Define the gold exchange rate table and its processing function.
# Quotes keep the 4 decimal places published by PTAX 
metadata = sa.MetaData()

gold = sa.Table(
    "gold_cambio", metadata,
    sa.Column("id_cambio", sa.Integer, primary_key=True),
    sa.Column("currency_code_id", sa.Integer, nullable=False),
    sa.Column("bulletin_id", sa.Integer, nullable=False),
    sa.Column("data_publicacao", sa.Date, nullable=False),
    sa.Column("hora_publicacao", sa.Time, nullable=False),
    sa.Column("cotacao_compra", sa.Numeric(10, 4), nullable=False),
    sa.Column("cotacao_venda", sa.Numeric(10, 4), nullable=False),
    sa.Column("variacao_compra", sa.Numeric(10, 4)),
    sa.Column("variacao_venda", sa.Numeric(10, 4)),
    sa.Column("variacao_pct_compra", sa.Numeric(10, 4)),
    sa.Column("variacao_pct_venda", sa.Numeric(10, 4)),
    sa.UniqueConstraint("currency_code_id", "bulletin_id", "data_publicacao",
                        "hora_publicacao", name="uq_gold_cambio_moeda_boletim_data"),
)

# Function to process and insert gold exchange rate data into the database.
# With `start_date`, only Silver quotes from that date onwards are processed; without it, full refresh.
def process_gold_data(start_date=None):
    start = parse_start(start_date)
    engine = _database_engine()
    try:
        metadata.create_all(engine)
        columns = [
            "currency_code_id", "bulletin_id", "data_publicacao", "hora_publicacao", "cotacao_compra",
            "cotacao_venda", "variacao_compra", "variacao_venda",
            "variacao_pct_compra", "variacao_pct_venda",
        ]

        # Execute the insert statement within a transaction block
        with engine.begin() as connection:
            rename_legacy_primary_key(connection, silver)
            rename_legacy_primary_key(connection, gold)
            existing_columns = {
                column["name"] for column in sa.inspect(connection).get_columns("gold_cambio")
            }
            for name in ("currency_code", "currency_name", "bulletin_type"):
                if name in existing_columns:
                    connection.execute(sa.text(
                        "ALTER TABLE gold_cambio DROP COLUMN IF EXISTS {}".format(name)
                    ))

            # Values previously truncated to 2 decimals must be rebuilt from Silver
            if ensure_numeric_columns(connection, gold) and start is not None:
                logger.warning("Precisão da Gold migrada: executando reprocessamento completo.")
                start = None

            # Define the columns to be used for inserting data into the gold table
            query = sa.select(
                silver.c.currency_code_id, silver.c.bulletin_id,
                sa.cast(silver.c.datahoracotacao, sa.Date),
                sa.cast(silver.c.datahoracotacao, sa.Time),
                silver.c.cotacao_compra,
                silver.c.cotacao_venda,
                silver.c.variacao_compra,
                silver.c.variacao_venda,
                silver.c.variacao_pct_compra,
                silver.c.variacao_pct_venda,
            ).select_from(silver)
            if start is not None:
                query = query.where(silver.c.datahoracotacao >= start)

            logger.info("Executing query to select silver data for insertion into gold table.")

            # Insert the selected silver data into the gold table, handling conflicts on unique keys
            statement = insert(gold).from_select(columns, query)

            keys = ["currency_code_id", "bulletin_id", "data_publicacao", "hora_publicacao"]

            # Define the conflict resolution strategy for the insert statement
            statement = statement.on_conflict_do_update(
                index_elements=keys,
                set_={name: getattr(statement.excluded, name) for name in columns if name not in keys},
            )

            # Gold records without a matching silver record (within the processed window)
            matching_silver = sa.select(silver.c.id_cambio).where(
                silver.c.currency_code_id == gold.c.currency_code_id,
                silver.c.bulletin_id == gold.c.bulletin_id,
                sa.cast(silver.c.datahoracotacao, sa.Date) == gold.c.data_publicacao,
                sa.cast(silver.c.datahoracotacao, sa.Time) == gold.c.hora_publicacao,
            ).exists()
            orphan_filter = ~matching_silver
            if start is not None:
                orphan_filter = sa.and_(orphan_filter, gold.c.data_publicacao >= start.date())

            # Delete gold records that do not have a matching silver record
            connection.execute(gold.delete().where(orphan_filter))

            logger.info("Executing insert statement for gold data.")
            connection.execute(statement)
    finally:
        engine.dispose()

    return {"start_date": start.date().isoformat() if start is not None else None}
