import logging
import pandas as pd
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from include.scripts.dimensao_bulletin import bulletin_dimension, normalize_bulletin
from include.scripts.dimensao_currency import currency_dimension
from include.scripts.ingestao_moeda import TABLES_BY_CURRENCY, _database_engine
from include.scripts.schema_utils import (
    parse_start, rename_legacy_primary_key, schema_version_matches, set_schema_version,
)
from logging import getLogger

logger = getLogger(__name__)

# Metadata including currency and bulletin dimensions and the silver exchange rate table
metadata = sa.MetaData()

currency_dimension.to_metadata(metadata)
bulletin_dimension.to_metadata(metadata)

# Define the silver exchange rate table with its columns and constraints
silver = sa.Table(
    "silver_cambio", metadata,
    sa.Column("id_cambio", sa.Integer, primary_key=True),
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

# Bump to force a one-time full Silver refresh when the variation logic changes
SILVER_SCHEMA_VERSION = "silver_cambio:v2-variacao-por-boletim"


# Function to calculate variations in silver exchange rates, comparing each quote
# only with the previous quote of the same bulletin type
def _calculate_variations(quotes):
    quotes = quotes.sort_values(["tipoboletim", "datahoracotacao"], kind="stable")
    quotes = quotes.reset_index(drop=True)
    grouped = quotes.groupby("tipoboletim", sort=False)
    for kind in ("venda", "compra"):
        column = quotes["cotacao_{}".format(kind)]
        previous = grouped["cotacao_{}".format(kind)].shift(1)
        difference = column - previous
        quotes["variacao_{}".format(kind)] = difference.round(4)
        quotes["variacao_pct_{}".format(kind)] = (
            difference / previous.where(previous != 0) * 100
        ).round(4)

    logger.debug("Calculated variations for quotes:\n%s", quotes)
    return quotes.fillna(0)


# Read bronze quotes from `start` onwards plus, per bulletin, the last quote before `start`
# (flagged as anchor) so incremental variations match a full recomputation
def _read_bronze_quotes(connection, bronze, start):
    columns = (
        bronze.c.cotacao_compra, bronze.c.cotacao_venda,
        bronze.c.datahoracotacao, bronze.c.tipoboletim,
    )
    query = sa.select(*columns)
    if start is not None:
        query = query.where(bronze.c.datahoracotacao >= start)
    quotes = pd.read_sql(query.order_by(bronze.c.datahoracotacao, bronze.c.tipoboletim), connection)
    quotes["anchor"] = False
    if start is None:
        return quotes

    ranked = sa.select(
        *columns,
        sa.func.row_number().over(
            partition_by=bronze.c.tipoboletim, order_by=bronze.c.datahoracotacao.desc()
        ).label("rn"),
    ).where(bronze.c.datahoracotacao < start).subquery()
    anchors = pd.read_sql(sa.select(
        ranked.c.cotacao_compra, ranked.c.cotacao_venda,
        ranked.c.datahoracotacao, ranked.c.tipoboletim,
    ).where(ranked.c.rn == 1), connection)
    if anchors.empty:
        return quotes
    anchors["anchor"] = True
    if quotes.empty:
        return anchors
    return pd.concat([anchors, quotes], ignore_index=True)


# Function to process and insert silver exchange rate data into the database.
# With `start_date`, only quotes from that date onwards are recalculated; without it, full refresh.
# Returns the effective start date 
def process_silver_data(start_date=None):

    start = parse_start(start_date)
    engine = _database_engine()

    try:
        silver.create(engine, checkfirst=True)
        inspector = sa.inspect(engine)


        with engine.begin() as connection:
            rename_legacy_primary_key(connection, silver)
            if start is not None and not schema_version_matches(
                connection, silver.name, SILVER_SCHEMA_VERSION
            ):
                logger.warning("Versão da Silver desatualizada: executando reprocessamento completo.")
                start = None

            # Retrieve the mapping of currency codes and bulletin types from the database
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

                # Read the bronze quotes to process (plus previous-quote anchors in incremental mode)
                quotes = _read_bronze_quotes(connection, bronze, start)

                rows = []
                if not quotes.empty:
                    # Normalize the bulletin type and check for missing bulletins in the dimension table
                    quotes["tipoboletim"] = quotes["tipoboletim"].map(normalize_bulletin)

                    # Identify any bulletin types in the quotes that are missing from the dimension table
                    missing = set(quotes["tipoboletim"]) - set(bulletins)
                    logger.debug("Missing bulletins: %s", sorted(missing))

                    if missing:
                        logger.error("Boletins ausentes da dimensão: %s", sorted(missing))
                        raise ValueError("Boletins ausentes da dimensão: {}".format(sorted(missing)))

                    # Calculate variations, then discard the anchors (already stored in Silver)
                    quotes = _calculate_variations(quotes)
                    quotes = quotes[~quotes.pop("anchor").astype(bool)]
                    quotes["currency_code_id"] = currencies[code]
                    quotes["bulletin_id"] = quotes.pop("tipoboletim").map(bulletins)

                    # Convert the quotes DataFrame to a list of dictionaries for insertion into the database
                    rows = quotes.to_dict(orient="records")

                # Determine which existing silver records are obsolete and need to be deleted
                current_keys = {(row["bulletin_id"], row["datahoracotacao"]) for row in rows}

                # Fetch existing silver records for this currency (within the processed window)
                existing_query = sa.select(
                    silver.c.id_cambio, silver.c.bulletin_id, silver.c.datahoracotacao
                ).where(silver.c.currency_code_id == currencies[code])
                if start is not None:
                    existing_query = existing_query.where(silver.c.datahoracotacao >= start)
                existing = connection.execute(existing_query)

                # Identify obsolete silver records that are no longer present in the current set of quotes
                obsolete = [row.id_cambio for row in existing
                            if (row.bulletin_id, row.datahoracotacao) not in current_keys]

                # Delete obsolete silver records in batches of 500
                for offset in range(0, len(obsolete), 500):
                    connection.execute(silver.delete().where(
                        silver.c.id_cambio.in_(obsolete[offset:offset + 500])
                    ))
                    
                # Insert or update silver records in batches of 500
                for offset in range(0, len(rows), 500):
                    statement = insert(silver).values(rows[offset:offset + 500])
                    statement = statement.on_conflict_do_update(
                        index_elements=["currency_code_id", "bulletin_id", "datahoracotacao"],
                        set_={column: getattr(statement.excluded, column) for column in (
                            "cotacao_compra", "cotacao_venda", "variacao_compra",
                            "variacao_venda", "variacao_pct_compra", "variacao_pct_venda",
                        )},
                    )
                    connection.execute(statement)

            if start is None:
                set_schema_version(connection, silver.name, SILVER_SCHEMA_VERSION)
    finally:
        engine.dispose()

    return {"start_date": start.date().isoformat() if start is not None else None}
