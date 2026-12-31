"""Vérifie les vues imprimables Kamel sur la surface enseignante locale."""

from copy import deepcopy
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from threading import Thread
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from compilation_kamel_3e import KamelProjection
from launcher import Environment, create_handler


MISSION = {'year_suggestion': 3, 'fiction': 'Texte brut de contrôle'}
PLAN = {
    'format': 'ekole.compilation-mission/1',
    'version_plan': 'a' * 64,
    'mission': {'id': 'essai', 'version': '1.0.0', 'titre': 'Mission de test',
                'mise_en_situation': 'Situation préparée pour la revue'},
    'roles': {'coordinateur': 'Coordination', 'observateur': 'Observation'},
    'canaux': {'kamel': {'statut': 'pour_revue', 'nombre_cartes': 1}},
    'etapes': [{'id': 'etudier', 'role': 'coordinateur', 'consigne': 'Comparer les options.',
                'precedents': []}],
}
CARDS = {
    'mission_ref': 'essai', 'mission_version': '1.0.0', 'title': 'Mission de test',
    'distribution': 'teacher_review_only',
    'cards': [{'card_ref': 'essai-etudier', 'task_ref': 'etudier', 'role_code': 'coordinateur',
               'instruction': 'Comparer les options.', 'depends_on_design_only': []}],
}
HTML = '<html><head><style>body{color:#111}</style></head><body>Document</body></html>'
ROUTE = '/api/akor/cartes.html?mission=essai'


class KamelProjectionTests(unittest.TestCase):
    def setUp(self):
        self.projection = KamelProjection.__new__(KamelProjection)
        self.projection.project_cards = Mock(return_value=deepcopy(CARDS))
        self.projection.render_cards = Mock(return_value=HTML)

    def test_fiches_use_only_the_prepared_situation_and_role_names(self):
        for view in ('scenario', 'roles'):
            for monochrome in (True, False):
                with self.subTest(view=view, monochrome=monochrome):
                    response = self.projection.project(MISSION, PLAN, view=view, monochrome=monochrome)
                    self.projection.render_cards.assert_called_with(
                        CARDS, monochrome=monochrome, view=view,
                        situation=PLAN['mission']['mise_en_situation'], roles=PLAN['roles'],
                    )
                    self.assertEqual(response['html'], HTML)
                    self.assertEqual(response['manifest']['format'], 'ekole.kamel-sources/1')
                    self.assertEqual(response['manifest']['version_plan'], PLAN['version_plan'])

    def test_standard_cards_keep_the_legacy_renderer_call_and_letter_override(self):
        response = self.projection.project(MISSION, PLAN)
        self.projection.render_cards.assert_called_once_with(CARDS, monochrome=True)
        self.assertIn('@page{size:letter}', response['html'])
        response = self.projection.project(MISSION, PLAN, monochrome=False)
        self.projection.render_cards.assert_called_with(CARDS, monochrome=False)
        self.assertIn('@page{size:letter}', response['html'])

    def test_fiches_do_not_bypass_eligibility_or_exact_projection_checks(self):
        blocked = deepcopy(PLAN)
        blocked['canaux']['kamel']['statut'] = 'bloque'
        divergent = deepcopy(PLAN)
        divergent['etapes'][0]['consigne'] = 'Consigne qui diverge du projecteur.'
        for plan in (blocked, divergent):
            with self.subTest(plan=plan), self.assertRaises(ValueError):
                self.projection.project(MISSION, plan, view='roles')
        self.projection.render_cards.assert_not_called()


class KamelTeacherRoutesTests(unittest.TestCase):
    def setUp(self):
        self.env = Environment(None, False)
        self.env.mission_compilation = Mock(inputs=Mock(return_value=(MISSION, PLAN)))
        self.env.kamel = Mock(project=Mock(return_value={
            'html': HTML, 'cards': CARDS, 'manifest': {'format': 'ekole.kamel-sources/1'},
        }))
        self.env.activity = SimpleNamespace(id='essai', store=object())
        material = {'roles': {'coordinateur': {'etapes': {'etudier': {'contribution': 'Préparer les cartes.'}}}}}
        self.env.materiel = Mock(projection_mission=Mock(return_value=material))
        self.teacher = self.start(teacher=True)
        self.student = self.start(teacher=False)

    def start(self, *, teacher):
        server = ThreadingHTTPServer(('127.0.0.1', 0), create_handler(self.env, teacher))
        self.addCleanup(server.server_close)
        thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.01}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(server.shutdown)
        return server

    def fetch(self, route, *, server=None, authenticated=True):
        connection = HTTPConnection('127.0.0.1', (server or self.teacher).server_port, timeout=3)
        headers = {'Cookie': 'EkoleTeacher=' + self.env.key} if authenticated else {}
        try:
            connection.request('GET', route, headers=headers)
            with connection.getresponse() as response:
                return response.status, response.headers, response.read().decode('utf-8')
        finally:
            connection.close()

    def test_routes_remain_teacher_only(self):
        self.assertEqual(self.fetch(ROUTE + '&vue=roles', authenticated=False)[0], 401)
        self.assertEqual(self.fetch(ROUTE + '&vue=scenario', server=self.student)[0], 404)
        self.env.kamel.project.assert_not_called()

    def test_html_views_use_print_csp_and_leave_material_to_standard_cards(self):
        for view in ('scenario', 'roles'):
            with self.subTest(view=view):
                status, headers, html = self.fetch(ROUTE + '&vue=' + view)
                self.assertEqual(status, 200)
                self.assertIn("style-src 'sha256-", headers['Content-Security-Policy'])
                self.assertEqual(html, HTML)
                self.env.kamel.project.assert_called_with(MISSION, PLAN, view=view, monochrome=True)
        self.env.materiel.projection_mission.assert_not_called()

        status, _, html = self.fetch(ROUTE)
        self.assertEqual(status, 200)
        self.assertIn('Matériel par rôle', html)
        self.env.kamel.project.assert_called_with(MISSION, PLAN, view='cards', monochrome=True)
        self.env.materiel.projection_mission.assert_called_once()

    def test_explicit_print_mode_applies_to_all_html_views(self):
        for view, query in (('cards', ''), ('scenario', '&vue=scenario'), ('roles', '&vue=roles')):
            for color, monochrome in (('noir-blanc', True), ('couleur', False)):
                with self.subTest(view=view, color=color):
                    self.assertEqual(self.fetch(ROUTE + query + '&couleur=' + color)[0], 200)
                    self.env.kamel.project.assert_called_with(MISSION, PLAN, view=view, monochrome=monochrome)

    def test_invalid_html_options_are_rejected_before_compilation(self):
        for query in ('&vue=', '&vue=autre', '&vue=scenario&vue=roles',
                      '&couleur=', '&couleur=autre', '&couleur=noir-blanc&couleur=couleur'):
            with self.subTest(query=query):
                self.assertEqual(self.fetch(ROUTE + query)[0], 400)
        self.env.mission_compilation.inputs.assert_not_called()

    def test_manifest_stays_in_its_existing_format(self):
        status, headers, body = self.fetch('/api/akor/cartes-manifeste.json?mission=essai')
        self.assertEqual(status, 200)
        self.assertIn('application/json', headers['Content-Type'])
        self.assertEqual(json.loads(body), {'format': 'ekole.kamel-sources/1'})
        self.env.kamel.project.assert_called_once_with(MISSION, PLAN, view='cards', monochrome=True)
