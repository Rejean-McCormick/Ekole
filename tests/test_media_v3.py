"""Régressions de recommandation privée, sans publication ni données d'élèves."""
from __future__ import annotations

import copy
import hashlib
import json
import struct
import sys
import tempfile
import unittest
import zlib
from collections import Counter
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
sys.path.insert(0, str(ENGINE / "tools"))
import media_v3 as m

try:
    import media_v2
except ImportError:
    media_v2 = None

CID = "qc-pri-ad-001"
PACK = "primaire-qc"


def candidate(key=(CID, "concept", "camping"), content=b"A", source="bank-1",
              path=None, validation="ABSENT", prompt="CONCORDE_PLAN",
              portal="NON_ETABLIE", decoded=True, origin=None):
    cid, slot, theme = key
    origin = origin or ("variante_portail" if source == "pack" else "collection")
    path = path or f"lots/{theme}/ad/{cid}/{slot}.png"
    data = {
        "source": source, "path": path, "origin": origin, "variant": "default",
        "course_id": cid, "slot": slot, "theme": theme, "discipline": "ad",
        "sha256": hashlib.sha256(content).hexdigest(), "size": 100, "format": "png",
        "mime": "image/png", "dimensions": [120, 120], "decoded": decoded,
        "owner_image_validation": validation, "prompt_version": prompt, "portal_review": portal,
        "eligible_private_staging": decoded and validation != "SHA256_DIVERGENT" and prompt != "DIVERGENTE",
    }
    data["candidate_id"] = m._candidate_id(PACK, key, data)
    return data


def scene(candidates=(), key=(CID, "concept", "camping"), plan_count=1, marker_count=0,
          state=None, pack=PACK, alt_review_required=False):
    candidates = list(candidates)
    n = len({c["sha256"] for c in candidates if c["eligible_private_staging"]})
    state = state or ("AMBIGU_SELECTION_EXPLICITE" if n > 1 else
                      "CANDIDAT_A_REVOIR" if n == 1 else "RASTER_NON_QUALIFIE" if candidates else
                      "PLAN_OU_TRACE_SANS_RASTER" if plan_count or marker_count else
                      "ABSENT_CHEMINS_INSPECTES")
    return {"course_id": key[0], "slot": key[1], "theme": key[2],
            "declaration": "manifest_pack" if pack == PACK else "plan_proprietaire_seulement",
            "placement": "decouvrir", "alt": "Aperçu privé", "alt_review_required": alt_review_required,
            "state": state, "plan_count": plan_count, "marker_count": marker_count,
            "distinct_staging_hashes": n, "candidates": candidates}


def report(*rows, invalid=(), pack=PACK, theme_filter=None):
    return {"format": m.REPORT_FORMAT, "policy": m.PRIVATE_POLICY, "pack_id": pack,
            "theme_filter": theme_filter, "publication_authorized": False,
            "physical_candidates": sum(len(r["candidates"]) for r in rows),
            "summary": dict(Counter(r["state"] for r in rows)), "invalid_candidates": list(invalid),
            "warnings": [], "rows": list(rows)}


class MediaRecommendationsTest(unittest.TestCase):
    def test_identical_bytes_dedup_without_selecting(self):
        a = candidate(content=b"same", validation="SHA256_CONCORDE")
        b = candidate(content=b"same", source="bank-2")
        p = m.plan(report(scene([a, b])))
        row = p["rows"][0]
        self.assertEqual(row["state"], "UNIQUE_A_REVOIR")
        self.assertEqual(p["metrics"]["eligible_duplicates_within_scene"], 1)
        self.assertEqual(row["groups"][0]["copy_count"], 2)
        self.assertEqual(row["recommendation"], a["candidate_id"])
        self.assertFalse(p["publication_authorized"])
        self.assertFalse(p["automatic_selection"])
        self.assertEqual(m.empty_selection(PACK, None)["choices"], [])

    def test_strong_only_with_same_byte_portal_corroboration(self):
        a = candidate(content=b"same", validation="SHA256_CONCORDE")
        portal = candidate(content=b"same", source="pack", portal="PLACEMENT_PORTAIL_SEULEMENT",
                           prompt="NON_ETABLIE")
        rival = candidate(content=b"other", source="bank-2")
        p = m.plan(report(scene([a, portal, rival])))
        row = p["rows"][0]
        self.assertEqual(row["state"], "PRESELECTION_ETAYEE_A_REVOIR")
        self.assertEqual(row["recommendation"], a["candidate_id"])
        self.assertEqual(len(row["groups"]), 2)
        self.assertFalse(row["groups"][0]["evidence"]["rights_approved"])
        sel = m.make_selection(p, [rival["candidate_id"]])
        self.assertEqual(sel["choices"][0]["sha256"], rival["sha256"])  # choix alternatif permis

    def test_conflicting_portal_or_marker_not_resolved(self):
        a = candidate(content=b"same", validation="SHA256_CONCORDE")
        portal = candidate(content=b"same", source="pack", portal="PLACEMENT_PORTAIL_SEULEMENT",
                           prompt="NON_ETABLIE")
        rival = candidate(content=b"other", source="bank-2", validation="SHA256_CONCORDE")
        row = m.plan(report(scene([a, portal, rival])))["rows"][0]
        self.assertEqual(row["state"], "ARBITRAGE_HUMAIN")
        self.assertIsNone(row["recommendation"])
        # Une validation et un prompt concordant depuis deux chemins
        # différents ne permettent pas d'assembler une fausse provenance.
        a["prompt_version"] = "NON_ETABLIE"
        b = candidate(content=b"same", source="bank-3")
        rival["owner_image_validation"] = "ABSENT"
        row = m.plan(report(scene([a, b, portal, rival])))["rows"][0]
        self.assertIsNone(row["recommendation"])

    def test_grades_do_not_assert_artistic_quality(self):
        a = candidate(content=b"low", origin="qualite_versionnee", path="qualites/g1/image.png")
        b = candidate(content=b"high", origin="qualite_versionnee", path="qualites/g5/image.png")
        a["variant"] = "g1/versions/0123456789abcdef"
        b["variant"] = "g5/versions/0123456789abcdef"
        row = m.plan(report(scene([a, b])))["rows"][0]
        self.assertEqual(row["state"], "ARBITRAGE_HUMAIN")
        self.assertIsNone(row["recommendation"])

    def test_missing_canonical_identical_course_slot_alternatives_only(self):
        canonical = scene([], (CID, "concept", "canonique"), plan_count=0)
        themed = scene([candidate()])
        other = (CID, "situation", "jazz")
        other_course = ("qc-pri-ad-002", "concept", "jazz")
        p = m.plan(report(canonical, themed, scene([candidate(other)], other),
                          scene([candidate(other_course)], other_course)))
        row = next(r for r in p["rows"] if r["theme"] == "canonique")
        self.assertEqual(row["state"], "CANONIQUE_ABSENTE_AVEC_VARIANTES")
        self.assertEqual([a["theme"] for a in row["alternatives"]], ["camping"])
        self.assertIsNone(row["recommendation"])
        sel = m.make_selection(p, row["alternatives"][0]["candidate_ids"])
        self.assertEqual(sel["choices"][0]["theme"], "camping")
        self.assertEqual(sel["choices"][0]["slot"], "concept")

    def test_blocked_raster_keeps_exclusions_and_other_themes(self):
        blocked = candidate(prompt="DIVERGENTE")
        other = (CID, "concept", "jazz")
        good = candidate(other)
        p = m.plan(report(scene([blocked]), scene([good], other)))
        row = next(r for r in p["rows"] if r["theme"] == "camping")
        self.assertEqual(row["state"], "RASTER_NON_QUALIFIE")
        self.assertEqual(row["rejected"][0]["reasons"], ["VERSION_PROMPT_DIVERGENTE"])
        self.assertEqual(row["alternatives"][0]["theme"], "jazz")
        with self.assertRaisesRegex(ValueError, "absent ou non qualifié"):
            m.make_selection(p, [blocked["candidate_id"]])

    def test_invalid_and_filtered_report(self):
        k = (CID, "concept", "camping")
        invalid = {"course_id": k[0], "slot": k[1], "theme": k[2], "source": "bank-1",
                   "path": "lots/camping/bad.png", "state": "RASTER_INVALIDE"}
        p = m.plan(report(scene([], k, state="RASTER_INVALIDE"), invalid=[invalid], theme_filter="camping"))
        row = p["rows"][0]
        self.assertEqual(row["state"], "RASTER_NON_QUALIFIE")
        self.assertEqual(len(row["invalid_rasters"]), 1)

    def test_no_choices_or_duplicate_scene_not_allowed(self):
        a = candidate(content=b"A")
        b = candidate(content=b"B", source="bank-2")
        p = m.plan(report(scene([a, b])))
        for ids in ([], [a["candidate_id"], a["candidate_id"]],
                    [a["candidate_id"], b["candidate_id"]], ["e" * 64]):
            with self.assertRaises(ValueError):
                m.make_selection(p, ids)
        self.assertEqual(m.make_selection(p, [a["candidate_id"]])["choices"][0]["candidate_id"], a["candidate_id"])

    def test_reject_corrupted_inputs(self):
        a = candidate()
        base = report(scene([a]))
        for kind in ("id", "sha", "state", "duplicate", "eligibility", "path", "public"):
            r = copy.deepcopy(base)
            c = r["rows"][0]["candidates"][0]
            if kind == "id":
                c["candidate_id"] = "0" * 64
            elif kind == "sha":
                c["sha256"] = "0" * 64
            elif kind == "state":
                r["rows"][0]["state"] = "ABSENT_CHEMINS_INSPECTES"
            elif kind == "duplicate":
                r["rows"].append(copy.deepcopy(r["rows"][0]))
            elif kind == "eligibility":
                c["eligible_private_staging"] = False
            elif kind == "path":
                c["path"] = "../outside.png"
                c["candidate_id"] = m._candidate_id(PACK, (CID, "concept", "camping"), c)
            elif kind == "public":
                r["publication_authorized"] = True
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                m.plan(r)

    def test_output_transaction_safe_and_private(self):
        tmp = Path(tempfile.gettempdir()).resolve()
        with tempfile.TemporaryDirectory(dir=ENGINE.parent if tmp.is_relative_to(ENGINE) else tmp) as name:
            root = Path(name)
            out = root / "review"
            r = report(scene([candidate()]))
            p = m.write_plan(r, out)
            self.assertEqual(p, json.loads((out / "plan.json").read_text("utf-8")))
            self.assertEqual([], json.loads((out / "selection-v2-vide.json").read_text("utf-8"))["choices"])
            self.assertEqual(p, m.plan(r))
            with self.assertRaises(ValueError):
                m.write_plan(r, out)
            with self.assertRaises(ValueError):
                m.write_plan(r, root / "publications" / "review")
            with self.assertRaises(ValueError):
                m.write_plan(r, root / "protected" / "review", protected_roots=[root/"protected"])

    @unittest.skipIf(media_v2 is None or media_v2.Image is None, "Contrat V2 et Pillow requis")
    def test_explicit_selection_round_trip_existing_v2_stage(self):
        tmp = Path(tempfile.gettempdir()).resolve()
        with tempfile.TemporaryDirectory(dir=ENGINE.parent if tmp.is_relative_to(ENGINE) else tmp) as name:
            root = Path(name)
            pack = root / "qc"
            bank = root / "bank"
            pack.mkdir()
            (pack / "pack.json").write_text(json.dumps({"format":"ekole.content-pack/0.1",
                "id": PACK, "cours":[{"id": CID}]}))
            mf = pack / "kristals" / CID / "experience" / "RESSOURCES_VISUELLES.json"
            mf.parent.mkdir(parents=True)
            mf.write_text(json.dumps({"visuels":[{"slot":"concept", "placement":"decouvrir",
                                                  "texte_alternatif":"Image synthétique"}]}))
            image = bank / "donnees" / "ecole-quebec" / "-lots" / "camping" / "ad" / CID / "concept.png"
            image.parent.mkdir(parents=True)
            def chunk(kind, data):
                return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
            raw = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 120, 120, 8, 2, 0, 0, 0))
                   + chunk(b"IDAT", zlib.compress((b"\0" + bytes([12, 40, 60])*120)*120)) + chunk(b"IEND", b""))
            image.write_bytes(raw)
            inv = media_v2.inventory(pack, [bank], "camping")
            p = m.plan(inv)
            selection = m.make_selection(p, [p["rows"][0]["recommendation"]])
            stage = root / "private"
            manifest = media_v2.stage(pack, [bank], selection, stage)
            self.assertEqual((stage / manifest["items"][0]["staged_file"]).read_bytes(), raw)
            self.assertEqual(image.read_bytes(), raw)
            self.assertFalse(manifest["publication_authorized"])
            self.assertFalse((pack / "publications").exists())
            image.write_bytes(raw + b"modified")
            with self.assertRaises(ValueError):
                media_v2.stage(pack, [bank], selection, root / "stale")


if __name__ == "__main__":
    unittest.main()
