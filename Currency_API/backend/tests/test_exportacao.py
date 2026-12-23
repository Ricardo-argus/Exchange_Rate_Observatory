import unittest
from unittest.mock import patch
import pandas as pd
from backend.routes.exportacao import exportar_gold

# Tests for the exportacao route, specifically the exportar_gold function
class ExportacaoTests(unittest.TestCase):
    def test_exports_selected_currency_from_consolidated_gold(self):
        for currency in ("USD", "EUR", "GBP", "JPY", "AUD", "CAD", "CHF", "DKK", "NOK", "SEK"):
            with self.subTest(currency=currency), \
                    patch("backend.routes.exportacao.get_engine"), \
                    patch("backend.routes.exportacao.pd.read_sql_query",
                          return_value=pd.DataFrame({"currency_code": [currency]})) as read:
                response = exportar_gold(moeda=currency, formato="csv")
                query = str(read.call_args.args[0])
                self.assertIn("gold_cambio", query)
                self.assertIn("JOIN public.currency_dimension", query)
                self.assertIn("JOIN public.bulletin_dimension", query)
                self.assertEqual(read.call_args.kwargs["params"], {"moeda": currency})
                self.assertIn("gold_{}.csv".format(currency.lower()),
                              response.headers["content-disposition"])
