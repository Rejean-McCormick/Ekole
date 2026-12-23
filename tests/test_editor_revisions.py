"""Exercise the editor routes without starting a network service."""
import io
import json
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import publications
from launcher import Environment, create_handler


class EditorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = root = Path(tmp.name)
        (root / 'cours').mkdir()
        (root / 'publications/eleve').mkdir(parents=True)
        self.course = {'id':'demo', 'titre':'Titre', 'modules':[{'id':'intro'}]}
        (root / 'cours/demo.json').write_text(json.dumps(self.course), encoding='utf8')
        pack = {'format':'ekole.content-pack/0.1', 'id':'exemple', 'nom':'Démo',
                'politique_publication':'vues_separees', 'parcours':[],
                'cours':[{'id':'demo','titre':'Titre','fichier':'cours/demo.json'}]}
        (root / 'pack.json').write_text(json.dumps(pack), encoding='utf8')
        self.publication = root / 'publications/eleve/demo.json'
        self.env = Environment(root, True)

    def call(self, path, *, teacher=False, body=None, reviewed=False):
        handler = object.__new__(create_handler(self.env, teacher))
        handler.path = path
        handler.server = SimpleNamespace(server_port=21000)
        handler.headers = {'Cookie':'EkoleTeacher='+self.env.key,
                           'Origin':'http://127.0.0.1:21000',
                           'X-Ekole-CSRF':self.env.csrf}
        handler.json = handler.respond = lambda code, value: (code, value)
        if body is None:
            return handler.do_GET()
        raw = json.dumps(body).encode()
        handler.rfile = io.BytesIO(raw)
        handler.headers.update({'Content-Length':str(len(raw)), 'Content-Type':'application/json'})
        if reviewed:
            handler.headers['X-Ekole-Reviewed'] = 'yes'
        return handler.do_POST()

    def save(self, text):
        url = '/api/brouillon-eleve/demo.json'
        _, draft = self.call(url, teacher=True)
        draft['modules'][0].update(titre='Intro', texte=text)
        code, response = self.call(url, teacher=True, body=draft)
        self.assertEqual(code, 200)
        return response['_revision']

    def publish(self, revision, reviewed=True):
        return self.call('/api/brouillon-eleve/demo/publier', teacher=True, reviewed=reviewed,
                         body={'_revision':revision} if revision else {})

    def test_publication_requires_the_reviewed_bytes(self):
        old = self.save('Initial')
        self.assertEqual(self.publish(old)[0], 200)
        previous = self.publication.read_bytes()
        a = self.save('Première version')
        b = self.save('Deuxième version')
        self.assertNotEqual(a, b)
        self.assertEqual(self.publish(a)[0], 409)
        self.assertEqual(self.publish(None)[0], 422)
        self.assertEqual(self.publish(b, reviewed=False)[0], 422)
        self.assertEqual(self.publication.read_bytes(), previous)
        code, result = self.publish(b)
        self.assertEqual(code, 200)
        self.assertEqual(result['_revision'], b)
        self.assertEqual(self.env.student_course('demo')['modules'][0]['texte'], 'Deuxième version')

    def test_uncoordinated_replacement_cannot_be_returned_as_saved_revision(self):
        draft = publications.draft_read(self.root, 'demo', self.course)
        draft['modules'][0].update(titre='Intro', texte='Ma version')
        write = publications.atomic_json
        def replace(path, data):
            write(path, data)
            write(path, {**data, 'titre':'Nouvelle version'})
        with patch.object(publications, 'atomic_json', replace), self.assertRaises(FileExistsError):
            publications.draft_save(self.root, 'demo', draft, self.course)
        self.assertFalse(self.publication.exists())

    def test_one_concurrent_save_wins(self):
        self.save('Initial')
        barrier = threading.Barrier(2)
        def save(text):
            draft = publications.draft_read(self.root, 'demo', self.course)
            draft['modules'][0]['texte'] = text
            barrier.wait(timeout=5)
            try:
                return publications.draft_save(self.root,'demo',draft,self.course)['_revision']
            except FileExistsError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(save, ('Un', 'Deux')))
        self.assertEqual(outcomes.count(None), 1)
        self.assertIn(publications.draft_read(self.root,'demo',self.course)['_revision'], outcomes)

    def test_unapproved_document_stays_private_in_all_views(self):
        def available():
            return self.call('/api/pack.json')[1]['cours'][0]['publication_eleve']
        self.assertFalse(available())
        for flag in ('publication_autorisee','publication_eleve'):
            with self.subTest(flag=flag):
                self.publication.write_text(json.dumps({**self.course, flag:False}), encoding='utf8')
                original = self.publication.read_bytes()
                self.assertFalse(available())
                self.assertFalse(self.env.student_course('demo')['modules'])
                draft = self.call('/api/brouillon-eleve/demo.json', teacher=True)[1]
                self.assertFalse(draft['_published_exists'])
                self.assertEqual(self.publish(self.save('Texte'))[0], 422)
                self.assertEqual(original, self.publication.read_bytes())
        self.publication.write_text('{', encoding='utf8')
        self.assertFalse(available())
        self.publication.write_text(json.dumps(self.course), encoding='utf8')
        self.assertTrue(available())

    def test_structured_lesson_published_then_withdrawn(self):
        released = {'demo'}
        editorial = SimpleNamespace(published_ids=lambda: released,
                                    publication=lambda cid: self.course if cid in released else None)
        self.env.activity_catalogue = SimpleNamespace(
            editorial=editorial, univers=None, kolor=None, banks=None, worlds=None, portal={},
            role_paths=None, activities={}, activity_themes={}, notions={}, explorer=None)
        for expected in (True, False):
            self.assertEqual(self.call('/api/pack.json')[1]['cours'][0]['publication_eleve'], expected)
            coverage = self.call('/api/activites-locales/couverture.json', teacher=True)[1]
            self.assertEqual(coverage[0]['lecon_eleve'], expected)
            self.assertEqual(bool(self.env.student_course('demo')['modules']), expected)
            released.clear()

    def test_sibling_content_catalogues_when_available(self):
        base = Path(__file__).resolve().parents[2]
        count = 0
        for names in (('ecole-pastorale','Ekole-Pastorale'), ('ekole-quebec','Ekole-Quebec')):
            root = next((base/n for n in names if (base/n/'pack.json').is_file()), None)
            if root is None:
                continue
            self.env = Environment(root, False)
            for entry in self.call('/api/pack.json')[1]['cours']:
                with self.subTest(pack=root.name, course=entry['id']):
                    code, data = self.call('/api/cours/'+entry['id']+'.json')
                    self.assertEqual(code, 200)
                    self.assertEqual(entry['publication_eleve'], bool(data['modules']))
                    count += 1
        if not count:
            self.skipTest('Aucun pack de contenu frère disponible')
