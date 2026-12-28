"""Contract, privacy and offline interaction regressions for the V3 review dashboard."""
from __future__ import annotations

import base64
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE / "tools"))
import review_dashboard_v3 as dashboard


def media(tag="quebec"):
    pack = dashboard.PACKS[tag]
    cid = "qc-pri-ma-001" if tag == "quebec" else "EPC-FOI-001"
    key = {"course_id": cid, "slot": "concept", "theme": "camping"}
    c = {**key, "candidate_id": "1" * 64, "sha256": "2" * 64, "source": "bank-1",
         "path": "collections/model/lots/camping/image.webp", "origin": "collection",
         "variant": "modèle", "decoded": True, "eligible_private_staging": True}
    return {"format": "ekole.media-recommendations/3", "policy": dashboard.PRIVATE_POLICY,
            "pack_id": pack, "theme_filter": None, "publication_authorized": False,
            "automatic_selection": False,
            "rows": [{**key, "state": "UNIQUE_A_REVOIR", "original_state": "CANDIDAT_A_REVOIR",
                      "alt": "<script>alert('test')</script>", "declaration": "manifest_pack",
                      "alt_review_required": True,
                      "groups": [{"candidate_id": c["candidate_id"], "sha256": c["sha256"],
                                  "candidate": c, "copy_count": 1, "evidence": {},
                                  "copies": [{"source": "bank-1", "path": c["path"]}]}],
                      "recommendation": c["candidate_id"], "alternatives": []}]}


def coverage():
    return {"format": "ekole.teacher-coverage/1", "automatic_curriculum_approval": False,
            "private_teacher_only": True,
            "totals": {"steps": 1, "missions": 1, "declared": 0, "proposed_only": 1,
                       "unlinked": 0, "missions_with_cards": 0},
            "missions": [{"mission_id": "atelier", "source_version": "0.1.0",
                          "cards": {"available": False},
                          "steps": [{"step_id": "phase-1", "state": "proposed_only",
                                     "declared_ids": [], "proposed_ids": ["qc-pri-ma-001"]}]}]}


def mission():
    return {"format": "ekole.mission-review/3", "private_teacher_only": True,
            "review_id": "a" * 64, "automatic_curriculum_approval": False,
            "official_curriculum_alignment": False, "runtime_admitted": False,
            "publication_authorized": False, "summary": {"candidate_steps": 1},
            "safety_queue": [],
            "rows": [{"mission_id": "atelier", "step_id": "phase-1", "source_version": "0.1.0",
                      "state": "proposed_only", "declared_ids": [], "candidate_state": "shared",
                      "instruction": "Instruction synthétique", "role": "élève", "cards_available": False,
                      "choices": [{"course_id": "qc-pri-ma-001", "titre": "Titre", "discipline": "Mathématique",
                                   "objectif": "Objectif test", "preuve": "Preuve test", "sources": []}]}]}


def data():
    return {
        "format": "ekole.private-review-dashboard/3", "publication_authorized": False,
        "diagnostic": {"repositories": {"Ekole": {"state": "PRESENT"}}, "brand_assets": {"logo": "PRESENT"}},
        "graph": {"nodes": {"qc-pri-ma-001": {"titre": "Cours test", "discipline": "Mathématique",
                                              "parcours": ["annee-1"], "etat_publication_eleve": "non_verifie"}},
                  "audit": {"canonical_relations": 0, "canonical_requires": 0, "public_relations": 0},
                  "edges": [], "navigation": {}},
        "media": {k: dashboard.media_summary(media(k), k) for k in dashboard.PACKS},
        "mission": dashboard.mission_summary(coverage(), mission()),
    }


class TestReviewDashboard(unittest.TestCase):
    def test_selection_is_explicit_and_exact_v2(self):
        m = dashboard.media_summary(media(), "quebec")
        out = dashboard.make_selection(m, ["1" * 64])
        self.assertEqual(out["format"], "ekole.media-private-selection/2")
        self.assertEqual(out["decision"], dashboard.PRIVATE_POLICY)
        self.assertEqual(out["choices"], [{"course_id": "qc-pri-ma-001", "slot": "concept", "theme": "camping",
                                          "candidate_id": "1" * 64, "sha256": "2" * 64}])
        with self.assertRaises(ValueError):
            dashboard.make_selection(m, [])
        with self.assertRaises(ValueError):
            dashboard.make_selection(m, ["f" * 64])

    def test_inconsistent_group_and_recommendation_rejected(self):
        d = media()
        d["rows"][0]["groups"][0]["candidate"]["eligible_private_staging"] = False
        with self.assertRaises(ValueError):
            dashboard.media_summary(d, "quebec")
        d = media()
        d["rows"][0]["recommendation"] = "f" * 64
        with self.assertRaises(ValueError):
            dashboard.media_summary(d, "quebec")
        d = media()
        d["publication_authorized"] = True
        with self.assertRaises(ValueError):
            dashboard.media_summary(d, "quebec")

    def test_duplicate_scene_refused(self):
        d = media()
        d["rows"].append(copy.deepcopy(d["rows"][0]))
        with self.assertRaises(ValueError):
            dashboard.media_summary(d, "quebec")
        d = media()
        second = copy.deepcopy(d["rows"][0]["groups"][0])
        second["candidate_id"] = second["candidate"]["candidate_id"] = "3" * 64
        second["sha256"] = second["candidate"]["sha256"] = "4" * 64
        d["rows"][0]["groups"].append(second)
        m = dashboard.media_summary(d, "quebec")
        with self.assertRaises(ValueError):
            dashboard.make_selection(m, ["1" * 64, "3" * 64])

    def test_mission_default_no_attestation_and_coverage_integrity(self):
        m = dashboard.mission_summary(coverage(), mission())
        self.assertFalse(m["template"]["attestation_humaine"])
        self.assertEqual(m["template"]["decisions"][0]["decision"], "a_revoir")
        with self.assertRaises(ValueError):
            dashboard.mission_summary(coverage(), mission(), {**m["template"], "attestation_humaine": True})
        d = mission()
        d["rows"][0]["state"] = "declared"
        with self.assertRaises(ValueError):
            dashboard.mission_summary(coverage(), d)

    def test_plan_bound_to_source_report_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for tag in dashboard.PACKS:
                source = {"format": "ekole.media-resolution/2", "publication_authorized": False,
                          "pack_id": dashboard.PACKS[tag], "rows": []}
                (root / ("medias-" + tag + ".json")).write_text(json.dumps(source), encoding="utf-8")
                plan = media(tag)
                plan["source_report_sha256"] = dashboard.canonical_json_sha(source)
                (root / ("plan-" + tag + ".json")).write_text(json.dumps(plan), encoding="utf-8")
            (root / "couverture-privee.json").write_text(json.dumps(coverage()), encoding="utf-8")
            (root / "graphe-prive.json").write_text("{}", encoding="utf-8")
            # Inventaire altered since media plan creation.
            (root / "medias-quebec.json").write_text(
                json.dumps({"format": "ekole.media-resolution/2", "publication_authorized": False,
                            "pack_id": "primaire-qc", "rows": [], "modified": True}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "empreinte"):
                dashboard.compose_data(root, root/"plan-quebec.json", root/"plan-pastorale.json")
            # Mission plan missing its coverage/graph digests.
            (root / "mission.json").write_text(json.dumps(mission()), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "empreintes"):
                dashboard.compose_data(root, root/"plan-quebec.json", root/"plan-pastorale.json", root/"mission.json")

    def test_safe_html_embeds_data_and_hash_restricted_scripts(self):
        d = data()
        serialized = dashboard.render_html(d)
        self.assertNotIn("<script>alert('test')</script>", serialized)
        self.assertIn("\\u003cscript\\u003ealert", serialized)
        for src in (dashboard.STYLE, dashboard.SCRIPT):
            digest = base64.b64encode(hashlib.sha256(src.encode()).digest()).decode()
            self.assertIn("sha256-" + digest, serialized)
        self.assertIn("connect-src", serialized)
        self.assertNotIn("innerHTML", dashboard.SCRIPT)
        self.assertNotIn("fetch(", dashboard.SCRIPT)

    def test_output_no_clobber_no_repo_no_public_no_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "new.html"
            dashboard.write_dashboard(data(), target)
            with self.assertRaises(ValueError):
                dashboard.write_dashboard(data(), target)
            with self.assertRaises(ValueError):
                dashboard.write_dashboard(data(), root / "public" / "new.html")
            source = root / "owner"
            source.mkdir()
            with self.assertRaises(ValueError):
                dashboard.write_dashboard(data(), source / "new.html", [source])
            fake_git = root / "repo" / ".git"
            fake_git.mkdir(parents=True)
            (fake_git / "HEAD").write_text("ref: refs/heads/main")
            with self.assertRaises(ValueError):
                dashboard.write_dashboard(data(), fake_git.parent / "new.html")
            try:
                alias = root / "alias"
                alias.symlink_to(source, target_is_directory=True)
            except (OSError, NotImplementedError):
                return
            with self.assertRaises(ValueError):
                dashboard.write_dashboard(data(), alias / "new.html")

    @unittest.skipUnless(shutil.which("node"), "Node requis pour la simulation DOM")
    def test_offline_dom_actions_export_and_no_automatic_choice(self):
        # Lightweight simulated DOM; no browser or new dependency is needed.
        # Exercise the actual bundled JavaScript rather than a separate mock
        # exporter implementation. Browser rendering is a separate QA step.
        harness = r"""
const vm=require('vm'), assert=require('assert/strict'), fs=require('fs');
const input=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
class E {
 constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.attrs={};this.listeners={};this._text='';this.value='';this.disabled=false;this.checked=false;}
 get lastChild(){return this.children[this.children.length-1];}
 get textContent(){return this._text+this.children.map(c=>c.textContent||'').join('');}
 set textContent(t){this._text=String(t);this.children=[];}
 append(...xs){this.children.push(...xs);}
 replaceChildren(...xs){this.children=xs;this._text='';}
 setAttribute(k,v){this.attrs[k]=v;}
 addEventListener(k,fn){this.listeners[k]=fn;}
 click(){if(this.listeners.click&&!this.disabled)this.listeners.click();else if(this.tagName==='a')downloadName=this.download;}
 remove(){}
}
const nodes=Object.fromEntries(['report-data','content','status','tabs'].map(id=>[id,new E('div')]));
nodes['report-data'].textContent=JSON.stringify(input.data);
let blob=null,downloadName='';
const document={getElementById:id=>nodes[id],createElement:t=>new E(t),body:new E('body'),querySelectorAll:()=>nodes.tabs.children};
const ctx={document,Node:E,Blob,URL:{createObjectURL:b=>{blob=b;return 'blob:private';},revokeObjectURL:()=>{}},setTimeout:fn=>fn(),console};
vm.createContext(ctx);vm.runInContext(input.script,ctx);
function all(n,tag){return [ ...(n.tagName===tag?[n]:[]), ...n.children.flatMap(c=>all(c,tag)) ];}
function button(text){const b=all(nodes.content,'button').find(x=>x.textContent.startsWith(text));assert(b,text);return b;}
function go(name){const b=nodes.tabs.children.find(x=>x.textContent===name);assert(b);b.click();}
(async()=>{
 go('Médias');assert(button('Exporter la sélection V2').disabled,'no default media choices');
 button('Ajouter les présélections de cette page').click();assert(!button('Exporter la sélection V2').disabled);
 button('Exporter la sélection V2').click();
 const selected=JSON.parse(await blob.text());assert.equal(downloadName,'selection-quebec-v3.json');
 assert.equal(selected.format,'ekole.media-private-selection/2');assert.equal(selected.choices.length,1);
 assert.equal(selected.choices[0].candidate_id,'1'.repeat(64));
 go('Missions');
 button('Exporter les décisions V3').click();
 let decisions=JSON.parse(await blob.text());assert.equal(decisions.attestation_humaine,false);assert.equal(decisions.decisions[0].decision,'a_revoir');
 // UI's draft is updated through exactly the same in-memory data state
 // as inputs. Explicit non-default decisions are refused without attestation.
 vm.runInContext("missionDraft.decisions[0].decision='recommander';missionDraft.decisions[0].course_ids=['qc-pri-ma-001'];missionDraft.decisions[0].criteres={'qc-pri-ma-001':'Critère de test'};missionDraft.decisions[0].commentaire='Fictif';",ctx);
 blob=null;button('Exporter les décisions V3').click();assert.equal(blob,null);
 assert(nodes.status.textContent.includes('Attestation explicite'));
 vm.runInContext("missionDraft.reviewer_ref='prof-test';missionDraft.attestation_humaine=true;",ctx);
 button('Exporter les décisions V3').click();decisions=JSON.parse(await blob.text());
 assert.equal(decisions.decisions[0].decision,'recommander');assert.equal(decisions.attestation_humaine,true);
 go('Graphe et navigation');assert(nodes.content.textContent.includes('Graphe et navigation'));
 console.log('DOM simulation exports PASS');
})().catch(err=>{console.error(err);process.exit(1);});
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            script = path / "test.cjs"
            fixture = path / "input.json"
            script.write_text(harness, encoding="utf-8")
            fixture.write_text(json.dumps({"data": data(), "script": dashboard.SCRIPT}), encoding="utf-8")
            completed = subprocess.run([shutil.which("node"), str(script), str(fixture)], capture_output=True,
                                       text=True, timeout=20, check=False)
            self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)


if __name__ == "__main__":
    unittest.main()
