from datetime import datetime, timezone
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from include.scripts.ingestao_moeda import TABLES_BY_CURRENCY, _database_engine
from logging import getLogger

logger = getLogger(__name__)

# create bulletin dimension table metadata
metadata = sa.MetaData()

# define the bulletin dimension table structure in the database
bulletin_dimension = sa.Table(
    "bulletin_dimension", metadata,
    sa.Column("bulletin_id", sa.Integer, primary_key=True),
    sa.Column("bulletin_type", sa.String(50), nullable=False, unique=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
              default=lambda: datetime.now(timezone.utc)),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False,
              default=lambda: datetime.now(timezone.utc)),
)

# normalize bulletin type for consistent storage and comparison
def normalize_bulletin(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Tipo de boletim não informado.")
    return value.strip().upper()

logger.debug("Bulletin dimension script loaded.")

# get bulletin dimension by type
def get_bulletin_dimension(bulletin_type):

    # Normalize the bulletin type for consistent comparison and storage
    bulletin_type = normalize_bulletin(bulletin_type)

    engine = _database_engine()
    
    try:
        with engine.connect() as connection:
            row = connection.execute(
                sa.select(bulletin_dimension).where(
                    bulletin_dimension.c.bulletin_type == bulletin_type
                )
            ).first()
            return dict(row._mapping) if row is not None else None
    finally:
        engine.dispose()
logger.debug("Bulletin dimension functions defined and ready.")

# upsert bulletin dimension by type
def upsert_bulletin(bulletin_type):

    # Normalize the bulletin type and prepare for upsert into the database
    bulletin_type = normalize_bulletin(bulletin_type)

    engine = _database_engine()

    try:
        metadata.create_all(engine)
        statement = insert(bulletin_dimension).values(bulletin_type=bulletin_type)
        statement = statement.on_conflict_do_update(
            index_elements=["bulletin_type"],
            set_={"updated_at": datetime.now(timezone.utc)},
        ).returning(bulletin_dimension.c.bulletin_id)
        with engine.begin() as connection:
            return connection.execute(statement).scalar_one()
    finally:
        engine.dispose()

# process a single bulletin type
def process_bulletin_data(bulletin_type):

    result = upsert_bulletin(bulletin_type)
    logger.debug("Processed bulletin type: %s", bulletin_type)
    return result


# process all bronze bulletins
def process_bronze_bulletins():
    """Inclui também boletins intermediários retornados pela API PTAX."""
    engine = _database_engine()

    try:
        inspector = sa.inspect(engine)
        types = set()
        with engine.connect() as connection:
            for table_name in TABLES_BY_CURRENCY.values():
                if inspector.has_table(table_name):
                    table = sa.Table(table_name, sa.MetaData(), autoload_with=connection)
                    types.update(connection.execute(
                        sa.select(table.c.tipoboletim).distinct()
                    ).scalars())
        for bulletin_type in sorted(normalize_bulletin(value) for value in types):
            upsert_bulletin(bulletin_type)
    finally:
        engine.dispose()
        
logger.debug("Bronze bulletins processing defined and ready.")
