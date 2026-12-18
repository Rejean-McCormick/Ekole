#!/usr/bin/env python3
"""Compose teacher-only input via owner libraries; never creates Orgo Work."""
from pathlib import Path
import argparse, json, sys

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("kontexte","kompose","akor","quebec"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--mission",required=True)
    p.add_argument("--course")
    p.add_argument("--output",required=True,type=Path)
    args=p.parse_args()
    import re
    if not re.fullmatch(r"[a-z][a-z0-9-]{0,99}",args.mission):
        p.error("Identifiant de mission invalide")
    for root in [args.kompose,args.akor]:
        sys.path.insert(0,str((root/"src").resolve()))
    from kompose.education_plan import compile_education_plan, propose_resource_candidates
    from akor.education_review import review_education_plan
    load=lambda f:json.loads(f.read_text(encoding="utf-8-sig"))
    mission=load(args.kontexte/"data/missions"/(args.mission+".json"))
    roles=[load(f) for f in sorted((args.kontexte/"data/roles").glob("*.json"))]
    catalog=load(args.kontexte/"data/elastic-catalog.json")
    courses=load(args.quebec/"catalogue/202_kristals.json")["kristals"]
    course=next((c for c in courses if c["id"]==args.course),None)
    if args.course and course is None:p.error("Cours inconnu dans le catalogue propriétaire")
    plan=compile_education_plan(mission,roles,catalog,target_course_id=args.course)
    report=review_education_plan(plan,course)
    # Candidate associations remain outside the executable plan until teacher accepts
    # individual suggestions in the review UI. Never patch the source curriculum.
    candidate_path=args.quebec/"integrations/education-scenario-candidates.json"
    candidates=[]
    if candidate_path.is_file():
        index=load(candidate_path)
        entries=[m for m in index.get("missions",[]) if m.get("mission_id")==mission["id"] and m.get("source_version")==mission["version"]]
        valid_steps={s["id"] for s in plan["steps"]}
        by_course={c["id"]:c for c in courses}
        for entry in (entries[0].get("proposed_step_associations",[]) if len(entries)==1 else []):
            if entry.get("step_id") not in valid_steps or entry.get("course_id") not in by_course or entry.get("status")!="teacher_review_required":
                p.error("Proposition de rattachement incohérente; revoir le catalogue")
            c=by_course[entry["course_id"]]
            candidates.append({"step_id":entry["step_id"],"course_id":c["id"],"titre":c["titre"],"reason":entry["reason"]})
    report["curriculum_candidates"]=candidates
    # All suggestions are teacher-only. Orgo's reviewed plan is unchanged until
    # the teacher explicitly accepts individual resource candidates.
    report["resource_candidates"]=propose_resource_candidates(plan,course_titles={c["id"]:c["titre"] for c in courses})
    # exclusive creation: private data must not overwrite arbitrary existing files.
    with args.output.open("x",encoding="utf-8") as f:
        json.dump({"format":"ekole.education-teacher-draft/1","private_teacher_only":True,"plan":plan,"review":report},f,ensure_ascii=False,indent=2)
    print("Dossier de revue privé créé. Aucune séance admise.")
if __name__=="__main__":main()
