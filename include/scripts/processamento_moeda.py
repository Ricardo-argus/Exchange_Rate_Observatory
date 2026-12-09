import logging

import pandas as pd
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from include.scripts.ingestao_moeda import TABLES_BY_CURRENCY, _database_engine


logger = logging.getLogger(__name__)

SILVER_TABLES_BY_CURRENCY = {
    "USD": "silver_dol_cambio",
    "EUR": "silver_euro_cambio",
    "GBP": "silver_libra_cambio",
}


def _calculate_variations(quotes):
    quotes = quotes.copy()
    for kind in ("venda", "compra"):
        column = quotes["cotacao_{}".format(kind)]
        quotes["variacao_{}".format(kind)] = (column - column.shift(1)).round(2)
        quotes["variacao_pct_{}".format(kind)] = (column.pct_change() * 100).round(2)
    return quotes.fillna(0)


def process_currency_data(currency):
    if currency not in TABLES_BY_CURRENCY or currency not in SILVER_TABLES_BY_CURRENCY:
        raise ValueError("Moeda não suportada pelo pipeline: {}".format(currency))

    metadata = sa.MetaData()
    silver = sa.Table(
        SILVER_TABLES_BY_CURRENCY[currency],
        metadata,
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("cotacao_compra", sa.Numeric(10, 4), nullable=False),
        sa.Column("cotacao_venda", sa.Numeric(10, 4), nullable=False),
        sa.Column("datahoracotacao", sa.TIMESTAMP, nullable=False, unique=True),
        sa.Column("variacao_venda", sa.Numeric(10, 4)),
        sa.Column("variacao_compra", sa.Numeric(10, 4)),
        sa.Column("variacao_pct_venda", sa.Numeric(10, 4)),
        sa.Column("variacao_pct_compra", sa.Numeric(10, 4)),
        sa.Column("tipoboletim", sa.String(50)),
    )

    engine = _database_engine()
    try:
        with engine.connect() as connection:
            quotes = pd.read_sql(
                sa.text("SELECT * FROM {} ORDER BY datahoracotacao".format(
                    TABLES_BY_CURRENCY[currency]
                )),
                connection,
            )
        rows = _calculate_variations(quotes).to_dict(orient="records")
        metadata.create_all(engine)
        with engine.begin() as connection:
            connection.execute(silver.delete())
            if rows:
                statement = insert(silver).values(rows)
                statement = statement.on_conflict_do_update(
                    index_elements=["datahoracotacao"],
                    set_={
                        column: getattr(statement.excluded, column)
                        for column in (
                            "cotacao_compra", "cotacao_venda", "tipoboletim",
                            "variacao_venda", "variacao_compra",
                            "variacao_pct_venda", "variacao_pct_compra",
                        )
                    },
                )
                connection.execute(statement)
        logger.info("Processadas %d cotações de %s na camada Silver", len(rows), currency)
    finally:
        engine.dispose()