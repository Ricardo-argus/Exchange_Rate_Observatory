import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from include.scripts.ingestao_moeda import _database_engine
from include.scripts.processamento_moeda import silver


metadata = sa.MetaData()
gold = sa.Table(
    "gold_cambio", metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("currency_code_id", sa.Integer, nullable=False),
    sa.Column("bulletin_id", sa.Integer, nullable=False),
    sa.Column("data_publicacao", sa.Date, nullable=False),
    sa.Column("hora_publicacao", sa.Time, nullable=False),
    sa.Column("cotacao_compra", sa.Numeric(10, 2), nullable=False),
    sa.Column("cotacao_venda", sa.Numeric(10, 2), nullable=False),
    sa.Column("variacao_compra", sa.Numeric(10, 3)),
    sa.Column("variacao_venda", sa.Numeric(10, 3)),
    sa.Column("variacao_pct_compra", sa.Numeric(10, 3)),
    sa.Column("variacao_pct_venda", sa.Numeric(10, 3)),
    sa.UniqueConstraint("currency_code_id", "bulletin_id", "data_publicacao",
                        "hora_publicacao", name="uq_gold_cambio_moeda_boletim_data"),
)


def process_gold_data():
    engine = _database_engine()
    try:
        metadata.create_all(engine)
        columns = [
            "currency_code_id", "bulletin_id", "data_publicacao", "hora_publicacao", "cotacao_compra",
            "cotacao_venda", "variacao_compra", "variacao_venda",
            "variacao_pct_compra", "variacao_pct_venda",
        ]
        query = sa.select(
            silver.c.currency_code_id, silver.c.bulletin_id,
            sa.cast(silver.c.datahoracotacao, sa.Date),
            sa.cast(silver.c.datahoracotacao, sa.Time),
            sa.func.round(silver.c.cotacao_compra, 2),
            sa.func.round(silver.c.cotacao_venda, 2),
            sa.func.round(silver.c.variacao_compra, 3),
            sa.func.round(silver.c.variacao_venda, 3),
            sa.func.round(silver.c.variacao_pct_compra, 3),
            sa.func.round(silver.c.variacao_pct_venda, 3),
        ).select_from(silver)
        statement = insert(gold).from_select(columns, query)
        keys = ["currency_code_id", "bulletin_id", "data_publicacao", "hora_publicacao"]
        statement = statement.on_conflict_do_update(
            index_elements=keys,
            set_={name: getattr(statement.excluded, name) for name in columns if name not in keys},
        )
        with engine.begin() as connection:
            existing_columns = {
                column["name"] for column in sa.inspect(connection).get_columns("gold_cambio")
            }
            for name in ("currency_code", "currency_name", "bulletin_type"):
                if name in existing_columns:
                    connection.execute(sa.text(
                        "ALTER TABLE gold_cambio DROP COLUMN IF EXISTS {}".format(name)
                    ))
            matching_silver = sa.select(silver.c.id).where(
                silver.c.currency_code_id == gold.c.currency_code_id,
                silver.c.bulletin_id == gold.c.bulletin_id,
                sa.cast(silver.c.datahoracotacao, sa.Date) == gold.c.data_publicacao,
                sa.cast(silver.c.datahoracotacao, sa.Time) == gold.c.hora_publicacao,
            ).exists()
            connection.execute(gold.delete().where(~matching_silver))
            connection.execute(statement)
    finally:
        engine.dispose()
