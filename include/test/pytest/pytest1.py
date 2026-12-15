from datetime import datetime
import unittest
from include.scripts.ingestao_moeda import _parse_quote_timestamp

# Unit tests for parsing PTAX timestamps
class PtaxTimestampTests(unittest.TestCase):
    def test_parse_ptax_timestamp(self):
        cases = [
            ("2022-01-03 12:09:19", 0),
            ("2022-01-03 12:09:19.7", 700000),
            ("2022-01-03 12:09:19.76", 760000),
            ("2022-01-03 12:09:19.760", 760000),
            ("2022-01-03 12:09:19.760123", 760123),
        ]
        for timestamp, microseconds in cases:
            with self.subTest(timestamp=timestamp):
                self.assertEqual(
                    _parse_quote_timestamp(timestamp),
                    datetime(2022, 1, 3, 12, 9, 19, microseconds),
                )

    # Additional tests for edge cases can be added here
    def test_reject_invalid_ptax_timestamp(self):
        for timestamp in [
            "invalid",
            "2022-02-30 12:09:19.76",
            "2022-01-03 12:09:19.7601234",
        ]:
            with self.subTest(timestamp=timestamp), self.assertRaises(ValueError):
                _parse_quote_timestamp(timestamp)