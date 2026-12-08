import os
import unittest
import uuid
from unittest.mock import patch

import pandas as pd
import sqlalchemy as sa

from include.scripts.ingestao_moeda import _database_engine
from include.scripts.processamento_moeda import _calculate_variations, process_currency_data


class CurrencyProcessingTests(unittest.TestCase):
    def test_calculates_variations_without_changing_input(self):
        quotes = pd.DataFrame({
            "cotacao_compra": [5.0, 5.25, 5.0],
            "cotacao_venda": [5.1, 5.61, 5.1],
        })

        result = _calculate_variations(quotes)

        self.assertEqual(result["variacao_compra"].tolist(), [0.0, 0.25, -0.25])
        self.assertEqual(result["variacao_venda"].tolist(), [0.0, 0.51, -0.51])
        self.assertEqual(result["variacao_pct_compra"].tolist(), [0.0, 5.0, -4.76])
        self.assertEqual(result["variacao_pct_venda"].tolist(), [0.0, 10.0, -9.09])
        self.assertNotIn("variacao_compra", quotes)

    def test_rejects_unsupported_currency_before_connecting(self):
        with patch("include.scripts.processamento_moeda._database_engine") as engine:
            with self.assertRaises(ValueError):
                process_currency_data("JPY")
            engine.assert_not_called()

    def test_legacy_entry_points_delegate_to_shared_processing(self):
        from include.scripts.processamento_dol import process_dol_data
        from include.scripts.processamento_euro import process_euro_data

        for module, function, currency in (
            ("processamento_dol", process_dol_data, "USD"),
            ("processamento_euro", process_euro_data, "EUR"),
        ):
            with self.subTest(currency=currency), patch(
                "include.scripts.{}.process_currency_data".format(module)
            ) as process:
                function()
                process.assert_called_once_with(currency)

    def test_processes_each_currency_using_its_existing_tables(self):
        quotes = pd.DataFrame({
            "id": [1],
            "cotacao_compra": [5.0],
            "cotacao_venda": [5.1],
            "datahoracotacao": [pd.Timestamp("2022-01-03 12:00:00")],
            "tipoboletim": ["Fechamento"],
        })
        for currency, bronze, silver in (
            ("USD", "bronze_dol_cambio", "silver_dol_cambio"),
            ("EUR", "bronze_euro_cambio", "silver_euro_cambio"),
        ):
            with self.subTest(currency=currency), \
                    patch("include.scripts.processamento_moeda._database_engine") as make_engine, \
                    patch("include.scripts.processamento_moeda.pd.read_sql", return_value=quotes) as read_sql, \
                    patch("sqlalchemy.MetaData.create_all"):
                engine = make_engine.return_value
                connection = engine.begin.return_value.__enter__.return_value
                process_currency_data(currency)
                self.assertIn(bronze, str(read_sql.call_args.args[0]))
                self.assertEqual(connection.execute.call_count, 2)
                self.assertIn(silver, str(connection.execute.call_args.args[0]))
                engine.dispose.assert_called_once()


@unittest.skipUnless(os.getenv("RUN_POSTGRES_TESTS") == "1", "PostgreSQL integration disabled")
class PostgresProcessingTests(unittest.TestCase):
    def test_processing_is_repeatable_and_keeps_currencies_separate(self):
        schema = "test_currency_{}".format(uuid.uuid4().hex)
        admin_engine = _database_engine()
        engine = _database_engine()
        try:
            with admin_engine.begin() as connection:
                connection.execute(sa.schema.CreateSchema(schema))

            @sa.event.listens_for(engine, "connect")
            def set_schema(dbapi_connection, connection_record):
                previous_autocommit = dbapi_connection.autocommit
                dbapi_connection.autocommit = True
                try:
                    with dbapi_connection.cursor() as cursor:
                        cursor.execute('SET search_path TO "{}"'.format(schema))
                finally:
                    dbapi_connection.autocommit = previous_autocommit

            metadata = sa.MetaData()
            bronze_tables = {}
            for name in ("bronze_dol_cambio", "bronze_euro_cambio"):
                bronze_tables[name] = sa.Table(
                    name, metadata,
                    sa.Column("id", sa.Integer, primary_key=True),
                    sa.Column("cotacao_compra", sa.Numeric(10, 4), nullable=False),
                    sa.Column("cotacao_venda", sa.Numeric(10, 4), nullable=False),
                    sa.Column("datahoracotacao", sa.DateTime, nullable=False, unique=True),
                    sa.Column("tipoboletim", sa.String(50)),
                )
            metadata.create_all(engine)
            with engine.begin() as connection:
                for index, table in enumerate(bronze_tables.values()):
                    connection.execute(table.insert(), [
                        {"id": 1, "cotacao_compra": 5 + index, "cotacao_venda": 6 + index,
                         "datahoracotacao": pd.Timestamp("2022-01-03"), "tipoboletim": "Abertura"},
                        {"id": 2, "cotacao_compra": 6 + index, "cotacao_venda": 7 + index,
                         "datahoracotacao": pd.Timestamp("2022-01-04"), "tipoboletim": "Fechamento"},
                    ])

            with patch("include.scripts.processamento_moeda._database_engine", return_value=engine):
                process_currency_data("USD")
                process_currency_data("EUR")
                with engine.begin() as connection:
                    connection.execute(bronze_tables["bronze_dol_cambio"].update().where(
                        bronze_tables["bronze_dol_cambio"].c.id == 2
                    ).values(cotacao_compra=7))
                process_currency_data("USD")

            with engine.connect() as connection:
                dollar = connection.execute(sa.text(
                    "SELECT cotacao_compra, variacao_compra FROM silver_dol_cambio ORDER BY id"
                )).fetchall()
                euro = connection.execute(sa.text(
                    "SELECT cotacao_compra, variacao_compra FROM silver_euro_cambio ORDER BY id"
                )).fetchall()
            self.assertEqual([(float(row[0]), float(row[1])) for row in dollar], [(5.0, 0.0), (7.0, 2.0)])
            self.assertEqual([(float(row[0]), float(row[1])) for row in euro], [(6.0, 0.0), (7.0, 1.0)])
        finally:
            engine.dispose()
            with admin_engine.begin() as connection:
                connection.execute(sa.schema.DropSchema(schema, cascade=True, if_exists=True))
            admin_engine.dispose()


if __name__ == "__main__":
    unittest.main()