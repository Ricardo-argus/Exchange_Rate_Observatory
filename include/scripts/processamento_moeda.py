import logging
import pandas as pd
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from include.scripts.dimensao_bulletin import bulletin_dimension, normalize_bulletin
from include.scripts.dimensao_currency import currency_dimension
from include.scripts.ingestao_moeda import TABLES_BY_CURRENCY, _database_engine
from logging import getLogger

logger = getLogger(__name__)

# Metadata including currency and bulletin dimensions and the silver exchange rate table
metadata = sa.MetaData()

currency_dimension.to_metadata(metadata)
bulletin_dimension.to_metadata(metadata)

# Define the silver exchange rate table with its columns and constraints
silver = sa.Table(
    "silver_cambio", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("currency_code_id", sa.Integer,
              sa.ForeignKey("currency_dimension.currency_code_id"), nullable=False),
    sa.Column("bulletin_id", sa.Integer,
              sa.ForeignKey("bulletin_dimension.bulletin_id"), nullable=False),
    sa.Column("datahoracotacao", sa.TIMESTAMP, nullable=False),
    sa.Column("cotacao_compra", sa.Numeric(10, 4), nullable=False),
    sa.Column("cotacao_venda", sa.Numeric(10, 4), nullable=False),
    sa.Column("variacao_compra", sa.Numeric(10, 4)),
    sa.Column("variacao_venda", sa.Numeric(10, 4)),
    sa.Column("variacao_pct_compra", sa.Numeric(10, 4)),
    sa.Column("variacao_pct_venda", sa.Numeric(10, 4)),
    sa.UniqueConstraint("currency_code_id", "bulletin_id", "datahoracotacao",
                        name="uq_silver_cambio_moeda_boletim_data"),
)

# Function to calculate variations in silver exchange rates
def _calculate_variations(quotes):
    quotes = quotes.copy()
    for kind in ("venda", "compra"):
        column = quotes["cotacao_{}".format(kind)]
        previous = column.shift(1)
        quotes["variacao_{}".format(kind)] = (column - previous).round(2)
        quotes["variacao_pct_{}".format(kind)] = (
            (column - previous) / previous.where(previous != 0) * 100
        ).round(2)

    logger.debug("Calculated variations for quotes:\n%s", quotes)
    return quotes.fillna(0)



# Function to process and insert silver exchange rate data into the database
def process_silver_data():

    engine = _database_engine()

    try:
        silver.create(engine, checkfirst=True)
        inspector = sa.inspect(engine)


        with engine.begin() as connection:
            currencies = dict(connection.execute(sa.select(
                currency_dimension.c.currency_code, currency_dimension.c.currency_code_id
            )).all())

            # Retrieve bulletin types and their corresponding IDs from the database
            bulletins = dict(connection.execute(sa.select(
                bulletin_dimension.c.bulletin_type, bulletin_dimension.c.bulletin_id
            )).all())

            # Process each currency and its corresponding bronze table for silver exchange rates
            for code, table_name in TABLES_BY_CURRENCY.items():
                if not inspector.has_table(table_name):
                    logger.info("Tabela Bronze %s ainda não existe", table_name)
                    continue
                if code not in currencies:
                    logger.error("Currency code %s not found in the currency dimension table.", code)
                    raise ValueError("Moeda ausente da dimensão: {}".format(code))

                # Load the bronze table for the current currency
                bronze = sa.Table(table_name, sa.MetaData(), autoload_with=connection)

                # Read the silver exchange rate quotes from the bronze table
                quotes = pd.read_sql(sa.select(
                    bronze.c.cotacao_compra, bronze.c.cotacao_venda,
                    bronze.c.datahoracotacao, bronze.c.tipoboletim,
                ).order_by(bronze.c.datahoracotacao, bronze.c.tipoboletim), connection)

                # If no quotes are found, delete existing silver records for this currency and continue
                if quotes.empty:
                    connection.execute(silver.delete().where(
                        silver.c.currency_code_id == currencies[code]
                    ))
                    continue

                # Normalize the bulletin type and check for missing bulletins in the dimension table
                quotes["tipoboletim"] = quotes["tipoboletim"].map(normalize_bulletin)

                # Identify any bulletin types in the quotes that are missing from the dimension table
                missing = set(quotes["tipoboletim"]) - set(bulletins)
                logger.debug("Missing bulletins: %s", sorted(missing))

                if missing:
                    logger.error("Boletins ausentes da dimensão: %s", sorted(missing))
                    raise ValueError("Boletins ausentes da dimensão: {}".format(sorted(missing)))

                # Calculate variations in the exchange rate quotes before inserting into the silver table
                quotes = _calculate_variations(quotes)
                quotes["currency_code_id"] = currencies[code]
                quotes["bulletin_id"] = quotes.pop("tipoboletim").map(bulletins)

                # Convert the quotes DataFrame to a list of dictionaries for insertion into the database
                rows = quotes.to_dict(orient="records")

                # Determine which existing silver records are obsolete and need to be deleted
                current_keys = {(row["bulletin_id"], row["datahoracotacao"]) for row in rows}

                # Fetch existing silver records for this currency from the database
                existing = connection.execute(sa.select(
                    silver.c.id, silver.c.bulletin_id, silver.c.datahoracotacao
                ).where(silver.c.currency_code_id == currencies[code]))

                # Identify obsolete silver records that are no longer present in the current set of quotes
                obsolete = [row.id for row in existing
                            if (row.bulletin_id, row.datahoracotacao) not in current_keys]

                # Delete obsolete silver records in batches of 500
                for start in range(0, len(obsolete), 500):
                    connection.execute(silver.delete().where(
                        silver.c.id.in_(obsolete[start:start + 500])
                    ))
                    
                # Insert or update silver records in batches of 500
                for start in range(0, len(rows), 500):
                    statement = insert(silver).values(rows[start:start + 500])
                    statement = statement.on_conflict_do_update(
                        index_elements=["currency_code_id", "bulletin_id", "datahoracotacao"],
                        set_={column: getattr(statement.excluded, column) for column in (
                            "cotacao_compra", "cotacao_venda", "variacao_compra",
                            "variacao_venda", "variacao_pct_compra", "variacao_pct_venda",
                        )},
                    )
                    connection.execute(statement)
    finally:
        engine.dispose()
