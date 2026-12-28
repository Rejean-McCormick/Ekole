"""Live graph, navigation and media boundaries over owner source and authenticated HTTP."""
from __future__ import annotations
import hashlib
import http.server
import json
import os
from pathlib import Path
import sqlite3
import struct
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zlib
from types import SimpleNamespace

from launcher import Environment, ENGINE, create_handler
import graphe_local
import visuals


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf8')


def sibling(name):
    key={'Ekole-Quebec':'EKOLE_QUEBEC_ROOT','Ekole-Pastorale':'EKOLE_PASTORALE_ROOT',
         'kOA-Wormhole':'WORMHOLE_ROOT'}.get(name)
    if key and os.environ.get(key):
        p=Path(os.environ[key]).resolve()
        return p if p.is_dir() else None
    aliases={name.casefold()}
    if name=='Ekole-Pastorale':aliases.add('ecole-pastorale')
    return next((p for p in ENGINE.parent.iterdir()
                 if p.is_dir() and p.name.casefold() in aliases), None)


def png():
    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB',128,128,8,2,0,0,0)) +
            chunk(b'IDAT', zlib.compress((b'\0' + b'\x7f'*384)*128)) + chunk(b'IEND',b''))


class GraphFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        courses = []
        for cid, prerequisites in [('alpha', []), ('beta', ['alpha']), ('gamma', [])]:
            write(self.root/'cours'/f'{cid}.json', {'id': cid, 'modules': [{'texte': 'PRIVATE-BODY'}]})
            courses.append({'id': cid, 'titre': cid.title(), 'discipline': 'Test',
                            'prerequis': prerequisites, 'fichier':f'cours/{cid}.json'})
        self.pack = {'format':'ekole.content-pack/0.1','id':'fixture','nom':'Essai',
                     'politique_publication':'vues_separees','cours':courses,
                     'parcours':[{'id':'annee-a','titre':'A','cours_ids':['alpha','beta']},
                                 {'id':'annee-b','titre':'B','cours_ids':['gamma']}]}
        write(self.root/'pack.json', self.pack)
        write(self.root/'publications/eleve/alpha.json',
              {'id':'alpha','modules':[{'texte':'APPROVED-LOCAL'}]})
        write(self.root/'publications/eleve/gamma.json',
              {'id':'gamma','publication_autorisee':False,'modules':[{'texte':'DENIED-BODY'}]})
        self.relations = [{'id':'beta/requires/alpha','type':'requires','from':'beta','to':'alpha',
                           'justification':'TEACHER-SENTINEL'},
                          {'id':'gamma/reinforces/beta','type':'reinforces','from':'gamma','to':'beta',
                           'provenance':'PRIVATE-PROVENANCE'},
                          {'id':'alpha/recommends_before/gamma','type':'recommends_before','from':'alpha','to':'gamma',
                           'justification':'ONLY-CANONICAL'}]
        write(self.root/'catalogue/graphe_pedagogique.json',
              {'format':'qc.learning-graph/1.2','count':3,'relations':self.relations})
        write(self.root/'integrations/graphe.json', {'format':'ekole.graph-preview/1','relations':self.relations[1:2]})
        self.env = Environment(self.root,False)
        self.states = {}
        class Editorial:
            def publication_states(_):
                return dict(self.states)
            def publication_state(_, cid):
                return self.states.get(cid, 'jamais_publie_local_b2'), None
        self.env.activity_catalogue = SimpleNamespace(editorial=Editorial(),univers=None,role_paths=None,kolor=None)
        for cid in ('alpha','beta','gamma'):
            write(self.root/'kristals'/cid/'experience/RESSOURCES_VISUELLES.json',
                  {'visuels':[{'slot':'cover','prompt_conceptuel':'PRIVATE-PROMPT','texte_alternatif':'Illustration'}]})
            visuals.save_image(self.root,cid,'cover',png())
            visuals.set_publication(self.root,cid,'cover',True)
            # Theme publication folder existed before a potential B2 withdrawal.
            f = self.root/'publications/visuels-themes/aquarelle'/cid/'cover.webp'
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(png())

    def test_source_projection_separates_private_and_public(self):
        public = graphe_local.public_projection(self.root,self.pack)
        private = graphe_local.teacher_projection(self.root,self.pack)
        self.assertEqual(len(public['relations']),2)
        self.assertEqual(len(private['relations']),3)
        self.assertEqual(private['audit']['status'],'PASS')
        for secret in ('PRIVATE-PROVENANCE','TEACHER-SENTINEL','ONLY-CANONICAL'):
            self.assertNotIn(secret,json.dumps(public))
            self.assertIn(secret,json.dumps(private))
        self.assertIn('gamma',public['noeuds'])
        self.assertEqual(public['noeuds']['gamma']['parcours'],['annee-b'])
        self.assertEqual(public['parcours']['annee-a']['cours_ids'],['alpha','beta'])

    def test_invalid_or_unaligned_graph(self):
        # Public metadata cannot gain a canonical-only relation, even on corrupt canonical data.
        write(self.root/'catalogue/graphe_pedagogique.json',
              {'format':'qc.learning-graph/1.2','count':1,'relations':self.relations[1:2]})
        self.assertEqual(graphe_local.teacher_projection(self.root,self.pack)['audit']['status'],'REVIEW')
        self.assertEqual(len(graphe_local.public_projection(self.root,self.pack)['relations']),2)
        bad = dict(self.relations[0], **{'to':'not-in-pack'})
        write(self.root/'integrations/graphe.json', {'format':'ekole.graph-preview/1','relations':[bad]})
        with self.assertRaises(ValueError):graphe_local.public_projection(self.root,self.pack)

    def test_live_endpoints_fail_closed(self):
        public = http.server.ThreadingHTTPServer(('127.0.0.1',0),create_handler(self.env))
        teacher = http.server.ThreadingHTTPServer(('127.0.0.1',0),create_handler(self.env,True))
        servers = [public,teacher]
        threads = [threading.Thread(target=s.serve_forever,daemon=True) for s in servers]
        for t in threads:t.start()
        def get(server, path, auth=False):
            req = urllib.request.Request(f'http://127.0.0.1:{server.server_port}'+path,
                   headers={'Cookie':f'EkoleTeacher={self.env.key}'} if auth else {})
            with urllib.request.urlopen(req,timeout=5) as r: return r.read()
        def denied(server,path,status,auth=False):
            with self.assertRaises(urllib.error.HTTPError) as error:
                get(server,path,auth)
            self.assertEqual(error.exception.code,status);error.exception.close()
        try:
            # Full teacher graph cannot be read without the existing teacher session.
            denied(public,'/api/integrations/graphe-prive.json',404)
            denied(teacher,'/api/integrations/graphe-prive.json',401)
            priv=json.loads(get(teacher,'/api/integrations/graphe-prive.json',True))
            self.assertEqual(len(priv['relations']),3)
            data=json.loads(get(public,'/api/integrations/graphe.json'))
            self.assertTrue(data['noeuds']['alpha']['publication_eleve'])
            self.assertFalse(data['noeuds']['gamma']['publication_eleve'])
            self.assertNotIn('PRIVATE-PROVENANCE',json.dumps(data))
            # Explicit owner visual approval works, even if a lesson body is being prepared.
            self.assertEqual(get(public,'/api/media/alpha/cover'),png())
            self.assertEqual(get(public,'/api/media/beta/cover'),png())
            # Explicit owner denial suppresses all asset paths, including theme overrides.
            for path in ['/api/visuels/gamma.json','/api/visuels-themes/gamma.json',
                         '/api/media/gamma/cover?theme=aquarelle']:
                denied(public,path,404)
            self.assertEqual(get(teacher,'/api/media/gamma/cover',True),png())
            # Existing B2 withdrawal is authoritative for graph availability and lesson media.
            self.states['alpha']='retire_local_b2'
            data=json.loads(get(public,'/api/integrations/graphe.json'))
            self.assertFalse(data['noeuds']['alpha']['publication_eleve'])
            self.assertEqual(data['noeuds']['alpha']['etat_publication_eleve'],'retire_local_b2')
            for path in ['/api/visuels/alpha.json','/api/visuels-themes/alpha.json','/api/media/alpha/cover?theme=aquarelle']:
                denied(public,path,404)
            denied(public,'/api/integrations/navigation.json',404)
            self.assertEqual(json.loads(get(teacher,'/api/integrations/navigation.json',True))['status'],'DEMO_SOURCE_MISSING')
            def unavailable(*_):
                raise sqlite3.OperationalError('simulated database unavailable')
            self.env.activity_catalogue.editorial.publication_states = unavailable
            self.env.activity_catalogue.editorial.publication_state = unavailable
            denied(public,'/api/integrations/graphe.json',503)
            denied(public,'/api/media/alpha/cover',503)
        finally:
            for s in servers:s.shutdown();s.server_close()
            for t in threads:t.join(timeout=5)


class RealSources(unittest.TestCase):
    def test_quebec_owner_graph_and_wormhole(self):
        root=sibling('Ekole-Quebec')
        if not root:self.skipTest('Dépôt Québec non fourni')
        env=Environment(root,False)
        statuses={cid:env.student_status(cid,{}) for cid in env.by_id}
        graph=graphe_local.teacher_projection(root,env.pack,statuses)
        self.assertEqual(graph['audit']['status'],'PASS')
        self.assertEqual(graph['audit']['canonical_relations'],252)
        self.assertEqual(graph['audit']['preview_relations'],85)
        self.assertEqual(graph['audit']['public_relations'],175)
        self.assertEqual(graph['audit']['pack_prerequisites'],134)
        self.assertEqual(len(graph['noeuds']),202)
        self.assertEqual(len(graph['parcours']),6)
        self.assertEqual(sum(n['publication_eleve'] for n in graph['noeuds'].values()),3)
        public=graphe_local.public_projection(root,env.pack,statuses)
        self.assertEqual(len(public['relations']),175)
        self.assertFalse(any('justification' in r or 'provenance' in r for r in public['relations']))
        wormhole=sibling('kOA-Wormhole')
        if wormhole:
            nav=graphe_local.navigation_inventory(env.pack,wormhole)
            self.assertEqual(nav['status'],'PASS')
            self.assertEqual(len(nav['liens']),202)
            self.assertFalse(nav['destination_reelle_verifiee'])

    def test_pastorale_manifest_only_and_media_gate(self):
        root=sibling('Ekole-Pastorale')
        if not root:self.skipTest('Dépôt Pastorale non fourni')
        env=Environment(root,False)
        statuses={cid:env.student_status(cid,{}) for cid in env.by_id}
        graph=graphe_local.teacher_projection(root,env.pack,statuses)
        self.assertEqual(graph['audit']['status'],'MANIFEST_ONLY')
        self.assertEqual(len(graph['relations']),32)
        self.assertEqual(len(graph['parcours']),7)
        self.assertFalse(any(n['publication_eleve'] for n in graph['noeuds'].values()))
        self.assertFalse(any(env.student_media_allowed(cid) for cid in env.by_id))
        wormhole=sibling('kOA-Wormhole')
        if wormhole:
            nav=graphe_local.navigation_inventory(env.pack,wormhole)
            self.assertEqual(nav['status'],'PASS')
            self.assertEqual(len(nav['liens']),32)


if __name__=='__main__':unittest.main()
