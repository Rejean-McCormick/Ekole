"""Integration check for the cumulative overlay (set EKOLE_CATALOGUE_TEST to its build)."""
import http.cookiejar
import http.server
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from activite_locale import Catalogue
from launcher import Environment, create_handler


@unittest.skipUnless(os.environ.get('EKOLE_CATALOGUE_TEST'), 'Catalogue cumulatif non fourni')
class CatalogueTests(unittest.TestCase):
    def test_catalogue_projections_and_teacher_release(self):
        repos = Path(__file__).resolve().parents[2]
        env = Environment(repos / 'ekole-quebec', True)
        index = Path(os.environ['EKOLE_CATALOGUE_TEST']).resolve()
        with TemporaryDirectory() as work:
            # Use the real verified build, with a separate database for these fictitious submissions.
            catalogue = Catalogue(index, env.by_id, repos / 'Inkuisite',
                                  database=Path(work) / 'tests.sqlite3', content=env.content, pack=env.pack)
            env.activity_catalogue = catalogue
            with http.server.ThreadingHTTPServer(('127.0.0.1', 0), create_handler(env)) as pupil, \
                 http.server.ThreadingHTTPServer(('127.0.0.1', 0), create_handler(env, True)) as teacher:
                threads = [Thread(target=server.serve_forever) for server in (pupil, teacher)]
                for thread in threads:
                    thread.start()
                try:
                    self.exercise(f'http://127.0.0.1:{pupil.server_port}',
                                  f'http://127.0.0.1:{teacher.server_port}', env)
                finally:
                    pupil.shutdown()
                    teacher.shutdown()
                    for thread in threads:
                        thread.join()

    def exercise(self, pupil, teacher, env):
        browser = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
        attempts = '/api/activites-locales/tentatives'
        def get_json(host, path, opener=urlopen):
            with opener(host + path, timeout=5) as response:
                return json.load(response)

        def post(host, path, data, opener=urlopen, csrf=None):
            headers = {'Content-Type': 'application/json', 'Origin': host}
            if csrf:
                headers['X-Ekole-CSRF'] = csrf
            with opener(Request(host + path, json.dumps(data).encode(), headers), timeout=5) as response:
                return json.load(response)

        with self.assertRaises(HTTPError) as error:
            get_json(teacher, attempts + '.json')
        self.assertEqual(error.exception.code, 401)
        with browser.open(teacher + '/open?' + urlencode({'key': env.key}), timeout=5):
            pass
        self.assertEqual(len(get_json(teacher, '/api/activites-locales/scenarios.json', browser.open)), 60)
        self.assertEqual(len(get_json(pupil, '/api/portail-spek.json')), 20)
        self.exercise_lessons(pupil, teacher, env, get_json, post, browser)
        pack = get_json(pupil, '/api/pack.json')
        self.assertEqual(sum(bool(c.get('fiche_decouverte')) for c in pack['cours']), 202)
        fiche = get_json(pupil, '/notions-spek/qc-pri-ad-001/fr/document.json')
        self.assertIn('corps', fiche['title'])
        self.assertNotIn('preuve_attendue', json.dumps(fiche))
        banks = get_json(teacher, '/api/banques-locales.json', browser.open)
        self.assertEqual((len(banks), sum(row['items'] for row in banks)), (202, 2183))
        self.assertEqual(get_json(pupil, '/api/banques-locales/disponibles.json'), [])
        cid = 'qc-pri-ma-009'
        route = f'/api/banques-locales/{cid}.json'
        with self.assertRaises(HTTPError) as error:
            get_json(pupil, route)
        self.assertEqual(error.exception.code, 404)
        bank = get_json(teacher, route, browser.open)
        first = bank['items'][0]
        self.assertIn('original', first)
        base = {'cours': cid, 'item': first['id'], 'source': bank['source'], 'revision': first['revision'],
                'reviewer': 'Fixture locale', 'reason': 'Essai de la chaîne de revue'}
        approval = {**base, 'prompt': 'Question fictive à corriger par une personne.',
                    'stimulus': 'Support fictif.', 'criterion': 'La démarche est expliquée.',
                    'feedback': 'Expliquer une étape.', 'confirmed': True}
        with self.assertRaises(HTTPError) as error:
            post(pupil, '/api/banques-locales/review', approval)
        self.assertEqual(error.exception.code, 401)
        with self.assertRaises(HTTPError) as error:
            post(teacher, '/api/banques-locales/review', {**approval, 'source': 'stale'},
                 browser.open, env.csrf)
        self.assertEqual(error.exception.code, 422)
        reviewed = post(teacher, '/api/banques-locales/review', approval, browser.open, env.csrf)
        self.assertEqual(get_json(pupil, '/api/banques-locales/disponibles.json'), [cid])
        with self.assertRaises(HTTPError) as error:
            post(teacher, '/api/banques-locales/review', approval, browser.open, env.csrf)
        self.assertEqual(error.exception.code, 422)
        start = post(pupil, '/api/banques-locales/start', {'cours': cid})
        item = start['exam']['items'][0]
        self.assertEqual(item['kind'], 'rubric')
        self.assertNotIn('upstream_item', item)
        self.assertNotIn('scoring', item)
        post(teacher, '/api/banques-locales/withdraw', {**base, 'revision': reviewed['revision']},
             browser.open, env.csrf)
        self.assertEqual(get_json(pupil, '/api/banques-locales/disponibles.json'), [])
        with self.assertRaises(HTTPError) as error:
            post(pupil, '/api/banques-locales/start', {'cours': cid})
        self.assertEqual(error.exception.code, 422)
        exam = start['exam']
        submitted = post(pupil, '/api/activite-locale/submit', {
            'attempt_id': start['attempt_id'], 'attempt': {'format': 'inkui.attempt/1.0',
                'exam_id': exam['exam_id'], 'exam_digest': exam['exam_digest'],
                'answers': {item['id']: 'Réponse fictive conservée dans la tentative épinglée.'}}})
        self.assertEqual(submitted['status'], 'awaiting_release')
        coverage = get_json(teacher, '/api/activites-locales/couverture.json', browser.open)
        self.assertEqual(len(coverage), 202)
        self.assertEqual(sum(len(item['activites']) for item in coverage), 12)
        self.assertEqual(sum(len(item['micro_mondes']) for item in coverage), 7)
        with self.assertRaises(HTTPError) as error:
            get_json(pupil, '/api/activites-locales/couverture.json')
        self.assertEqual(error.exception.code, 404)

        if env.activity_catalogue.worlds.node:
            public = get_json(pupil, '/eleve/mondes-v12/data/catalogue.json')
            self.assertEqual(len(public['items']), 7)
            for world in public['items']:
                parameters = world['parameters']
                self.assertNotIn('chosen', parameters)
                self.assertNotIn('order', parameters)
                self.assertTrue(all('valid' not in link for link in parameters.get('links', [])))
                self.assertTrue(all('kind' not in row for row in parameters.get('statements', [])))
                if world['type'] == 'representations':
                    state = {'surface': [], 'bande': [], 'collection': []}
                elif world['type'] == 'repartition':
                    state = {'bins': [-1] * parameters['total']}
                elif world['type'] == 'causalite':
                    state = {'order': [event['id'] for event in parameters['events']], 'links': {}}
                elif world['type'] == 'preuves':
                    state = {'classifications': {}}
                else:
                    state = {'selected': []}
                result = post(pupil, '/api/micro-mondes/verifier', {'id': world['id'], 'state': state})
                self.assertFalse(result['proof_of_mastery'])
            with self.assertRaises(HTTPError) as error:
                post(pupil, '/api/micro-mondes/verifier',
                     {'id': 'recit-liens-causaux', 'state': {'order': [], 'links': {}}})
            self.assertEqual(error.exception.code, 422)
        self.assertIn('Bienvenue', get_json(pupil, '/portail-spek/accueil/fr/document.json')['title'])
        if env.activity_catalogue.explorer:
            collection = get_json(pupil, '/eleve/konstellation/data/catalog.json')
            row = collection['entries'][0]
            graph = get_json(pupil, '/eleve/konstellation/' + row['path'])
            self.assertEqual((len(graph['nodes']), len(graph['edges'])), (202, 85))
        old = get_json(pupil, '/api/integrations/activites.json')
        self.assertTrue(all('reponse' not in item and 'retroaction' not in item for item in old['activites']))
        self.assertTrue(post(pupil, '/api/integrations/activites/verifier',
                             {'cours': 'qc-pri-fr-006', 'choix': 0})['correct'])

        for aid, kind, answer in [('recit-du-spectacle', 'single_choice', 'a'),
                                  ('semis-a-comparer', 'multiple_choice', ['b', 'a'])]:
            query = '?id=' + aid
            created = post(pupil, '/api/activite-locale/start' + query,
                           {'locale': 'fr-CA', 'mode': 'pratique'})
            exam = created['exam']
            self.assertEqual(exam['items'][0]['kind'], kind)
            self.assertNotIn('scoring', exam['items'][0])
            score = post(pupil, '/api/activite-locale/submit' + query, {
                'attempt_id': created['attempt_id'], 'attempt': {'format': 'inkui.attempt/1.0',
                    'exam_id': exam['exam_id'], 'exam_digest': exam['exam_digest'],
                    'answers': {'pratique-choisir': answer}}})
            self.assertEqual(score['score'], 1)

        created = post(pupil, '/api/activite-locale/start?id=gouter-partage',
                       {'locale': 'en', 'mode': 'bilan'})
        attempt_id = created['attempt_id']
        exam = created['exam']
        answer = {'bilan-needed': '5', 'bilan-missing': '3', 'bilan-explain': 'A partial group needs a plate.'}
        result = post(pupil, '/api/activite-locale/submit?id=gouter-partage', {
            'attempt_id': attempt_id, 'attempt': {'format': 'inkui.attempt/1.0',
                'exam_id': exam['exam_id'], 'exam_digest': exam['exam_digest'], 'answers': answer}})
        self.assertEqual(result['status'], 'awaiting_release')
        token = {'attempt_id': attempt_id}

        def teacher_action(action, data):
            return post(teacher, attempts + '/' + action, {**token, **data}, browser.open, env.csrf)

        with self.assertRaises(HTTPError) as error:
            post(teacher, attempts + '/inspect', token, browser.open)
        self.assertEqual(error.exception.code, 403)
        private = teacher_action('inspect', {})['result']
        release = {'reviewer': 'Fixture locale', 'result_digest': private['result_digest']}
        with self.assertRaises(HTTPError) as error:
            teacher_action('release', release)
        self.assertEqual(error.exception.code, 422)
        reviewed = teacher_action('review', {'result_digest': private['result_digest'], 'reviews': {
            'format': 'inkui.reviews/1.0', 'attempt_digest': private['attempt_digest'],
            'items': {'bilan-explain': {'reviewer': 'Fixture locale', 'reason': 'Criterion met',
                'evidence': answer['bilan-explain'], 'feedback': 'Good explanation',
                'next_step': 'Check another group', 'criteria_scores': {'incomplete-group': '1'}}}}})
        with self.assertRaises(HTTPError) as error:
            teacher_action('release', release)
        self.assertEqual(error.exception.code, 422)
        self.assertTrue(teacher_action('release', {**release,
            'result_digest': reviewed['result']['result_digest']})['released'])
        result = post(pupil, '/api/activite-locale/result?id=gouter-partage', token)
        self.assertEqual(result['score'], 3)

    def exercise_lessons(self, pupil, teacher, env, get_json, post, browser):
        prefix = '/api/lecons-locales'
        index = get_json(teacher, prefix + '.json', browser.open)
        self.assertEqual(len(index), 6)
        self.assertEqual(sum(len(path['courses']) for path in index), 202)
        self.assertEqual(sum(item['seeded'] for path in index for item in path['courses']), 202)
        for path in index:
            self.assertTrue(any(item['seeded'] for item in path['courses']))
            body = {'parcours': path['id']}
            first = post(teacher, prefix + '/prepare', body, browser.open, env.csrf)
            self.assertEqual(first['created'], len(path['courses']))
            again = post(teacher, prefix + '/prepare', body, browser.open, env.csrf)
            self.assertEqual(again['created'], 0)
            self.assertEqual(again['completed'], 0)

        editorial = env.activity_catalogue.editorial
        path = index[0]
        untouched_id, edited_id = (item['id'] for item in path['courses'][:2])
        with editorial.store.connect() as db:
            for cid in (untouched_id, edited_id):
                draft = editorial.b2.source_scaffold(editorial.source(cid), cid)
                if cid == edited_id:
                    draft['modules'][0]['titre'] = 'Titre rédigé localement'
                db.execute('UPDATE ekole_lessons SET draft=? WHERE course=?',
                           (json.dumps(draft), cid))
        migrated = post(teacher, prefix + '/prepare', {'parcours': path['id']}, browser.open, env.csrf)
        self.assertEqual(migrated['created'], 0)
        self.assertEqual(migrated['completed'], 1)
        self.assertNotEqual(editorial.detail(untouched_id)['draft']['modules'][0]['titre'],
                            'À rédiger pour l’enfant')
        self.assertEqual(editorial.detail(edited_id)['draft']['modules'][0]['titre'],
                         'Titre rédigé localement')

        def lesson(cid):
            return get_json(teacher, prefix + '/' + cid + '.json', browser.open)

        def act(name, data):
            return post(teacher, prefix + '/' + name, data, browser.open, env.csrf)

        first_id, second_id = 'qc-pri-ma-009', 'qc-pri-ap-003'
        first, second = lesson(first_id), lesson(second_id)
        with self.assertRaises(HTTPError) as refused:
            get_json(pupil, prefix + '/' + first_id + '.json')
        self.assertEqual(refused.exception.code, 404)
        preview_route = prefix + '/preview/' + first_id + '.json'
        with self.assertRaises(HTTPError) as refused:
            get_json(pupil, preview_route)
        self.assertEqual(refused.exception.code, 404)
        preview = get_json(teacher, preview_route, browser.open)
        self.assertEqual(preview['revision'], first['revision'])
        self.assertEqual(len(preview['lesson']['modules']), 6)
        self.assertNotIn('teacher_brief', preview['lesson'])
        self.assertFalse(lesson(first_id)['reviewed'])
        self.assertEqual(get_json(pupil, '/api/cours/' + first_id + '.json')['modules'], [])
        for cid, version in ((first_id, first), (second_id, second)):
            act('review', {'course': cid, 'revision': version['revision'],
                           'reviewer': 'Fixture de test', 'confirmed': True})
        revised = act('save', {'course': second_id, 'revision': second['revision'],
                               'modules': second['draft']['modules']})
        with self.assertRaises(HTTPError) as refused:
            act('publish', {'confirmed': True,
                            'courses': {first_id: first['revision'], second_id: second['revision']}})
        self.assertEqual(refused.exception.code, 422)
        self.assertEqual(get_json(pupil, '/api/cours/' + first_id + '.json')['modules'], [])
        act('review', {'course': second_id, 'revision': revised['revision'],
                       'reviewer': 'Fixture de test', 'confirmed': True})
        act('publish', {'confirmed': True,
                        'courses': {first_id: first['revision'], second_id: revised['revision']}})
        result = get_json(pupil, '/api/cours/' + first_id + '.json')
        self.assertEqual(result['modules'], preview['lesson']['modules'])
        self.assertNotIn('teacher_brief', result)
        self.assertNotIn('source_provenance', result)
        self.assertEqual(result, env.activity_catalogue.editorial.export([first_id])[first_id][0])
        act('withdraw', {'course': first_id, 'revision': first['revision'], 'confirmed': True})
        self.assertEqual(get_json(pupil, '/api/cours/' + first_id + '.json')['modules'], [])

        # An existing file pilot is a valid compatibility view until B2 makes
        # a release decision. Its bytes are never modified by these commands.
        pilot_id = 'qc-pri-fr-006'
        pilot_route = '/api/cours/' + pilot_id + '.json'
        legacy_path = env.content / 'publications' / 'eleve' / (pilot_id + '.json')
        legacy_before = legacy_path.read_bytes()
        self.assertEqual(get_json(pupil, pilot_route), json.loads(legacy_before))
        def state():
            return next(row for row in get_json(pupil, '/api/pack.json')['cours'] if row['id'] == pilot_id)
        self.assertEqual(state()['etat_publication_eleve'], 'pilote_legacy')
        pilot = lesson(pilot_id)
        self.assertEqual(pilot['publication_state'], 'jamais_publie_local_b2')
        self.assertEqual(get_json(teacher, '/api/brouillon-eleve/' + pilot_id + '.json', browser.open)['_authority'], 'b2')
        with self.assertRaises(HTTPError) as refused:
            post(teacher, '/api/brouillon-eleve/' + pilot_id + '/publier',
                 {'_revision': 'a' * 64}, browser.open, env.csrf)
        self.assertEqual(refused.exception.code, 409)
        act('review', {'course': pilot_id, 'revision': pilot['revision'],
                       'reviewer': 'Fixture de test', 'confirmed': True})
        act('publish', {'confirmed': True, 'courses': {pilot_id: pilot['revision']}})
        released = get_json(pupil, pilot_route)
        self.assertEqual(released, editorial.export([pilot_id])[pilot_id][0])
        self.assertTrue(state()['publication_eleve'])
        self.assertEqual(state()['etat_publication_eleve'], 'publie_local_b2')

        # An owner restriction takes precedence even after a successful B2
        # release; it must not trigger a fallback to the historical pilot.
        with patch.object(editorial, 'release_allowed', return_value=False):
            self.assertFalse(state()['publication_eleve'])
            self.assertEqual(state()['etat_publication_eleve'], 'retenu_local_b2')
            self.assertEqual(get_json(pupil, pilot_route)['modules'], [])
            with self.assertRaises(ValueError):
                editorial.export([pilot_id])
            with self.assertRaises(HTTPError) as refused:
                act('publish', {'confirmed': True, 'courses': {pilot_id: pilot['revision']}})
            self.assertEqual(refused.exception.code, 422)

        act('withdraw', {'course': pilot_id, 'revision': pilot['revision'], 'confirmed': True})
        self.assertEqual(get_json(pupil, pilot_route)['modules'], [])
        self.assertEqual(state()['etat_publication_eleve'], 'retire_local_b2')
        self.assertFalse(state()['publication_eleve'])
        # New Editorial instance over the same persisted store: withdrawal
        # remains effective while a draft is edited, until another review and
        # publication explicitly replace it.
        env.activity_catalogue.editorial = type(editorial)(editorial.root, editorial.seeds, env.pack, editorial.store)
        self.assertEqual(get_json(pupil, pilot_route)['statut_publication'], 'retire_local_b2')
        revised_pilot = act('save', {'course':pilot_id, 'revision':pilot['revision'],
                                     'modules':pilot['draft']['modules']})
        self.assertEqual(state()['etat_publication_eleve'], 'retire_local_b2')
        self.assertEqual(get_json(pupil, pilot_route)['modules'], [])
        with self.assertRaises(HTTPError) as refused:
            act('publish', {'confirmed':True, 'courses':{pilot_id:revised_pilot['revision']}})
        self.assertEqual(refused.exception.code, 422)
        act('review', {'course':pilot_id, 'revision':revised_pilot['revision'],
                       'reviewer':'Fixture de test', 'confirmed':True})
        act('publish', {'confirmed':True, 'courses':{pilot_id:revised_pilot['revision']}})
        self.assertTrue(state()['publication_eleve'])
        self.assertEqual(state()['etat_publication_eleve'], 'publie_local_b2')
        self.assertEqual(get_json(pupil, pilot_route)['modules'], released['modules'])
        self.assertEqual(legacy_path.read_bytes(), legacy_before)
