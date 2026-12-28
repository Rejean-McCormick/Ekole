#!/usr/bin/env python3
"""Passage local privé entre les propriétaires de Tandem; sans API d'écriture Orgo.

Le fichier Orgo demeure un export d'équipe. Ni sa forme ni sa présence ne
prouvent l'authentification de son émetteur. Le registre individuel reste
local et exige une nouvelle décision explicite de l'enseignant.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
from uuid import UUID

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
from tools import prepare_education_session as plan_owner
from tools import preparer_mission_collaborative as cards_owner
from tandem import portfolio_ledger as ledger

HANDOFF = "ekole.tandem-handoff/2"
REVIEW = "ekole.individual-attribution-review/1"
LIMIT = 400_000
REF = re.compile(r"[a-z][a-z0-9-]{0,99}\Z")
PSEUDO = re.compile(r"(?:eleve|prof)-[a-z0-9][a-z0-9-]{2,79}\Z")


def digest(payload):
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def read_bytes(path, limit=LIMIT):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Fichier local régulier requis")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Fichier hors limite")
    return data


def strict_json(raw):
    def unique(pairs):
        object_ = {}
        for key, value in pairs:
            if key in object_:
                raise ValueError("Clé JSON dupliquée")
            object_[key] = value
        return object_
    try:
        return json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Constante JSON interdite")))
    except RecursionError:
        raise ValueError("Document JSON trop imbriqué") from None


def read_json(path, limit=LIMIT):
    return strict_json(read_bytes(path, limit))


def json_bytes(payload):
    return (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write(path, payload):
    with Path(path).open("xb") as stream:
        stream.write(json_bytes(payload))


def private_path(path, roots):
    path = Path(path)
    if path.is_symlink():
        raise ValueError("Lien symbolique interdit pour la sortie")
    result = path.resolve()
    if any(result.is_relative_to(Path(root).resolve()) for root in roots if root is not None):
        raise ValueError("Sortie privée hors dépôt et hors serveur requise")
    return result


def new_dir(path, roots, build):
    out = private_path(path, roots)
    if out.exists():
        raise FileExistsError("Sortie déjà présente; utiliser un nouveau dossier")
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".ekole-tandem-", dir=out.parent))
    try:
        result = build(stage)
        # No replacing an existing output; an empty directory created by an
        # external writer is not an authorized replacement either.
        if out.exists():
            raise FileExistsError("Sortie concurrente déjà présente")
        stage.rename(out)
        return result
    finally:
        if stage.exists():
            shutil.rmtree(stage)


def prepare(*, kontexte, kompose, akor, quebec, mission, out,
            course=None, kamel=None, participants=None):
    roots = [CORE, kontexte, kompose, akor, quebec, kamel]
    args = SimpleNamespace(kontexte=Path(kontexte), kompose=Path(kompose),
                           akor=Path(akor), quebec=Path(quebec), mission=mission,
                           course=course, coverage=False)
    if not isinstance(mission, str) or not REF.fullmatch(mission):
        raise ValueError("Identifiant de mission invalide")
    mission_path = cards_owner._file_inside(Path(kontexte), Path(kontexte) / "data/missions" / (mission + ".json"))
    mission_raw = mission_path.read_bytes()
    draft = plan_owner.prepare(args)
    if mission_path.read_bytes() != mission_raw:
        raise ValueError("Source mission modifiée pendant la compilation")
    raw = json_bytes(draft)
    if len(raw) > 500_000:
        raise ValueError("Dossier trop volumineux pour l'import Orgo")
    # Ask the same owner gate as coverage; do not turn unexpected I/O failures
    # into a pedagogical block or downgrade a compiler failure to a warning.
    module = cards_owner._load_module("ekole_v2_cards", Path(kontexte) / "src/kontexte/kidaxion_cards.py")
    mission_doc = json.loads(mission_raw)
    projection = plan_owner._coverage_row(mission_doc, draft, module.project_cards)["cards"]

    def build(stage):
        with (stage / "teacher-draft.json").open("xb") as stream:
            stream.write(raw)
        if projection["available"]:
            result = cards_owner.prepare(kontexte=Path(kontexte), kompose=Path(kompose),
                mission_id=mission, out=stage / "cartes", kamel=Path(kamel) if kamel else None,
                participants=Path(participants) if participants else None)
            if result["mission_sha256"] != hashlib.sha256(mission_raw).hexdigest():
                raise ValueError("Source mission modifiée pendant la préparation")
            # Validate the committed owner snapshot, not its compatibility mirrors.
            cards_owner.read_current_bundle(stage / "cartes")
        elif participants:
            raise ValueError("Cartes non autorisées: ne pas introduire de liste de participants")
        metadata = {"format": HANDOFF, "private_teacher_only": True,
                    "mission_id": mission, "source_version": draft["plan"]["source_version"],
                    "course_id": draft["plan"]["course_id"], "draft": "teacher-draft.json",
                    "draft_sha256": hashlib.sha256(raw).hexdigest(),
                    "mission_sha256": hashlib.sha256(mission_raw).hexdigest(),
                    "cards": projection, "orgo_import_path": "/education-session",
                    "orgo_session_created": False, "runtime_admitted": False,
                    "automatic_grade": False}
        write(stage / "liaison.json", metadata)
        return metadata

    return new_dir(out, roots, build)


def handoff(path):
    path = Path(path)
    meta = read_json(path / "liaison.json")
    if (not isinstance(meta, dict) or meta.get("format") != HANDOFF or meta.get("private_teacher_only") is not True
            or meta.get("draft") != "teacher-draft.json"
            or meta.get("orgo_session_created") is not False
            or meta.get("runtime_admitted") is not False
            or meta.get("automatic_grade") is not False):
        raise ValueError("Liaison privée invalide")
    raw = read_bytes(path / "teacher-draft.json", 500_000)
    if hashlib.sha256(raw).hexdigest() != meta.get("draft_sha256"):
        raise ValueError("Brouillon différent du dossier d'origine")
    draft = strict_json(raw)
    if not isinstance(draft, dict):
        raise ValueError("Brouillon source invalide")
    plan = draft.get("plan", {})
    review = draft.get("review", {})
    if (not isinstance(plan, dict) or not isinstance(review, dict)
            or draft.get("format") != "ekole.education-teacher-draft/1"
            or draft.get("private_teacher_only") is not True
            or plan.get("format") != "koa.education-plan/1"
            or review.get("format") != "akor.education-review/1"
            or review.get("review_only") is not True
            or review.get("runtime_authority") is not False
            or any(meta.get(k) != plan.get(k) for k in ("mission_id", "source_version", "course_id"))):
        raise ValueError("Contrat de revue source divergent")
    return meta, draft


def _uuid(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("UUID Orgo canonique attendu")
    return value


def _index(draft):
    steps = plan_owner._unique(draft["plan"]["steps"], "id")
    choices = {key: set() for key in steps}
    for row in draft["review"]["curriculum_candidates"]:
        if row["step_id"] not in steps:
            raise ValueError("Proposition hors plan")
        choices[row["step_id"]].add(row["course_id"])
    return steps, choices


def evidence(*, handoff_dir, exports, inkuisite):
    """Validate every batch together, run the owner adapter on exact bytes,
    and check role/step/curriculum against the original teacher draft.
    """
    meta, draft = handoff(handoff_dir)
    steps, choices = _index(draft)
    sys.path.insert(0, str(Path(inkuisite).resolve()))
    from inkui.adapters.education_observations import read_observations
    # Explicit root, not a same-named module previously imported elsewhere.
    import inkui.adapters.education_observations as adapter
    if not Path(adapter.__file__).resolve().is_relative_to(Path(inkuisite).resolve()):
        raise ValueError("Adaptateur Inkuisite hors dépôt déclaré")
    if not 1 <= len(exports) <= 80:
        raise ValueError("Un à 80 fichiers export requis")
    parts = {}
    refs = None
    numbers = None
    seen = {}
    with tempfile.TemporaryDirectory(prefix=".ekole-evidence-", dir=private_path(Path(handoff_dir).parent, [CORE, inkuisite])) as tmp:
        for ordinal, path in enumerate(exports):
            raw = read_bytes(path)
            p = Path(tmp) / (str(ordinal) + ".json")
            p.write_bytes(raw)
            doc = strict_json(raw)
            imported = read_observations(p)
            keys = {"format", "session_id", "mission_id", "source_version", "course_id",
                    "revision", "automatic_grade", "items"}
            if not keys <= doc.keys() or not doc.keys() <= keys | {"batch"}:
                raise ValueError("Provenance Orgo complète requise")
            _uuid(doc["session_id"])
            revision = doc["revision"]
            if type(revision) is not int or not 0 <= revision <= 2**53 - 1:
                raise ValueError("Révision Orgo invalide")
            ref = {k: doc[k] for k in ("session_id", "mission_id", "source_version", "course_id", "revision")}
            if any(ref[k] != meta[k] for k in ("mission_id", "source_version", "course_id")):
                raise ValueError("Export hors mission/version/cours du brouillon")
            if refs is not None and ref != refs:
                raise ValueError("Séances ou révisions mélangées")
            refs = ref
            batch = doc.get("batch")
            count, total, number = (batch["count"], batch["total_items"], batch["number"]) if batch else (1, len(doc["items"]), 1)
            if (numbers is not None and numbers != (count, total)) or number in parts:
                raise ValueError("Lot dupliqué ou incohérent")
            numbers = count, total
            parts[number] = imported
            for item in doc["items"]:
                if set(item) != {"step_id", "role", "curriculum_ids", "observation", "review"}:
                    raise ValueError("Observation Orgo : champ inattendu")
                sid = item["step_id"]
                if sid in seen or sid not in steps or item["role"] != steps[sid]["role"]:
                    raise ValueError("Étape dupliquée ou rôle divergent")
                ids = item["curriculum_ids"]
                declared = set(steps[sid]["curriculum_ids"])
                if (len(set(ids)) != len(ids) or not declared <= set(ids)
                        or not set(ids) <= declared | choices[sid]):
                    raise ValueError("Références curriculaires divergentes du plan/propositions")
                if not isinstance(item["observation"], str) or len(item["observation"]) > 4000:
                    raise ValueError("Observation de rôle hors limite")
                seen[sid] = dict(item)
    if set(parts) != set(range(1, numbers[0] + 1)) or len(seen) != numbers[1]:
        raise ValueError("Export incomplet : tous les lots sont requis")
    # Sorting by step ID makes review identity independent of input order and
    # batch partitioning, while retaining individual adapter projections.
    snapshot = {**refs, "format": "orgo.education-reviewed-evidence/1",
                "automatic_grade": False, "items": [seen[sid] for sid in sorted(seen)]}
    return snapshot, [parts[n] for n in sorted(parts)]


def evidence_prepare(*, handoff_dir, exports, inkuisite, out):
    snap, parts = evidence(handoff_dir=handoff_dir, exports=exports, inkuisite=inkuisite)

    def build(stage):
        for number, result in enumerate(parts, 1):
            write(stage / f"inkuisite-{number:02d}.json", result)
        source_digest = digest(snap)
        review = {"format": REVIEW, "export_sha256_canonical": source_digest,
                  "session_id": snap["session_id"], "source_version": snap["source_version"],
                  "revision": snap["revision"], "mission_id": snap["mission_id"], "course_id": snap["course_id"],
                  "export_verified_by_teacher": False,
                  "individual_review_confirmed": False, "reviewer_ref": "",
                  "attributions": []}
        write(stage / "attributions-a-revoir.json", review)
        summary = {"format": "ekole.tandem-evidence-review/2", "private_teacher_only": True,
                   "source_digest": source_digest, "session_id": snap["session_id"],
                   "mission_id": snap["mission_id"], "source_version": snap["source_version"],
                   "revision": snap["revision"], "course_id": snap["course_id"],
                   "group_step_count": len(snap["items"]),
                   "group_steps": [{"step_id": r["step_id"], "role": r["role"],
                                    "curriculum_ids": r["curriculum_ids"]} for r in snap["items"]],
                   "inkuisite_parts": len(parts), "individual_records_created": 0,
                   "source_authentication_verified": False, "automatic_grade": False}
        write(stage / "revue-synthese.json", summary)
        return summary

    return new_dir(out, [CORE, inkuisite, handoff_dir], build)


def _pseudo(value, prefix):
    if not isinstance(value, str) or not PSEUDO.fullmatch(value) or not value.startswith(prefix + "-"):
        raise ValueError("Référence opaque pseudonyme attendue")
    # Caller must use an opaque random code, not a human name.
    return ledger._ref(value)


def reviewed_attributions(snapshot, review):
    keys = {"format", "export_sha256_canonical", "session_id", "source_version", "revision",
            "mission_id", "course_id", "export_verified_by_teacher",
            "individual_review_confirmed", "reviewer_ref", "attributions"}
    if (not isinstance(review, dict) or set(review) != keys or review["format"] != REVIEW
            or type(review["revision"]) is not int
            or review["export_verified_by_teacher"] is not True
            or review["individual_review_confirmed"] is not True
            or review["export_sha256_canonical"] != digest(snapshot)
            or any(review[k] != snapshot[k] for k in ("session_id", "source_version", "revision", "mission_id", "course_id"))):
        raise ValueError("Vérification enseignant explicite du bon export requise")
    reviewer = _pseudo(review["reviewer_ref"], "prof")
    rows = review["attributions"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 3200:
        raise ValueError("Attributions individuelles explicites requises")
    items = {item["step_id"]: item for item in snapshot["items"]}
    seen = set()
    validated = []
    students = set()
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {
                "step_id", "eleve_ref", "individual_confirmed", "assistance",
                "individual_observation", "decision", "objectif_ref", "review_note"}
                or row["individual_confirmed"] is not True):
            raise ValueError("Attribution individuelle non confirmée")
        step = row["step_id"]
        student = _pseudo(row["eleve_ref"], "eleve")
        if step not in items or (step, student) in seen:
            raise ValueError("Étape non revue ou attribution dupliquée")
        seen.add((step, student))
        students.add(student)
        if len(students) > 40:
            raise ValueError("Limite classe: 40 pseudonymes")
        if row["assistance"] not in ledger.ASSISTANCE or row["decision"] not in ledger.DECISIONS:
            raise ValueError("Assistance/décision explicite requise")
        for key in ("individual_observation", "review_note"):
            if not isinstance(row[key], str) or not row[key].strip() or len(row[key]) > 800:
                raise ValueError("Observation individuelle et note de revue nécessaires (sans donnée personnelle)")
        objective = row["objectif_ref"]
        if objective is not None:
            if objective not in items[step]["curriculum_ids"]:
                raise ValueError("Objectif hors références de l'étape revue")
            ledger._ref(objective)
        # Stable per accepted role evidence. The Orgo revision can rise with
        # unrelated activity; its evidence is never counted twice for a learner.
        item = items[step]
        source_ref = "orgo-" + digest({"session_id": snapshot["session_id"],
            "mission_id": snapshot["mission_id"], "source_version": snapshot["source_version"],
            "course_id": snapshot["course_id"], "item": item})
        event_ref = "ev-" + digest([snapshot["session_id"], step, student])
        review_ref = "rev-" + digest([event_ref, reviewer, row["decision"], objective, row["review_note"]])
        validated.append((row, item, source_ref, event_ref, review_ref))
    return reviewer, validated


class _WithinTransaction:
    """Owner ledger functions keep their ordinary API; their inner context
    managers cannot commit the caller's all-or-nothing import transaction."""
    def __init__(self, connection):
        self.connection = connection

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, *args):
        return self.connection.execute(*args)


def individual_import(*, handoff_dir, exports, inkuisite, review_path, db_path, confirm=False):
    if not confirm:
        raise ValueError("Confirmation locale de la revue individuelle requise")
    meta, _ = handoff(handoff_dir)
    snap, _ = evidence(handoff_dir=handoff_dir, exports=exports, inkuisite=inkuisite)
    review = read_json(review_path, 4_000_000)
    reviewer, rows = reviewed_attributions(snap, review)
    db_path = private_path(db_path, [CORE, inkuisite, handoff_dir])
    db = ledger.connect(db_path)
    new_records = new_reviews = 0
    sid = snap["session_id"]
    try:
        db.execute("BEGIN IMMEDIATE")
        tx = _WithinTransaction(db)
        previous = db.execute("SELECT mission_ref FROM sessions WHERE id=?", (sid,)).fetchone()
        if previous is None:
            ledger.session(tx, session_ref=sid, mission_ref=snap["mission_id"])
        elif previous["mission_ref"] != snap["mission_id"]:
            raise ValueError("Séance existante liée à une autre mission")
        # Tiny provenance extension to the owner ledger, not another database
        # or operational authority. Preserve the exact draft fingerprint and
        # the identity of every imported snapshot revision.
        db.execute("""CREATE TABLE IF NOT EXISTS tandem_handoff_sources (
            session_ref TEXT PRIMARY KEY REFERENCES sessions(id),
            source_version TEXT NOT NULL, course_id TEXT,
            draft_sha256 TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS tandem_handoff_snapshots (
            session_ref TEXT NOT NULL REFERENCES tandem_handoff_sources(session_ref),
            revision INTEGER NOT NULL, digest TEXT NOT NULL,
            PRIMARY KEY(session_ref,revision)
        )""")
        binding = (snap["source_version"], snap["course_id"], meta["draft_sha256"])
        source = db.execute("SELECT source_version,course_id,draft_sha256 FROM tandem_handoff_sources WHERE session_ref=?", (sid,)).fetchone()
        if source is None:
            if previous is not None:
                raise ValueError("Séance locale préexistante sans liaison V2; ne pas fusionner implicitement")
            db.execute("INSERT INTO tandem_handoff_sources VALUES (?,?,?,?)", (sid,*binding))
        elif tuple(source) != binding:
            raise ValueError("Séance déjà liée à un autre brouillon/version")
        canonical = digest(snap)
        receipt = db.execute("SELECT digest FROM tandem_handoff_snapshots WHERE session_ref=? AND revision=?", (sid,snap["revision"])).fetchone()
        if receipt is None:
            db.execute("INSERT INTO tandem_handoff_snapshots VALUES (?,?,?)", (sid,snap["revision"],canonical))
        elif receipt["digest"] != canonical:
            raise ValueError("Export divergent pour une révision déjà reçue")
        for row, item, source_ref, event_ref, review_ref in rows:
            attribution = db.execute("SELECT role_code FROM attributions WHERE session_ref=? AND eleve_ref=? AND task_ref=?",
                (sid, row["eleve_ref"], row["step_id"])).fetchone()
            if attribution is None:
                ledger.attribuer(tx, session_ref=sid, eleve_ref=row["eleve_ref"],
                                 task_ref=row["step_id"], role_code=item["role"])
            elif attribution["role_code"] != item["role"]:
                raise ValueError("Attribution de rôle conflictuelle")
            new_records += ledger.preuve(tx, event_ref=event_ref, session_ref=sid,
                eleve_ref=row["eleve_ref"], task_ref=row["step_id"], source="orgo",
                source_ref=source_ref, assistance=row["assistance"],
                observation=row["individual_observation"])
            values = (event_ref,row["decision"],row["objectif_ref"], reviewer,row["review_note"])
            old = db.execute("SELECT event_ref,decision,objectif_ref,reviewer_ref,note FROM revues WHERE review_ref=?",
                             (review_ref,)).fetchone()
            if old is None:
                ledger.revue(tx, review_ref=review_ref, event_ref=event_ref,
                    decision=row["decision"], reviewer_ref=reviewer,
                    objectif_ref=row["objectif_ref"], note=row["review_note"])
                new_reviews += 1
            elif tuple(old) != values:
                raise ValueError("Revue conflictuelle")
        db.commit()
        return {"format": "ekole.tandem-individual-import/2", "private_teacher_only": True,
                "session_id": sid, "source_revision": snap["revision"], "source_digest": digest(snap),
                "selected_individual_records": len(rows), "new_records": new_records,
                "new_reviews": new_reviews,
                "receipts": [{"step_id": r["step_id"], "event_ref": e,
                              "source_ref": s, "review_ref": rev}
                             for r, _item, s, e, rev in rows],
                "automatic_grade": False,
                "source_authentication_verified": False, "publication_authorized": False}
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("prepare")
    for name in ("kontexte", "kompose", "akor", "quebec", "out"):
        a.add_argument("--" + name, type=Path, required=True)
    a.add_argument("--mission", required=True)
    a.add_argument("--course")
    a.add_argument("--kamel", type=Path)
    a.add_argument("--participants", type=Path)
    for name in ("evidence", "individual-import"):
        b = sub.add_parser(name)
        b.add_argument("--handoff", dest="handoff_dir", type=Path, required=True)
        b.add_argument("--input", dest="exports", type=Path, action="append", required=True)
        b.add_argument("--inkuisite", type=Path, required=True)
        if name == "evidence":
            b.add_argument("--out", type=Path, required=True)
        else:
            b.add_argument("--review", dest="review_path", type=Path, required=True)
            b.add_argument("--db", dest="db_path", type=Path, required=True)
            b.add_argument("--confirm-individual-review", dest="confirm", action="store_true")
    args = vars(p.parse_args(argv))
    command = args.pop("command")
    try:
        result = {"prepare": prepare, "evidence": evidence_prepare, "individual-import": individual_import}[command](**args)
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error, ImportError, AttributeError) as exc:
        p.exit(2, "Refus Tandem : " + str(exc) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
