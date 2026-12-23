#!/usr/bin/env python3
"""Compose teacher-only input via owner libraries. Never creates Orgo Work."""
from pathlib import Path
import argparse
import importlib.util
import json
import re
import sys


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _unique(rows, key):
    result = {}
    for row in rows:
        value = row.get(key)
        if not isinstance(value, str) or not value or value in result:
            raise ValueError(f"Identifiant absent ou dupliqué ({key}) : {value}")
        result[value] = row
    return result


def _candidate_index(path):
    if not path.is_file():
        return None
    index = load(path)
    if (index.get("format") != "ekole-qc.education-scenario-candidates/1"
            or index.get("automatic_curriculum_approval") is not False
            or not isinstance(index.get("missions"), list)):
        raise ValueError("Index de propositions non reconnu ou approbation automatique")
    return _unique(index["missions"], "mission_id")


def _draft(mission, roles, catalog, courses, index, course):
    from kompose.education_plan import compile_education_plan, propose_resource_candidates
    from akor.education_review import review_education_plan
    plan = compile_education_plan(mission, roles, catalog, target_course_id=course)
    report = review_education_plan(plan, courses.get(course))
    steps = _unique(plan["steps"], "id")
    declared = {cid for step in steps.values() for cid in step["curriculum_ids"]}
    if not declared <= courses.keys():
        raise ValueError(f"Cours hors catalogue dans {mission['id']} : {sorted(declared - courses.keys())}")
    candidates = []
    if index is not None:
        row = index.get(mission["id"])
        if (not row or row.get("source_version") != mission["version"]
                or row.get("status") != "teacher_review_required"
                or set(row.get("source_course_ids", [])) != declared):
            raise ValueError(f"Index absent ou divergent pour {mission['id']}")
        seen = set()
        for entry in row.get("proposed_step_associations", []):
            sid, cid = entry.get("step_id"), entry.get("course_id")
            if (sid not in steps or cid not in courses or (sid, cid) in seen
                    or entry.get("status") != "teacher_review_required"
                    or not isinstance(entry.get("reason"), str) or not entry["reason"].strip()):
                raise ValueError(f"Proposition incohérente pour {mission['id']} : {sid}, {cid}")
            seen.add((sid, cid))
            candidates.append({"step_id": sid, "course_id": cid, "titre": courses[cid]["titre"],
                               "reason": entry["reason"]})
    report["curriculum_candidates"] = candidates
    report["resource_candidates"] = propose_resource_candidates(
        plan, course_titles={cid: c["titre"] for cid, c in courses.items()})
    return {"format": "ekole.education-teacher-draft/1", "private_teacher_only": True,
            "plan": plan, "review": report}


def _coverage_row(mission, draft, project_cards):
    plan = draft["plan"]
    by_step = {}
    for candidate in draft["review"]["curriculum_candidates"]:
        by_step.setdefault(candidate["step_id"], []).append(candidate["course_id"])
    steps = []
    for step in plan["steps"]:
        declared = step["curriculum_ids"]
        proposed = by_step.get(step["id"], [])
        state = "declared" if declared else "proposed_only" if proposed else "unlinked"
        steps.append({"step_id": step["id"], "state": state, "declared_ids": declared,
                      "proposed_ids": proposed})
    try:
        cards = project_cards(mission)
    except ValueError as exc:
        projection = {"available": False, "reason": str(exc)}
    else:
        if ([c["task_ref"] for c in cards["cards"]] != [s["step_id"] for s in steps]
                or cards["mission_ref"] != plan["mission_id"]):
            raise ValueError("Projection de cartes divergente")
        projection = {"available": True, "count": len(cards["cards"])}
    return {"mission_id": plan["mission_id"], "source_version": plan["source_version"],
            "cards": projection, "steps": steps}


def prepare(args):
    for root in [args.kompose, args.akor]:
        sys.path.insert(0, str((root / "src").resolve()))
    data = args.kontexte / "data"
    roles = [load(f) for f in sorted((data / "roles").glob("*.json"))]
    catalog = load(data / "elastic-catalog.json")
    courses = _unique(load(args.quebec / "catalogue/202_kristals.json")["kristals"], "id")
    if args.course and args.course not in courses:
        raise ValueError("Cours inconnu dans le catalogue propriétaire")
    index = _candidate_index(args.quebec / "integrations/education-scenario-candidates.json")
    if args.coverage:
        if args.course is not None:
            raise ValueError("--course exige --mission")
        ids = sorted(f.stem for f in (data / "missions").glob("*.json"))
        if not ids or set(ids) != set(catalog["missions"]) or index is None or set(ids) != set(index):
            raise ValueError("Inventaires des missions, du catalogue et des propositions divergents")
        spec = importlib.util.spec_from_file_location(
            "ekole_owner_cards", args.kontexte / "src/kontexte/kidaxion_cards.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    else:
        ids = [args.mission]
    rows = []
    for mid in ids:
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,99}", mid):
            raise ValueError("Identifiant de mission invalide")
        mission = load(data / "missions" / (mid + ".json"))
        if mission["id"] != mid:
            raise ValueError(f"Identifiant divergent pour {mid}")
        draft = _draft(mission, roles, catalog, courses, index, args.course)
        if not args.coverage:
            return draft
        rows.append(_coverage_row(mission, draft, module.project_cards))
    steps = [s for r in rows for s in r["steps"]]
    totals = {key: sum(s["state"] == key for s in steps)
              for key in ("declared", "proposed_only", "unlinked")}
    totals.update(missions=len(rows), steps=len(steps),
                  missions_with_cards=sum(r["cards"]["available"] for r in rows),
                  steps_with_cards=sum(r["cards"].get("count", 0) for r in rows))
    return {"format": "ekole.teacher-coverage/1", "private_teacher_only": True,
            "automatic_curriculum_approval": False, "totals": totals, "missions": rows}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("kontexte", "kompose", "akor", "quebec"):
        p.add_argument("--" + name, type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mission")
    mode.add_argument("--coverage", action="store_true",
                      help="Inventaire privé de toutes les étapes et des cartes de revue")
    p.add_argument("--course")
    p.add_argument("--output", required=True, type=Path)
    args = p.parse_args(argv)
    try:
        result = prepare(args)
    except (ValueError, KeyError, OSError) as exc:
        p.error(str(exc))
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("Dossier de revue privé créé. Aucune séance admise.")


if __name__ == "__main__":
    main()
