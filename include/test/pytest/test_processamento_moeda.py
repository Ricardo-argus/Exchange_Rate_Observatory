import os
import unittest
import uuid
from unittest.mock import patch
import pandas as pd
import sqlalchemy as sa
from include.scripts.dimensao_bulletin import normalize_bulletin
from include.scripts.ingestao_moeda import TABLES_BY_CURRENCY, _database_engine
from include.scripts.processamento_moeda import _calculate_variations


# Unit tests for processing currency data, including variation calculations and bulletin normalization
class CurrencyProcessingTests(unittest.TestCase):
    def test_variations_and_zero_denominator(self):
        quotes = pd.DataFrame({
            "cotacao_compra": [0.0, 5.0, 5.25],
            "cotacao_venda": [5.1, 5.61, 5.1],
        })
        result = _calculate_variations(quotes)
        self.assertEqual(result["variacao_compra"].tolist(), [0.0, 5.0, 0.25])
        self.assertEqual(result["variacao_pct_compra"].tolist(), [0.0, 0.0, 5.0])
        self.assertEqual(result["variacao_pct_venda"].tolist(), [0.0, 10.0, -9.09])
        self.assertNotIn("variacao_compra", quotes)

    def test_bulletin_normalization_and_invalid_value(self):
        self.assertEqual(normalize_bulletin(" Fechamento "), "FECHAMENTO")
        for value in (None, "", "  "):
            with self.subTest(value=value), self.assertRaises(ValueError):
                normalize_bulletin(value)

# Integration tests for PostgreSQL processing of currency data
@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "PostgreSQL integration disabled")
class PostgresProcessingTests(unittest.TestCase):
    def test_consolidation_repeatability_and_missing_bronze(self):
        from include.scripts.dimensao_bulletin import process_bronze_bulletins, process_bulletin_data
        from include.scripts.dimensao_currency import process_currency_type_data
        from include.scripts.processamento_gold import process_gold_data
        from include.scripts.processamento_moeda import process_silver_data
        from include.scripts.variacoes_cambio import joins_cambio

        # Apply the patches to override the database engine for the test modules
        schema = "test_currency_{}".format(uuid.uuid4().hex)
        admin = _database_engine()
        engine = _database_engine()

        # Create the test schema and set up the database connection
        try:
            with admin.begin() as connection:
                connection.execute(sa.schema.CreateSchema(schema))

            # Ensure the schema is used for all subsequent connections
            @sa.event.listens_for(engine, "connect")
            def set_schema(dbapi_connection, connection_record):
                previous = dbapi_connection.autocommit
                dbapi_connection.autocommit = True
                try:
                    with dbapi_connection.cursor() as cursor:
                        cursor.execute('SET search_path TO "{}"'.format(schema))
                finally:
                    dbapi_connection.autocommit = previous

            meta = sa.MetaData()

            # Define the metadata and tables for the test schema
            tables = {}
            for name in list(TABLES_BY_CURRENCY.values())[:2]:
                tables[name] = sa.Table(
                    name, meta,
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("cotacao_compra", sa.Numeric(10, 4), nullable=False),
                    sa.Column("cotacao_venda", sa.Numeric(10, 4), nullable=False),
                    sa.Column("datahoracotacao", sa.DateTime, nullable=False, unique=True),
                    sa.Column("tipoboletim", sa.String(50), nullable=False),
                )
            meta.create_all(engine)

            # Insert initial test data into the tables
            with engine.begin() as connection:
                for index, table in enumerate(tables.values()):
                    connection.execute(table.insert(), [
                        {"id": 1, "cotacao_compra": 5 + index, "cotacao_venda": 6 + index,
                         "datahoracotacao": pd.Timestamp("2022-01-03 12:00:00.123"),
                         "tipoboletim": "Abertura"},
                        {"id": 2, "cotacao_compra": 6 + index, "cotacao_venda": 7 + index,
                         "datahoracotacao": pd.Timestamp("2022-01-04"),
                         "tipoboletim": "Intermediário"},
                    ])

            modules = ("dimensao_bulletin", "dimensao_currency", "processamento_moeda", "processamento_gold")
            patches = [patch("include.scripts.{}._database_engine".format(module), return_value=engine)
                       for module in modules]

            # Apply the patches to override the database engine for the test modules
            for item in patches:
                item.start()
            try:
                for code in TABLES_BY_CURRENCY:
                    process_currency_type_data(code)
                for name in ("Abertura", "Fechamento"):
                    process_bulletin_data(name)
                process_bronze_bulletins()
                process_silver_data()
                process_gold_data()


                # Alter the gold_cambio table to add necessary columns for the test
                with engine.begin() as connection:
                    connection.execute(sa.text(
                        "ALTER TABLE gold_cambio "
                        "ADD COLUMN currency_code VARCHAR(10) NOT NULL DEFAULT 'USD', "
                        "ADD COLUMN currency_name VARCHAR(100) NOT NULL DEFAULT 'name', "
                        "ADD COLUMN bulletin_type VARCHAR(50) NOT NULL DEFAULT 'type'"
                    ))

                # Define the GBP table for the test schema
                gbp = sa.Table(
                    TABLES_BY_CURRENCY["GBP"], sa.MetaData(),
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("cotacao_compra", sa.Numeric(10, 4), nullable=False),
                    sa.Column("cotacao_venda", sa.Numeric(10, 4), nullable=False),
                    sa.Column("datahoracotacao", sa.DateTime, nullable=False, unique=True),
                    sa.Column("tipoboletim", sa.String(50), nullable=False),
                )

                gbp.create(engine)

                # Insert test data into the GBP table
                with engine.begin() as connection:
                    connection.execute(gbp.insert(), {
                        "id": 1, "cotacao_compra": 8, "cotacao_venda": 9,
                        "datahoracotacao": pd.Timestamp("2022-01-03 12:00:00.123"),
                        "tipoboletim": "Abertura",
                    })
                    connection.execute(tables["bronze_dol_cambio"].update().where(
                        tables["bronze_dol_cambio"].c.id == 2
                    ).values(cotacao_compra=7, tipoboletim="Fechamento"))


                # Process the silver and gold data after inserting the test data
                process_silver_data()
                process_gold_data()

                with patch("include.scripts.variacoes_cambio.engine", engine):
                    joins_cambio()
                with engine.connect() as connection:
                    rows = connection.execute(sa.text(
                        "SELECT c.currency_code, b.bulletin_type, g.cotacao_compra, "
                        "g.variacao_compra, g.hora_publicacao FROM gold_cambio g "
                        "JOIN currency_dimension c ON c.currency_code_id = g.currency_code_id "
                        "JOIN bulletin_dimension b ON b.bulletin_id = g.bulletin_id "
                        "ORDER BY c.currency_code, g.data_publicacao"
                    )).all()

                    # Retrieve the column names for the gold_cambio table
                    gold_columns = {column["name"] for column in
                                    sa.inspect(connection).get_columns("gold_cambio")}
                    # Count the number of rows in the silver_cambio and cambio_eur_usd tables
                    silver_count = connection.execute(sa.text("SELECT count(*) FROM silver_cambio")).scalar_one()

                    # Count the number of rows in the cambio_eur_usd table for comparison
                    comparison_count = connection.execute(sa.text("SELECT count(*) FROM cambio_eur_usd")).scalar_one()

                
                # Assert the expected counts and values for the test data
                self.assertEqual(silver_count, 5)
                self.assertEqual(len(rows), 5)
                self.assertEqual(comparison_count, 1)
                self.assertTrue({"currency_code", "currency_name", "bulletin_type"}.isdisjoint(gold_columns))
                self.assertEqual([(r[0], float(r[2]), float(r[3])) for r in rows],
                                 [("EUR", 6.0, 0.0), ("EUR", 7.0, 1.0),
                                  ("GBP", 8.0, 0.0),
                                  ("USD", 5.0, 0.0), ("USD", 7.0, 2.0)])
                self.assertEqual(rows[1][1], "INTERMEDIÁRIO")
                self.assertEqual(rows[4][1], "FECHAMENTO")
                self.assertEqual(rows[0][4].microsecond, 123000)

            finally:
                for item in reversed(patches):
                    item.stop()
        finally:
            engine.dispose()
            with admin.begin() as connection:
                connection.execute(sa.schema.DropSchema(schema, cascade=True, if_exists=True))
            admin.dispose()
