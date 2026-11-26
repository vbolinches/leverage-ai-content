"""python -m unittest discover -s tests  (from the repo root)

batch-2026-11-26.log: inmigraforma made 0 of 3. Among the dropped briefs,
'TPS for Lebanon Terminates November 27, 2026' carried the date its search
result printed, "5 days ago", and _not_news() refused it as unreadable.
"""
import os
import sys
import unittest
from datetime import date
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ.setdefault("ACCOUNT", "inmigraforma")

import dates  # noqa: E402
import generate_batch as gb  # noqa: E402

TODAY = date(2026, 11, 26)


class _Today(date):
    @classmethod
    def today(cls):
        return TODAY


class RelativeDates(unittest.TestCase):
    def test_search_result_ages(self):
        cases = {"5 days ago": date(2026, 11, 21), "a day ago": date(2026, 11, 25),
                 "2 weeks ago": date(2026, 11, 12), "3 hours ago": TODAY,
                 "yesterday": date(2026, 11, 25), "Today": TODAY,
                 "hace 3 días": date(2026, 11, 23), "hace 2 semanas": date(2026, 11, 12),
                 "hace 5 horas": TODAY, "ayer": date(2026, 11, 25)}
        for raw, want in cases.items():
            self.assertEqual(dates.parse_published(raw, today=TODAY), want, raw)

    def test_too_coarse_or_odd_stays_unreadable(self):
        for raw in ("1 month ago", "2 years ago", "5 days", "some days ago"):
            self.assertIsNone(dates.parse_published(raw, today=TODAY), raw)

    def test_absolute_forms_unchanged(self):
        self.assertEqual(dates.parse_published("Oct 20, 2026"), date(2026, 10, 20))
        self.assertEqual(dates.parse_published("2026-11-21"), date(2026, 11, 21))

    def test_lebanon_brief_is_news(self):
        with mock.patch.object(dates, "date", _Today), \
                mock.patch.object(gb, "date", _Today):
            self.assertIsNone(gb._not_news("5 days ago"))


if __name__ == "__main__":
    unittest.main()
