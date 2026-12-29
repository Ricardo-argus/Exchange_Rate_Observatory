from datetime import date, datetime
from logging import getLogger
from typing import Optional, Union
import sqlalchemy as sa

logger = getLogger(__name__)


# Parse the incremental processing start (None means full refresh) into a midnight datetime
def parse_start(value: Union[None, str, date, datetime]) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    try:
        return datetime.combine(date.fromisoformat(str(value)[:10]), datetime.min.time())
    except ValueError as exc:
        raise ValueError("Use datas no formato AAAA-MM-DD.") from exc

# rename legacy primary key column "id" to "id_cambio" if it exists
def rename_legacy_primary_key(connection, table: sa.Table) -> bool:
    columns = {
        column["name"] for column in sa.inspect(connection).get_columns(table.name)
    }
    if "id_cambio" in columns:
        if "id" in columns:
            raise RuntimeError(
                "Tabela {} possui as colunas id e id_cambio.".format(table.name)
            )
        return False
    if "id" not in columns:
        raise RuntimeError(
            "Tabela {} não possui a chave primária id nem id_cambio.".format(table.name)
        )

    preparer = connection.dialect.identifier_preparer
    connection.execute(sa.text(
        "ALTER TABLE {} RENAME COLUMN {} TO {}".format(
            preparer.quote(table.name), preparer.quote("id"), preparer.quote("id_cambio")
        )
    ))
    logger.info("Renamed primary key column id to id_cambio in %s.", table.name)
    return True


# Ensure that numeric columns in the table have the declared precision and scale, dropping dependent views if necessary.
def ensure_numeric_columns(connection, table: sa.Table) -> bool:

    # Only proceed for PostgreSQL
    if connection.dialect.name != "postgresql":
        return False

    # Get the existing column definitions from the database
    existing = {
        column["name"]: column["type"]
        for column in sa.inspect(connection).get_columns(table.name)
    }

    # Compare the declared numeric precision/scale with the existing ones
    changes = []
    for column in table.columns:
        declared = column.type
        current = existing.get(column.name)
        if not isinstance(declared, sa.Numeric) or current is None:
            continue
        if (getattr(current, "precision", None), getattr(current, "scale", None)) != (
            declared.precision, declared.scale
        ):
            changes.append('ALTER COLUMN "{}" TYPE NUMERIC({}, {})'.format(
                column.name, declared.precision, declared.scale
            ))
        logger.info("Column %s requires migration to NUMERIC(%s, %s).", column.name, declared.precision, declared.scale)
    if not changes:
        return False
    
    # Drop dependent views before altering the table to avoid conflicts
    views = connection.execute(sa.text(
        "SELECT DISTINCT view_schema, view_name FROM information_schema.view_table_usage "
        "WHERE table_schema = current_schema() AND table_name = :table_name"
    ), {"table_name": table.name}).all()
    for view_schema, view_name in views:
        logger.warning("Removing dependent view %s.%s to migrate %s (recreated by dbt run).",
                       view_schema, view_name, table.name)
        connection.execute(sa.text(
            'DROP VIEW IF EXISTS "{}"."{}" CASCADE'.format(view_schema, view_name)
        ))

    logger.warning("Migrating numeric precision for %s: %s", table.name, ", ".join(changes))
    connection.execute(sa.text('ALTER TABLE "{}" {}'.format(table.name, ", ".join(changes))))
    return True


# Schema/logic version stored as a PostgreSQL table comment, used to force a one-time full refresh
def schema_version_matches(connection, table_name: str, version: str) -> bool:
    if connection.dialect.name != "postgresql":
        return True
    comment = sa.inspect(connection).get_table_comment(table_name).get("text")
    return comment == version

# Set the schema/logic version for the table as a PostgreSQL table comment.
def set_schema_version(connection, table_name: str, version: str) -> None:
    if connection.dialect.name != "postgresql":
        return
    connection.execute(sa.text(
        "COMMENT ON TABLE \"{}\" IS '{}'".format(table_name, version.replace("'", "''"))
    ))
