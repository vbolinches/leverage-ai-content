"""python -m unittest discover -s tests  (from the repo root)

batch-2026-11-25.log: inmigraforma made 0 of 3 again, though research found
the Labor Department's PERM proposal and it passed both fact checks. The
writer lost it twice over:

1. "Envía tu opinión antes del 19 de enero" was flagged as past. A date with
   no year was read as this year, so 19 January meant January 2026. The
   comment period closes in January 2027. The fix removed the post's action.
2. The cover sub 'para el programa PERM' was a fragment in fix 4 and again,
   word for word, in fix 5, and the post was rejected on that one rule.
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

import generate_batch as gb  # noqa: E402

TODAY = date(2026, 11, 25)
FIRST = ("La Administración de Empleo y Entrenamiento presentó la regla "
         "propuesta para el programa PERM.")


class _Today(date):
    @classmethod
    def today(cls):
        return TODAY


def _post(sub, body="Envía tu opinión antes del 19 de enero."):
    return {"slides": [{"kind": "cover", "headline": "Regla PERM", "sub": sub},
                       {"kind": "explain", "headline": "Qué cambia", "body": body}],
            "caption": "c", "_sentences": [FIRST, "Otra frase."]}


class DateWithoutYearIsTheNextOne(unittest.TestCase):
    def test_january_written_in_november_is_next_year(self):
        self.assertEqual(gb._when(None, 1, 19, TODAY), date(2027, 1, 19))

    def test_last_week_stays_this_year(self):
        self.assertEqual(gb._when(None, 11, 18, TODAY), date(2026, 11, 18))
        self.assertEqual(gb._when(None, 9, 18, TODAY), date(2026, 9, 18))

    def test_a_given_year_is_kept(self):
        self.assertEqual(gb._when("2026", 1, 19, TODAY), date(2026, 1, 19))

    def test_reader_safety_keeps_the_perm_deadline(self):
        errs = gb._reader_safety(_post("x"), today=TODAY)
        self.assertFalse([e for e in errs if "19 de enero" in e], errs)

    def test_reader_safety_still_catches_a_closed_window(self):
        errs = gb._reader_safety(
            _post("x", "Acepta el formulario viejo antes del 18 de septiembre."),
            today=TODAY)
        self.assertTrue([e for e in errs if "18 de septiembre" in e], errs)

    def test_past_deadline_topic(self):
        with mock.patch.object(gb, "date", _Today):
            self.assertIsNone(gb._past_deadline(
                "Comment deadline: January 19 for the PERM proposal"))
            self.assertEqual(gb._past_deadline(
                "Registration deadline: September 9"), "2026-09-09")


class CoverSubIsSettled(unittest.TestCase):
    FRAGMENT = "para el programa PERM"

    def test_fragment_rule_fires(self):
        errs = gb._clarity_rules(_post(self.FRAGMENT))
        self.assertTrue([e for e in errs if "fragment" in e], errs)

    def test_candidates_are_complete_sentences_in_cap(self):
        post = _post(self.FRAGMENT)
        post["hook_candidates"] = [{"headline": "h", "sub": "PERM"},
                                   {"headline": "h", "sub": "Hay una regla "
                                    "propuesta para el programa PERM."}]
        cands = gb._settle_cover_sub(post)
        self.assertEqual(cands[0],
                         "Presentó la regla propuesta para el programa PERM.")
        self.assertIn("Hay una regla propuesta para el programa PERM.", cands)
        for c in cands:
            self.assertGreaterEqual(len(c.split()), 5)
            self.assertLessEqual(len(c), gb._LIM["sub"])

    def test_first_candidate_clears_the_rule(self):
        post = _post(self.FRAGMENT)
        post["slides"][0]["sub"] = gb._settle_cover_sub(post)[0]
        errs = gb._clarity_rules(post) + gb._off_script(post)
        self.assertFalse([e for e in errs if "slide 1" in e], errs)

    def test_whole_sentence_kept_when_it_fits(self):
        post = _post(self.FRAGMENT)
        post["_sentences"] = ["El Departamento de Trabajo propuso cambios a PERM."]
        self.assertEqual(gb._settle_cover_sub(post)[0], post["_sentences"][0])

    def test_a_good_sub_is_left_alone(self):
        self.assertEqual(gb._settle_cover_sub(_post("Hay una regla nueva para PERM.")), [])


class RepeatedProblemIsSpelledOut(unittest.TestCase):
    ERR = ("slide 1: the sub 'para el programa PERM' is a fragment - write one "
           "complete sentence")

    def test_nothing_on_first_sight(self):
        self.assertEqual(gb._repeat_note([], [FIRST]), "")

    def test_repeat_names_the_sentence_to_build_from(self):
        note = gb._repeat_note([self.ERR], [FIRST])
        self.assertIn("came back unchanged", note)
        self.assertIn("para el programa PERM", note)
        self.assertIn(FIRST, note)
        self.assertIn("five words", note)


if __name__ == "__main__":
    unittest.main()
