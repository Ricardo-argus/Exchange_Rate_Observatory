import os
import pandas as pd
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from logging import getLogger

logger = getLogger(__name__)

# Database connection string for PostgreSQL
CONN_STR = (
    f"postgresql+psycopg2://{os.getenv('POSTGRES_USER')}:{os.getenv('POSTGRES_PASSWORD')}"
    f"@{os.getenv('POSTGRES_HOST')}:{os.getenv('POSTGRES_PORT')}/{os.getenv('POSTGRES_DB')}"
)
engine = sa.create_engine(CONN_STR)

def joins_cambio():

    # Read gold exchange rate data for USD and EUR currencies from the database
    with engine.connect() as connection:
        query = sa.text(
            "SELECT g.*, b.bulletin_type AS tipoboletim FROM gold_cambio g "
            "JOIN currency_dimension c ON c.currency_code_id = g.currency_code_id "
            "JOIN bulletin_dimension b ON b.bulletin_id = g.bulletin_id "
            "WHERE c.currency_code = :currency ORDER BY g.data_publicacao, g.hora_publicacao"
        )
        gold_dol = pd.read_sql(query, connection, params={"currency": "USD"})
        gold_euro = pd.read_sql(query, connection, params={"currency": "EUR"})

    # Remove duplicate records based on publication date and bulletin type, keeping the last occurrence
    gold_dol = gold_dol.drop_duplicates(subset=["data_publicacao", "tipoboletim"], keep="last")
    gold_euro = gold_euro.drop_duplicates(subset=["data_publicacao", "tipoboletim"], keep="last")

    # Merge the USD and EUR gold data on publication date and bulletin type
    euro_dol = pd.merge(
        gold_dol,
        gold_euro,
        left_on=["data_publicacao", "tipoboletim"],
        right_on=["data_publicacao", "tipoboletim"],
        how="inner",
        suffixes=("_dol", "_euro")
    )

    # Select and rename relevant columns for further processing
    euro_dol = euro_dol[[
        "data_publicacao", "tipoboletim", "hora_publicacao_dol", "hora_publicacao_euro",
        "cotacao_venda_dol", "cotacao_venda_euro",
        "cotacao_compra_dol", "cotacao_compra_euro"
    ]]

    # Calculate variations between USD and EUR exchange rates
    euro_dol["variacao_compra_moeda"] = (euro_dol["cotacao_compra_dol"] - euro_dol["cotacao_compra_euro"]).round(3)
    euro_dol["variacao_venda_moeda"] = (euro_dol["cotacao_venda_dol"] - euro_dol["cotacao_venda_euro"]).round(3)

    # Prepare the data for insertion into the consolidated table
    rows = euro_dol.to_dict(orient="records")

    metadata = sa.MetaData()

    # Define the consolidated exchange rate table for EUR/USD
    cambio_eur_usd = sa.Table(
        "cambio_eur_usd",
        metadata,
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("data_publicacao", sa.Date, nullable=False),
        sa.Column("hora_publicacao_dol", sa.Time, nullable=False),
        sa.Column("hora_publicacao_euro", sa.Time, nullable=False),
        sa.Column("cotacao_venda_dol", sa.Numeric(10,2)),
        sa.Column("cotacao_venda_euro", sa.Numeric(10,2)),
        sa.Column("cotacao_compra_dol", sa.Numeric(10,2)),
        sa.Column("cotacao_compra_euro", sa.Numeric(10,2)),
        sa.Column("variacao_compra_moeda", sa.Numeric(10,3)),
        sa.Column("variacao_venda_moeda", sa.Numeric(10,3)),
        sa.Column("tipoboletim", sa.String(50), nullable=False), 
        sa.UniqueConstraint("data_publicacao", "tipoboletim", name="unq_data_boletim"),
        extend_existing=True
    )
    logger.info("Defined the consolidated exchange rate table for EUR/USD.")

    metadata.create_all(engine)

    with engine.begin() as conn:
        
        # Clear existing records in the consolidated table before inserting new data
        logger.info("Clearing existing records in the consolidated table.")
        conn.execute(cambio_eur_usd.delete())
        if not rows:
            logger.info("No new rows to insert into the consolidated table.")
            return
        for start in range(0, len(rows), 500):
            conn.execute(insert(cambio_eur_usd).values(rows[start:start + 500]))