"""The person's erasure summary must not list kept records under "What we deleted"."""
import unittest

import _helpers  # noqa: F401  (puts governance/ on the import path)
from gov import notices

CERT = {"locations": [
    {"location": "shop.db:users", "found": 1, "action": "anonymise"},
    {"location": "shop.db:orders", "found": 5, "action": "null_fields"},
    {"location": "shop.db:tickets", "found": 2, "action": "redact_text"},
    {"location": "logs/access.log", "found": 1, "action": "retain"},
]}


class ErasureSummaryTests(unittest.TestCase):
    def test_orders_are_not_listed_as_deleted_in_any_language(self):
        for lang in notices.LANGS:
            text = notices.render_erasure_summary(CERT, lang, "none", 8, "c")
            deleted_part = text.split("\n\n")[1]          # the "What we deleted" block
            self.assertNotIn(notices.PLACE_NAMES["shop.db:orders"][lang], deleted_part, lang)
            self.assertIn(notices.PLACE_NAMES["shop.db:users"][lang], deleted_part, lang)

    def test_counts_cover_only_what_was_deleted(self):
        text = notices.render_erasure_summary(CERT, "en", "none", 8, "c")
        self.assertIn("What we deleted (3 records from 2 places)", text)
        self.assertIn("Your order records", text)          # still explained as kept


if __name__ == "__main__":
    unittest.main()
