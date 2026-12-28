"""V3 mission reconciliation against real owner registries; only synthetic review decisions."""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from types import SimpleNamespace

import graphe_local
from tools import mission_review_v3 as v3
from tools import prepare_education_session as coverage_owner
from tools import tandem_handoff_v2 as v2

HOME = Path(__file__).resolve().parents[2]


def repo(name, env):
    return Path(os.environ.get(env, HOME / name)).resolve()


class MissionReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = {k: repo(n, e) for k,n,e in [
            ('kontexte','Kontexte','KONTEXTE_ROOT'), ('quebec','Ekole-Quebec','EKOLE_QUEBEC_ROOT'),
            ('kompose','Kompose','KOMPOSE_ROOT'), ('akor','Akor','AKOR_ROOT')]}
        for key,value in cls.paths.items():
            if not value.is_dir():
                raise unittest.SkipTest('Dépôt propriétaire requis : '+key)
        cls.temp = tempfile.TemporaryDirectory(dir=HOME if Path(tempfile.gettempdir()).resolve().is_relative_to(v2.CORE) else None)
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.cov = cls.root/'couverture.json'; cls.graph = cls.root/'graphe.json'
        v2.write(cls.cov, coverage_owner.prepare(SimpleNamespace(**cls.paths, mission=None, course=None, coverage=True)))
        pack=json.loads((cls.paths['quebec']/'pack.json').read_text(encoding='utf-8-sig'))
        v2.write(cls.graph, graphe_local.teacher_projection(cls.paths['quebec'],pack))
        cls.inputs = {**cls.paths, 'coverage': cls.cov, 'graph': cls.graph}
        cls.plan = v3.build_review(**cls.inputs)

    def setUp(self):
        self.case = tempfile.TemporaryDirectory(dir=self.root)
        self.addCleanup(self.case.cleanup)
        self.out = Path(self.case.name)

    def test_reconcile_actual_owner_records(self):
        s=self.plan['summary']
        self.assertEqual((s['missions'],s['steps'],s['declared']), (17,92,37))
        self.assertEqual((s['candidate_steps'],s['owner_only_steps'],s['shared_steps'],s['disagreement_steps']), (55,25,25,5))
        self.assertEqual((s['candidate_options'],s['unmapped_steps'],s['blocked_missions'],s['approved_links']), (60,0,10,0))
        self.assertTrue(all(not row['teacher_preview_unlocked'] for row in self.plan['safety_queue']))
        self.assertTrue(all(not row['declared_ids'] for row in self.plan['rows'] if row['choices']))
        self.assertEqual({len(row['choices']) for row in self.plan['rows'] if row['candidate_state']=='disagreement'}, {2})
        self.assertFalse(self.plan['automatic_curriculum_approval'])
        self.assertFalse(self.plan['runtime_admitted'])

    def test_private_outputs_and_no_overwrite(self):
        target = self.out/'plan'
        self.assertEqual(v3.prepare_review(out=target, **self.inputs), self.plan['summary'])
        self.assertEqual(json.loads((target/'mission-revue.json').read_text(encoding='utf8')), self.plan)
        template=json.loads((target/'mission-decisions.json').read_text(encoding='utf8'))
        self.assertEqual(len(template['decisions']),55)
        self.assertFalse(template['attestation_humaine'])
        self.assertTrue(all(d['decision']=='a_revoir' and d['course_ids']==[] for d in template['decisions']))
        with self.assertRaises(FileExistsError):
            v3.prepare_review(out=target, **self.inputs)

    def test_coverage_or_graph_tampering_refused(self):
        for key, path, field in [('coverage',self.cov,'automatic_curriculum_approval'),('graph',self.graph,'statut')]:
            obj=json.loads(path.read_text(encoding='utf8')); obj[field]='Tampered'
            altered=self.out/(key+'.json');v2.write(altered,obj)
            with self.assertRaises(ValueError): v3.build_review(**{**self.inputs,key:altered})

    def test_owner_instruction_hash_and_changed_source(self):
        kon_copy=self.out/'kontexte-copy'; shutil.copytree(self.paths['kontexte'],kon_copy,ignore=shutil.ignore_patterns('__pycache__','.git'))
        reg=kon_copy/v3.KON_CANDIDATES; original=reg.read_bytes()
        altered=json.loads(original);altered['proposals'][0]['instruction_sha256']='0'*64
        reg.write_bytes(v2.json_bytes(altered))
        with self.assertRaises(ValueError): v3.build_review(**{**self.inputs,'kontexte':kon_copy})
        # A legitimate edit to rationale changes no coverage but requires a new reviewer decision.
        edited=json.loads(original);edited['proposals'][0]['rationale']+=' Révision éditoriale de test.'
        reg.write_bytes(v2.json_bytes(edited))
        newer=v3.build_review(**{**self.inputs,'kontexte':kon_copy})
        self.assertNotEqual(newer['review_id'],self.plan['review_id'])
        plan=self.out/'old-plan.json';v2.write(plan,self.plan)
        dec=self.out/'old-decisions.json';v2.write(dec,v3.decisions_template(self.plan))
        with self.assertRaises(ValueError): v3.check_review(out=self.out/'stale',plan=plan,decisions=dec,**{**self.inputs,'kontexte':kon_copy})
        self.assertFalse((self.out/'stale').exists())

    def test_decision_validation_never_approves_automatically(self):
        template=v3.decisions_template(self.plan)
        pending=v3.validate_decisions(self.plan,template)
        self.assertEqual(pending['summary'],{'a_revoir':55,'recommander':0,'ecarter':0})
        first=template['decisions'][0]
        expected=next(r for r in self.plan['rows'] if r['mission_id']==first['mission_id'] and r['step_id']==first['step_id'])
        cid=expected['choices'][0]['course_id']
        first.update(decision='recommander',course_ids=[cid],criteres={cid:'Observation fictive'},commentaire='Revue de test')
        with self.assertRaises(ValueError):v3.validate_decisions(self.plan,template)
        template.update(attestation_humaine=True,reviewer_ref='prof-test')
        result=v3.validate_decisions(self.plan,template)
        self.assertEqual(result['summary'],{'a_revoir':54,'recommander':1,'ecarter':0})
        self.assertFalse(result['automatic_curriculum_approval'])
        self.assertFalse(result['authority_verified'])
        for patch in ({'criteres':{}},{'course_ids':['non-candidat']},{'course_ids':[cid,cid]},{'commentaire':''},{'decision':'accepter'}):
            bad=copy.deepcopy(template);bad['decisions'][0].update(patch)
            with self.subTest(patch=patch),self.assertRaises(ValueError):v3.validate_decisions(self.plan,bad)
        bad=copy.deepcopy(template);bad['decisions'].pop()
        with self.assertRaises(ValueError):v3.validate_decisions(self.plan,bad)

    def test_handoff_preserves_plan_and_evidence_contract(self):
        decisions=v3.decisions_template(self.plan); decisions.update(attestation_humaine=True,reviewer_ref='prof-test')
        rows={(r['mission_id'],r['step_id']):r for r in self.plan['rows']}
        for row in decisions['decisions']:
            if row['mission_id']=='fete-sorciere':
                cid=rows[row['mission_id'],row['step_id']]['choices'][0]['course_id']
                row.update(decision='recommander',course_ids=[cid],criteres={cid:'Critère synthétique'},commentaire='Test')
        plan_path=self.out/'plan.json'; v2.write(plan_path,self.plan)
        dec_path=self.out/'decisions.json'; v2.write(dec_path,decisions)
        kwargs={**self.inputs,'plan':plan_path,'decisions':dec_path,'out':self.out/'handoff','mission':'fete-sorciere'}
        with self.assertRaises(ValueError):v3.prepare_handoff(**kwargs)
        with self.assertRaises(ValueError):v3.prepare_handoff(**{**kwargs,'mission':'boulangerie','confirm':True})
        with self.assertRaises(ValueError):v3.prepare_handoff(**{**kwargs,'mission':'randonnee-a-velo','confirm':True})
        result=v3.prepare_handoff(**kwargs,confirm=True)
        folder=kwargs['out']/result['handoff']; meta,draft=v2.handoff(folder)
        self.assertEqual(len(draft['review']['curriculum_candidates']),3)
        self.assertFalse(meta['runtime_admitted'])
        original=coverage_owner.prepare(SimpleNamespace(**self.paths,mission='fete-sorciere',course=None,coverage=False))
        self.assertEqual(original['plan'],draft['plan'])
        steps, candidates=v2._index(draft)
        for cid in draft['review']['curriculum_candidates']:
            self.assertNotIn(cid['course_id'], steps[cid['step_id']]['curriculum_ids'])
            self.assertIn(cid['course_id'],candidates[cid['step_id']])
        # The unchanged V2 evidence adapter recognises the manually reviewed candidate.
        inkuisite=repo('Inkuisite','INKUISITE_ROOT')
        if inkuisite.is_dir():
            example=draft['review']['curriculum_candidates'][0]; step=steps[example['step_id']]
            evidence={'format':'orgo.education-reviewed-evidence/1','session_id':'00000000-0000-4000-8000-000000000001',
                      'revision':1,'mission_id':meta['mission_id'],'source_version':meta['source_version'],'course_id':meta['course_id'],
                      'automatic_grade':False,'items':[{'step_id':step['id'],'role':step['role'],
                        'curriculum_ids':[example['course_id']],'observation':'Exemple synthétique','review':'teacher_accepted'}]}
            export=self.out/'observations.json';v2.write(export,evidence)
            imported,_=v2.evidence(handoff_dir=folder,exports=[export],inkuisite=inkuisite)
            self.assertEqual(imported['items'][0]['curriculum_ids'],[example['course_id']])


if __name__ == '__main__':
    unittest.main()
