"""Local review over the shipped owner repositories. No pedagogical decisions."""
from argparse import Namespace
from pathlib import Path
import json
import os
import tempfile
import unittest

from tools.prepare_education_session import prepare

HOME = Path(__file__).resolve().parents[2]


class CoverageTests(unittest.TestCase):
    def setUp(self):
        def root(name, key):
            return Path(os.environ.get(key, HOME / name))
        self.args = Namespace(kontexte=root("Kontexte", "KONTEXTE_ROOT"),
                              kompose=root("Kompose", "KOMPOSE_ROOT"),
                              akor=root("Akor", "AKOR_ROOT"),
                              quebec=root("Ekole-Quebec", "EKOLE_QUEBEC_ROOT"),
                              coverage=True, course=None, mission=None)
        if not all(getattr(self.args, key).is_dir() for key in ("kontexte","kompose","akor","quebec")):
            self.skipTest("Dépôts voisins requis. Voir PREUVES_ET_PROGRESSION.md")

    def test_shipped_corpus_and_exclusive_step_counts(self):
        report = prepare(self.args)
        self.assertFalse(report["automatic_curriculum_approval"])
        self.assertEqual(report["totals"], dict(missions=17, steps=92, declared=37,
                         proposed_only=30, unlinked=25, missions_with_cards=7, steps_with_cards=63))
        for row in report["missions"]:
            if not row["cards"]["available"]:
                self.assertIn("Garanties structurées", row["cards"]["reason"])
            for step in row["steps"]:
                expected = "declared" if step["declared_ids"] else (
                    "proposed_only" if step["proposed_ids"] else "unlinked")
                self.assertEqual(step["state"], expected)
        self.assertNotIn("fragments", json.dumps(report))

    def test_single_draft_keeps_proposals_outside_plan(self):
        self.args.coverage = False
        self.args.mission = "randonnee-a-velo"
        draft = prepare(self.args)
        self.assertEqual(len(draft["review"]["curriculum_candidates"]), 5)
        self.assertTrue(all(s["curriculum_ids"] == [] for s in draft["plan"]["steps"]))

    def test_divergent_index_fails_before_review(self):
        original = self.args.quebec
        rel = Path("integrations/education-scenario-candidates.json")
        course = Path("catalogue/202_kristals.json")
        with tempfile.TemporaryDirectory() as directory:
            root = self.args.quebec = Path(directory)
            (root / rel).parent.mkdir()
            (root / course).parent.mkdir()
            (root / course).write_bytes((original / course).read_bytes())
            for case in ("missing", "duplicate", "stale", "approved", "repeat", "unknown"):
                with self.subTest(case=case), self.assertRaises(ValueError):
                    doc = json.loads((original / rel).read_bytes())
                    rows = doc["missions"]
                    row = next(r for r in rows if r.get("proposed_step_associations"))
                    links = row["proposed_step_associations"]
                    if case == "missing":
                        rows.pop()
                    elif case == "duplicate":
                        rows.append(row)
                    elif case == "stale":
                        row["source_version"] = "old"
                    elif case == "approved":
                        doc["automatic_curriculum_approval"] = True
                    elif case == "repeat":
                        links.append(links[0])
                    else:
                        links[0]["course_id"] = "inconnu"
                    (root / rel).write_text(json.dumps(doc), encoding="utf8")
                    prepare(self.args)
