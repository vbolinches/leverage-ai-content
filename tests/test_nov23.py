"""python -m unittest discover -s tests  (from the repo root)

batch-2026-11-23.log: inmigraforma made 0 of 3 again. The newsroom had 7
items and all 7 were already posted, so research had nothing new to start
from and spent its rounds guessing: invented Federal Register and DHS
addresses (404), Visa Bulletin pages (403 from travel.state.gov), explainer
pages. The USCIS newsroom since early October is almost all prosecutions,
which newsroom_skip rightly drops.

The Federal Register source only asked USCIS, ICE and EOIR. The Labor
Department's PERM proposal, State's online passport pilot and DHS's CNMI
travel-authorization suspension never reached the newsroom. Those agencies
publish mostly noise (168 documents since Oct 9: safety zones, flood maps,
sanctions), so the new source carries a `keep` title filter like DHS's.
"""
import io
import json
import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ.setdefault("ACCOUNT", "inmigraforma")

import generate_batch as gb  # noqa: E402
import newsroom  # noqa: E402

# Real titles, Federal Register API, State + DOL ETA + DHS, 2026-10-09..11-23.
WANTED = [
    "Modernizing the Labor Market Test and Improving Protections for U.S. "
    "Workers in the PERM Immigrant Visa Program",
    "Pilot for Online Version of Application for a U.S. Passport (Form DS-11)",
    "Suspension of the Commonwealth of the Northern Mariana Islands (CNMI) "
    "Economic Vitality & Security Travel Authorization Program (EVS-TAP)",
    "Removal of Automatic Extensions for Certain Employment Authorization "
    "Documents",
    "Removing 30-Day Refugee Termination Notice",
    "Removing Deference to Prior USCIS Determinations of Eligibility",
    "Imposition and Collection of Civil Penalties for Certain "
    "Immigration-Related Violations",
]
NOISE = [
    "Safety Zone; Mississippi River, New Orleans, LA",
    "Final Flood Hazard Determinations",
    "Notice of Department of State Sanctions Actions",
    "Unemployment Insurance Program National Minimum Weekly Work Search "
    "Requirements",
    "Foreign Terrorist Organization Designation of Los Lorenzanas",
    "Notification of the Imposition of Conditions of Entry on Vessels "
    "Arriving from Somalia",
    "Advance Traveler Information for Rail",
    "Customs Broker Permit User Fee Payment for 2027",
    "Heightened Requirements for Foreign Importers of Record",
    "Pleasure Vessels of Malta Entitled To Cruising Licenses",
    "Implementation of HAVANA Act of 2021",
    "60-Day Notice of Proposed Information Collection: Two (2) Passport "
    "Services Information Collections",
]


def _api(titles):
    body = {"results": [{"title": t, "type": "Notice",
                         "publication_date": "2026-11-17",
                         "html_url": f"https://www.federalregister.gov/d/{i}",
                         "abstract": ""} for i, t in enumerate(titles)]}

    class R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    return R(json.dumps(body).encode())


def _acct():
    with open(os.path.join(ROOT, "accounts", "inmigraforma", "account.json"),
              encoding="utf-8") as f:
        return json.load(f)


def _new_source():
    for s in _acct()["newsroom"]:
        if (s["kind"] == "federal_register"
                and "employment-and-training-administration" in s["agencies"]):
            return s
    return None


class FederalRegisterKeep(unittest.TestCase):
    def test_keep_filters_titles(self):
        with mock.patch.object(newsroom.urllib.request, "urlopen",
                               return_value=_api(WANTED + NOISE)):
            rows = newsroom.federal_register(["state-department"],
                                             keep=r"passport|perm\b")
        got = [r["title"] for r in rows]
        self.assertEqual(len(got), 2, got)

    def test_no_keep_keeps_all_but_noise(self):
        with mock.patch.object(newsroom.urllib.request, "urlopen",
                               return_value=_api(WANTED)):
            rows = newsroom.federal_register(["state-department"])
        self.assertEqual(len(rows), len(WANTED))

    def test_items_passes_keep(self):
        acct = {"newsroom": [{"kind": "federal_register",
                              "agencies": ["state-department"],
                              "keep": "passport"}]}
        with mock.patch.object(newsroom, "federal_register",
                               return_value=[]) as fr:
            newsroom.items(acct)
        fr.assert_called_once_with(["state-department"], keep="passport")


class InmigraformaReadsMoreAgencies(unittest.TestCase):
    def test_new_source_listed(self):
        src = _new_source()
        self.assertIsNotNone(src)
        for a in ("employment-and-training-administration",
                  "state-department", "homeland-security-department"):
            self.assertIn(a, src["agencies"])
        self.assertTrue(src.get("keep"))

    def test_keep_takes_the_immigration_items(self):
        src = _new_source()
        with mock.patch.object(newsroom.urllib.request, "urlopen",
                               return_value=_api(WANTED + NOISE)):
            rows = newsroom.federal_register(src["agencies"], keep=src["keep"])
        got = {r["title"].split(": ", 1)[1] for r in rows}
        self.assertEqual(got, set(WANTED))

    def test_old_sources_unchanged(self):
        fr = [s for s in _acct()["newsroom"] if s["kind"] == "federal_register"]
        self.assertIn("u-s-citizenship-and-immigration-services",
                      fr[0]["agencies"])
        self.assertNotIn("keep", fr[0])


class FederalRegisterIndexIsAListing(unittest.TestCase):
    """batch-2026-11-24.log: the PERM brief cited the Labor Department's
    Federal Register index for the year, so 1 of its 3 facts was found."""
    def test_index_pages(self):
        for u in ("https://www.federalregister.gov/index/2026/"
                  "employment-and-training-administration",
                  "https://www.federalregister.gov/agencies/"
                  "employment-and-training-administration"):
            self.assertTrue(gb._listing(u), u)

    def test_document_page_is_not(self):
        self.assertFalse(gb._listing(
            "https://www.federalregister.gov/documents/2026/11/17/2026-23370/"
            "modernizing-the-labor-market-test"))


if __name__ == "__main__":
    unittest.main()
