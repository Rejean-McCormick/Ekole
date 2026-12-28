"""Real owner compilers/adapters, synthetic Orgo teacher observations only."""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tandem import portfolio_ledger as ledger
from tools import tandem_handoff_v2 as v2

HOME = Path(__file__).resolve().parents[2]


def repo(name, env):
    return Path(os.environ.get(env, HOME / name)).resolve()


class TandemHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = {k: repo(n, env) for k,n,env in (
            ("kontexte","Kontexte","KONTEXTE_ROOT"), ("kompose","Kompose","KOMPOSE_ROOT"),
            ("akor","Akor","AKOR_ROOT"), ("quebec","Ekole-Quebec","EKOLE_QUEBEC_ROOT"),
            ("kamel","Kamel","KAMEL_ROOT"), ("inkuisite","Inkuisite","INKUISITE_ROOT"),
            ("orgo","Orgo","ORGO_ROOT"))}
        for key in ("kontexte","kompose","akor","quebec","inkuisite"):
            if not cls.paths[key].is_dir():
                raise unittest.SkipTest("Dépôts propriétaires voisins requis : " + key)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=HOME if Path(tempfile.gettempdir()).resolve().is_relative_to(v2.CORE) else None)
        self.root = Path(self.temp.name)
        self.handoff = self.root / "handoff"
        self.prepare("fete-sorciere", self.handoff)
        self.draft = v2.read_json(self.handoff / "teacher-draft.json", 500_000)
        self.snap = self.snapshot(self.draft)
        self.export = self.root / "evidence.json"
        v2.write(self.export, self.snap)
        self.info = {"handoff_dir": self.handoff, "exports":[self.export],
                     "inkuisite":self.paths["inkuisite"]}

    def tearDown(self):
        self.temp.cleanup()

    def prepare(self, mission, out):
        args = {k:self.paths[k] for k in ("kontexte","kompose","akor","quebec")}
        if self.paths["kamel"].is_dir():
            args["kamel"] = self.paths["kamel"]
        return v2.prepare(**args, mission=mission, out=out)

    def snapshot(self, draft):
        plan = draft["plan"]
        return {"format":"orgo.education-reviewed-evidence/1",
            "session_id":"00000000-0000-4000-8000-000000000001",
            "revision":5, "mission_id":plan["mission_id"], "source_version":plan["source_version"],
            "course_id":plan["course_id"], "automatic_grade":False,
            "items":[{k:step[k] for k in ("role","curriculum_ids")} |
                     {"step_id":step["id"],"review":"teacher_accepted","observation":"Rétroaction d'équipe"}
                     for step in plan["steps"][:3]]}

    def attribution(self, item, pupil="eleve-a001"):
        return {"step_id":item["step_id"],"eleve_ref":pupil,"individual_confirmed":True,
            "assistance":"avec_aide","individual_observation":"Contribution individuelle constatée",
            "decision":"validee","objectif_ref":item["curriculum_ids"][0] if item["curriculum_ids"] else None,
            "review_note":"Revue individuelle explicite"}

    def review(self, rows):
        out = self.root / "review-draft"
        v2.evidence_prepare(**self.info, out=out)
        data = v2.read_json(out/"attributions-a-revoir.json")
        data.update(export_verified_by_teacher=True, individual_review_confirmed=True,
            reviewer_ref="prof-r001", attributions=rows)
        path = self.root/"review.json"
        v2.write(path,data)
        return path, data

    def test_owner_preparation_and_card_gate(self):
        meta, _ = v2.handoff(self.handoff)
        self.assertEqual(meta["cards"], {"available":True,"count":11})
        cards = v2.cards_owner.read_current_bundle(self.handoff/"cartes")
        self.assertIn("cartes.json",cards)
        self.assertFalse(meta["runtime_admitted"])
        blocked = self.root/"blocked"
        meta = self.prepare("boulangerie",blocked)
        self.assertFalse(meta["cards"]["available"])
        self.assertFalse((blocked/"cartes").exists())
        self.assertTrue((blocked/"teacher-draft.json").is_file())
        with self.assertRaises(FileExistsError):
            self.prepare("fete-sorciere",self.handoff)
        with (self.handoff/"teacher-draft.json").open("ab") as f: f.write(b" ")
        with self.assertRaises(ValueError): v2.handoff(self.handoff)

    def test_evidence_actual_adapter_no_individual_or_grade(self):
        result = v2.evidence_prepare(**self.info,out=self.root/"review")
        self.assertEqual(result["group_step_count"],3)
        self.assertFalse(result["source_authentication_verified"])
        self.assertFalse(result["automatic_grade"])
        adapted = v2.read_json(self.root/"review/inkuisite-01.json")
        self.assertIsNone(adapted["grade"])
        self.assertEqual(adapted["session_id"],self.snap["session_id"])
        self.assertEqual(adapted["items"][0]["status"],"rubric_review_required")
        template = v2.read_json(self.root/"review/attributions-a-revoir.json")
        self.assertFalse(template["individual_review_confirmed"])
        self.assertFalse(template["export_verified_by_teacher"])
        self.assertEqual(template["attributions"],[])

    def test_real_orgo_browser_exporter(self):
        helper = self.paths["orgo"]/"apps/web/src/orgo/education-evidence.ts"
        if not helper.is_file() or not shutil.which("node"):
            self.skipTest("Exporteur navigateur Orgo / Node absent")
        command = """import fs from 'node:fs'; import {pathToFileURL} from 'node:url';
const [helper,source,out] = process.argv.slice(1);
const {evidenceFiles}=await import(pathToFileURL(helper).href);
const d=JSON.parse(fs.readFileSync(source,'utf8'));
for (const [i,file] of evidenceFiles(d,d.session_id,d.revision).entries())
  fs.writeFileSync(out+'-'+i+'.json',Buffer.from(await file.arrayBuffer()));"""
        result = subprocess.run(["node","--input-type=module","-e",command,str(helper),str(self.export),str(self.root/"browser")],capture_output=True,text=True)
        if result.returncode and "ERR_UNKNOWN_FILE_EXTENSION" in result.stderr:
            self.skipTest("Node sans import TS; exécuter avec Node 22.18+")
        self.assertEqual(result.returncode,0,result.stderr)
        snap, parts = v2.evidence(handoff_dir=self.handoff, exports=sorted(self.root.glob("browser-*.json")),inkuisite=self.paths["inkuisite"])
        self.assertEqual(len(snap["items"]),3)
        self.assertEqual(len(parts),1)
        self.assertFalse(parts[0]["automatic_grade"])

    def test_complete_batch_and_conflicts(self):
        parts=[]
        for i,items in enumerate((self.snap["items"][:1],self.snap["items"][1:]),1):
            path=self.root/f"part-{i}.json";parts.append(path)
            v2.write(path,{**self.snap,"items":items,"batch":{"number":i,"count":2,"total_items":3}})
        both={**self.info,"exports":parts[::-1]}
        joined,_=v2.evidence(**both)
        single,_=v2.evidence(**self.info)
        self.assertEqual(v2.digest(joined),v2.digest(single))
        for paths in (parts[:1],[parts[0],parts[0]],[parts[0],self.export]):
            with self.subTest(paths=paths), self.assertRaises(ValueError):
                v2.evidence(**{**both,"exports":paths})

    def test_reject_reviewless_mismatches(self):
        for case in ("role","course","version","pending","grade","duplicate","revision","unproposed"):
            data=json.loads(json.dumps(self.snap))
            if case=="role": data["items"][0]["role"]="unknown"
            elif case=="course": data["course_id"]="another"
            elif case=="version": data["source_version"]="stale"
            elif case=="pending": data["items"][0]["review"]="pending"
            elif case=="grade": data["automatic_grade"]=True
            elif case=="duplicate": data["items"].append(data["items"][0])
            elif case=="revision": data["revision"]=True
            else: data["items"][0]["curriculum_ids"].append("unproposed")
            path=self.root/(case+".json");v2.write(path,data)
            with self.subTest(case=case),self.assertRaises(ValueError):
                v2.evidence(**{**self.info,"exports":[path]})

    def test_curriculum_proposals_remain_teacher_choice(self):
        root=self.root/"proposals"
        self.prepare("randonnee-a-velo",root)
        _, draft=v2.handoff(root)
        c=draft["review"]["curriculum_candidates"][0]
        item=next(s for s in draft["plan"]["steps"] if s["id"]==c["step_id"])
        self.assertNotIn(c["course_id"],item["curriculum_ids"])
        payload=self.snapshot(draft)
        payload["items"]=[{"step_id":item["id"],"role":item["role"],"curriculum_ids":[c["course_id"]],
                            "observation":"Association revue","review":"teacher_accepted"}]
        path=self.root/"choice.json";v2.write(path,payload)
        parsed,_=v2.evidence(handoff_dir=root,exports=[path],inkuisite=self.paths["inkuisite"])
        self.assertEqual(parsed["items"][0]["curriculum_ids"],[c["course_id"]])

    def test_individual_confirmed_ledger_idempotent_and_no_group_attribution(self):
        row=self.attribution(self.snap["items"][0])
        review,_=self.review([row])
        db=self.root/"local.sqlite3"
        kwargs={**self.info,"review_path":review,"db_path":db}
        with self.assertRaises(ValueError): v2.individual_import(**kwargs)
        self.assertFalse(db.exists())
        first=v2.individual_import(**kwargs,confirm=True)
        repeated=v2.individual_import(**kwargs,confirm=True)
        self.assertEqual((first["new_records"],first["new_reviews"]),(1,1))
        self.assertEqual((repeated["new_records"],repeated["new_reviews"]),(0,0))
        with ledger.connect(db) as conn:
            report=ledger.rapport(conn,self.snap["session_id"],"eleve-a001")
            self.assertEqual(report["tentatives"],1)
            self.assertFalse(report["maitrise_automatique"])
            self.assertEqual(report["preuves_validees_par_enseignant"],1)
            self.assertEqual(conn.execute("SELECT observation FROM preuves").fetchone()[0],row["individual_observation"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM tandem_handoff_sources").fetchone()[0],1)
            candidates=ledger.portfolio_candidates(conn,self.snap["session_id"],"eleve-a001")
            self.assertEqual(len(candidates["items"]),1)
            self.assertFalse(candidates["publication_authorized"])
            self.assertEqual(ledger.rapport(conn,self.snap["session_id"],"eleve-absent")["tentatives"],0)

    def test_atomic_conflict_rolls_back_every_row(self):
        row=self.attribution(self.snap["items"][0]);review,data=self.review([row])
        db=self.root/"local.sqlite3"
        v2.individual_import(**self.info,review_path=review,db_path=db,confirm=True)
        newrow=self.attribution(self.snap["items"][1],"eleve-b002")
        data["attributions"]=[newrow,{**row,"assistance":"autonome"}]
        changed=self.root/"changed.json";v2.write(changed,data)
        with self.assertRaises(ValueError):
            v2.individual_import(**self.info,review_path=changed,db_path=db,confirm=True)
        with ledger.connect(db) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM preuves").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM attributions").fetchone()[0],1)

    def test_no_authority_from_export_and_no_pii_identifier(self):
        row=self.attribution(self.snap["items"][0]);review,data=self.review([row])
        for i, variant in enumerate((
            {**data,"export_verified_by_teacher":False},
            {**data,"attributions":[{**row,"individual_confirmed":False}]},
            {**data,"attributions":[{**row,"eleve_ref":"Nom Prénom"}]},
            {**data,"attributions":[{**row,"decision":"automatic"}]},
            {**data,"attributions":[{**row,"objectif_ref":"unknown"}]},
            {**data,"attributions":[row,row]},
        )):
            path=self.root/f"bad-{i}.json";v2.write(path,variant)
            db=self.root/f"bad-{i}.sqlite3"
            with self.assertRaises(ValueError):
                v2.individual_import(**self.info,review_path=path,db_path=db,confirm=True)
            self.assertFalse(db.exists())

    def test_all_seventeen_owner_missions(self):
        ids=sorted(p.stem for p in (self.paths["kontexte"]/"data/missions").glob("*.json"))
        self.assertEqual(len(ids),17)
        cards=0
        steps=0
        for mid in ids:
            directory=self.root/("all-"+mid)
            meta=self.prepare(mid,directory)
            _,draft=v2.handoff(directory)
            steps+=len(draft["plan"]["steps"])
            cards+=meta["cards"]["available"]
            self.assertEqual((directory/"cartes").exists(),meta["cards"]["available"])
            self.assertFalse(meta["orgo_session_created"])
        self.assertEqual((cards,steps),(7,92))

    def test_new_revision_not_double_counted_and_same_revision_conflict(self):
        row=self.attribution(self.snap["items"][0]);review,data=self.review([row])
        db=self.root/"local.sqlite3"
        result=v2.individual_import(**self.info,review_path=review,db_path=db,confirm=True)
        changed={**self.snap,"revision":6}
        path=self.root/"rev6.json";v2.write(path,changed)
        parsed,_=v2.evidence(**{**self.info,"exports":[path]})
        data["revision"]=6;data["export_sha256_canonical"]=v2.digest(parsed)
        r6=self.root/"r6.json";v2.write(r6,data)
        second=v2.individual_import(**{**self.info,"exports":[path]},review_path=r6,db_path=db,confirm=True)
        self.assertEqual(second["new_records"],0)
        self.assertEqual(second["new_reviews"],0)
        changed["items"][2]["observation"]="Autre texte sur la même révision"
        divergent=self.root/"divergent.json";v2.write(divergent,changed)
        parsed,_=v2.evidence(**{**self.info,"exports":[divergent]})
        data["export_sha256_canonical"]=v2.digest(parsed)
        r6bad=self.root/"r6bad.json";v2.write(r6bad,data)
        with self.assertRaises(ValueError):
            v2.individual_import(**{**self.info,"exports":[divergent]},review_path=r6bad,db_path=db,confirm=True)
        self.assertEqual(result["receipts"],second["receipts"])
