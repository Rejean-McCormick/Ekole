"""Private preparation of the annual Grade 3 missions with Kompose and Akor."""
from __future__ import annotations

import sys

from missions_demo import VALID_ID, _json, _source


class AkorMissions:
    def __init__(self, engine_root, courses):
        kontexte, kompose = _source(engine_root)
        akor = engine_root.resolve().parent / 'Akor'
        roots = (akor / 'src', akor / 'Akor' / 'src')
        akor_src = next((path for path in roots if (path / 'akor/education_review.py').is_file()), None)
        if akor_src is None:
            raise ValueError('Bibliothèque de revue Akor introuvable.')
        for root in (akor_src, kompose / 'src'):
            if str(root) not in sys.path:
                sys.path.insert(0, str(root))
        from akor.education_review import review_education_plan
        from kompose.education_plan import compile_education_plan, propose_resource_candidates

        self.compile_plan = compile_education_plan
        self.review_plan = review_education_plan
        self.propose_resources = propose_resource_candidates
        self.courses = courses
        self.course_titles = {cid: row['titre'] for cid, row in courses.items()}
        self.catalog = _json(kontexte, 'data/elastic-catalog.json')
        self.definitions = {}
        for path in sorted((kontexte / 'data/missions').glob('*.json')):
            if not VALID_ID.fullmatch(path.stem):
                continue
            mission = _json(kontexte, f'data/missions/{path.name}')
            if mission.get('year_suggestion') != 3:
                continue
            if mission.get('id') != path.stem:
                raise ValueError('Identifiant de mission Kontexte divergent.')
            roles = []
            for role_id in mission['roles']:
                if not VALID_ID.fullmatch(role_id):
                    raise ValueError('Identifiant de rôle Kontexte invalide.')
                role = _json(kontexte, f'data/roles/{role_id}.json')
                if role.get('id') != role_id:
                    raise ValueError('Identifiant de rôle Kontexte divergent.')
                roles.append(role)
            self.compile_plan(mission, roles, self.catalog)
            self.definitions[path.stem] = mission, roles
        if not self.definitions:
            raise ValueError('Aucune mission de 3e année disponible pour Akor.')

    def listing(self):
        return [{'id': mission['id'], 'titre': mission['title']['fr-CA']}
                for mission, _ in self.definitions.values()]

    def prepare(self, mission_id, course_id=None):
        mission, roles = self.definitions[mission_id]
        course = self.courses[course_id] if course_id is not None else None
        plan = self.compile_plan(mission, roles, self.catalog, target_course_id=course_id)
        review = self.review_plan(plan, course)
        return {
            'format': 'ekole.akor-preparation/1',
            'mission': {'id': mission_id, 'titre': plan['title'], 'version': plan['source_version'],
                        'mise_en_situation': plan['fiction']},
            'cours': self.course_titles.get(course_id),
            'roles': {role['id']: role['name']['fr-CA'] for role in roles},
            'etapes': [{
                'id': step['id'], 'role': step['role'], 'consigne': step['instruction'],
                'precedents': step['depends_on'],
                'cours': [{'id': cid, 'titre': self.course_titles.get(cid)} for cid in step['curriculum_ids']],
            } for step in plan['steps']],
            'revue': review,
            'ressources_proposees': self.propose_resources(plan, course_titles=self.course_titles),
        }
