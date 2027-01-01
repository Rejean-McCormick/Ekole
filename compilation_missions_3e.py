"""Preparation and channel diagnostics for the Grade 3 mission catalogue."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
import hashlib
import json
from pathlib import Path
from string import Formatter
import sys
from urllib.parse import urlencode

from missions_demo import VALID_ID, _source


PROFILE = 'PRF-22'
DESIGN_FORMAT = 'ekole.situation-orchestrable.design/0.3'
PLAN_FORMAT = 'ekole.compilation-mission/1'
ACTIVITY_CONTRACT = {'id': 'ekole.activity', 'version': '1'}


def _digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def _document(root, relative):
    path = root / relative
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f'Source locale inaccessible : {relative}')
    if path.stat().st_size > 2_000_000:
        raise ValueError(f'Source locale trop volumineuse : {relative}')
    raw = path.read_bytes()
    data = json.loads(raw.decode('utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError(f'Objet JSON attendu : {relative}')
    return data, _digest(raw)


def _issue(code, message, *, step_id=None, reference=None):
    result = {'code': code, 'message': message}
    if step_id is not None:
        result['etape'] = step_id
    if reference is not None:
        result['reference'] = reference
    return result


class MissionCompilation:
    """Compile one snapshot of the already scoped Akor/Kontexte catalogue."""

    def __init__(self, engine_root, content_root, akor):
        self.akor = akor
        self.content = Path(content_root)
        self.engine = Path(engine_root)
        self.kontexte, _ = _source(self.engine)
        kontexte_src = str(self.kontexte / 'src')
        if kontexte_src not in sys.path:
            sys.path.insert(0, kontexte_src)
        from kontexte.kidaxion_cards import project_cards

        self.project_cards = project_cards
        self.missions = {}
        self.mission_digests = {}
        for mid, (declared, _) in akor.definitions.items():
            if not VALID_ID.fullmatch(mid):
                raise ValueError('Identifiant de mission de 3e année invalide.')
            mission, digest = _document(self.kontexte, f'data/missions/{mid}.json')
            if mission != declared or mission.get('year_suggestion') != 3:
                raise ValueError(f'Mission divergente dans le catalogue Akor : {mid}')
            self.missions[mid] = mission
            self.mission_digests[mid] = digest
        self.sources = self.content / 'sources-compilation'
        self.source_issues = []
        self.activities = self._load_activities()
        self.designs = self._load_designs()
        self.plans = {mid: self._compile(mid) for mid in self.missions}
        self.pistes = self._learning_paths()

    def _learning_paths(self):
        """Adaptations proposées. Les séances ne changent pas le contrat Kristal ni les cartes."""
        name = 'integrations/passerelles-missions.json'
        if not (self.content / name).is_file():
            return {}
        links, _ = _document(self.content, name)
        guide, _ = _document(self.content, 'integrations/spek-eleve.json')
        sessions = {(cid, session['id']): session for cid, rows in guide['seances'].items() for session in rows}
        result = {}
        for mid, items in links.items():
            if mid not in self.plans or not isinstance(items, dict):
                raise ValueError('Mission absente du plan annuel : ' + mid)
            valid = {step['id'] for step in self.plans[mid]['etapes']}
            for sid, entry in items.items():
                if sid not in valid or not isinstance(entry, dict) or set(entry) != {'cours', 'seance', 'consigne', 'critere'}:
                    raise ValueError('Passerelle invalide : ' + mid + '/' + sid)
                if not all(isinstance(v, str) and v.strip() for v in entry.values()):
                    raise ValueError('Passerelle incomplète : ' + mid + '/' + sid)
                cid, session_id = entry['cours'], entry['seance']
                session = sessions.get((cid, session_id))
                if session is None or cid not in self.akor.courses:
                    raise ValueError('Séance inconnue : ' + cid + '/' + session_id)
                url = '/eleve/?' + urlencode({'cours': cid, 'retour': 'annee-3', 'vue': 'seances',
                                              'seance': session_id, 'mission': mid, 'etape': sid})
                result[(mid, sid)] = {**entry, 'titre': session['titre'], 'semaine': session['semaine'],
                                      'objectif': session['objectif'], 'url': url}
        return result

    def _load_activities(self):
        if self.sources.is_dir():
            activity_root = self.sources
            courses = self.sources / 'cours'
            course_path = '{cid}/CONTRAT_PEDAGOGIQUE.json'
        else:
            checkout = self.engine.resolve().parent / 'ekole-quebec'
            activity_root = checkout / 'activites'
            courses = checkout / 'kristals'
            course_path = '{cid}/authoring/CONTRAT_PEDAGOGIQUE.json'

        catalogue, _ = _document(self.content, 'catalogue.json')
        runtime_paths = {entry['bundle'] for entry in catalogue.get('entries', []) if isinstance(entry.get('bundle'), str)}
        activities = {}
        for path in sorted(activity_root.glob('*/canon/domain/activity.json')):
            slug = path.parents[2].name
            if not VALID_ID.fullmatch(slug):
                continue
            try:
                activity, digest = _document(activity_root, f'{slug}/canon/domain/activity.json')
                scenario = activity['scenario']
                mid = scenario['id']
                if mid not in self.missions:
                    continue
                sid = scenario['step']
                cid, objective = activity['course']['id'], activity['course']['objective']
                if cid not in self.akor.courses:
                    raise ValueError('Cours du Kristal absent du parcours de 3e année.')
                contract, course_digest = _document(courses, course_path.format(cid=cid))
                mission = self.missions[mid]
                step = next((row for row in mission['steps'] if row['id'] == sid), None)
                if (mission['version'] != scenario['version'] or self.mission_digests[mid] != scenario['sha256']
                        or not step or cid not in step['curriculum_ids']):
                    raise ValueError('La version de la mission ou son étape ne correspond pas au Kristal.')
                if (contract.get('kristal_id') != cid or contract.get('objectif_id') != objective
                        or course_digest != activity['course']['sha256']):
                    raise ValueError('Le contrat de cours ou son objectif ne correspond pas au Kristal.')
                index, _ = _document(activity_root, f'{slug}/canon/state.index.json')
                entries = [row for row in index['canonical_artifacts']
                           if isinstance(row, dict) and row.get('path') == 'canon/domain/activity.json']
                if index.get('format') != 'kristal.authoring-state-index/2.0.0' or len(entries) != 1:
                    raise ValueError('Index canonique du Kristal d’activité invalide.')
                entry, = entries
                if (entry.get('artifact_id') != f'urn:kristal:{slug}:activity'
                        or entry.get('logical_contract') != ACTIVITY_CONTRACT
                        or activity.get('format') != 'ekole.activity/1' or activity['id'] != slug
                        or activity.get('status') != 'local_demo'
                        or type(activity['revision']) is not int or activity['revision'] < 1):
                    raise ValueError('Index canonique ou contrat logique de l’activité invalide.')
                words = activity['realizations']['fr-CA']
                practice = self._practice(activity, words)
                runtime = self._runtime_link(activity, digest, runtime_paths, words, practice)
                ref = {'artifact_id': entry['artifact_id'], 'logical_contract': entry['logical_contract'],
                       'revision': activity['revision'], 'sha256': digest, 'activite_id': slug,
                       'objectif': objective, 'course_id': cid}
                activities.setdefault((mid, sid), []).append({'kristal': ref, 'pratique': practice, 'activite': runtime})
            except (KeyError, TypeError, ValueError, OSError) as error:
                self.source_issues.append(_issue('kristal_invalide', str(error), reference=slug))
        return activities

    @staticmethod
    def _practice(activity, words):
        if activity.get('model', 'grouping') != 'grouping':
            return None
        case = activity['tasks']['pratique']
        values = {key: case[key] for key in ('invitations', 'per_sheet', 'stock')}
        if (not all(type(value) is int for value in values.values())
                or not 1 <= values['per_sheet'] <= values['invitations'] <= 30):
            raise ValueError('Paramètres de pratique invalides.')
        needed = -(-values['invitations'] // values['per_sheet'])
        if not 0 <= values['stock'] < needed:
            raise ValueError('Stock de feuilles incompatible avec la pratique.')
        text = [words[key] for key in ('title', 'context', 'group', 'compare', 'needed', 'missing')]
        if not all(isinstance(value, str) and value.strip() for value in text):
            raise ValueError('La pratique canonique n’a pas toutes ses consignes.')
        fields = [field for _, field, spec, conversion in Formatter().parse(words['context'])
                  if field is not None and (spec or conversion or field not in values)]
        if fields:
            raise ValueError('Paramètre inconnu dans la consigne canonique.')
        return {'titre': words['title'], 'contexte': words['context'].format(**values),
                'consignes': [words['group'], words['compare']],
                'questions': [words['needed'], words['missing']]}

    def _runtime_link(self, activity, digest, runtime_paths, words, practice):
        aid = activity['id']
        candidates = sorted(path for path in runtime_paths
                            if (Path(path).parent.name, Path(path).name) == (aid, 'activite-privee.json'))
        if len(candidates) != 1:
            return None
        bundle, _ = _document(self.content, candidates[0])
        cid = activity['course']['id']
        if (bundle.get('format') != 'ekole.local-activity-bundle/1'
                or bundle.get('id') != aid or bundle.get('course') != cid
                or bundle.get('revision') != activity['revision'] or bundle.get('source') != digest):
            return None
        if practice and bundle.get('views', {}).get('fr-CA', {}).get('cases', {}).get('pratique') != practice['contexte']:
            return None
        query = urlencode({'cours': cid, 'retour': 'annee-3', 'vue': 'activite', 'activite': aid})
        return {'id': aid, 'titre': words['title'], 'url': '/eleve/?' + query}

    def _load_designs(self):
        if self.sources.is_dir():
            root = self.sources / 'prf22'
            paths = sorted(root.glob('*.design.json'))
        else:
            root = self.engine / 'outils/compositeur_prf22_v0_3/examples'
            paths = list(root.glob('exemple-prf22-v03.design.json'))
        app = str(self.engine / 'outils/compositeur_prf22_v0_3/app')
        if paths and app not in sys.path:
            sys.path.insert(0, app)

        designs = {}
        for path in paths:
            try:
                from prf22_validator import validate_document

                design, digest = _document(root, path.name)
                errors, _ = validate_document(design)
                if errors:
                    raise ValueError(errors[0])
                ref = design['context']['source_situation']
                mid = next((mid for mid in self.missions if ref['resource_id'] == f'mission:{mid}'
                            and ref['owner'] == 'Kontexte'), None)
                if mid is None:
                    continue
                references = [ref, *design['context']['culture_refs'],
                              *(row['reference'] for row in design['learning']['objectives']),
                              *(row['exercise_ref'] for row in design['activities'])]
                candidate = {'id': design['id'], 'format': design['format'], 'statut': design['status'],
                             'sha256': digest, 'references_non_resolues': sum(
                                 item['pin_status'] == 'unresolved' for item in references),
                             'validation': 'contrat_prf22_v03'}
                designs.setdefault(mid, []).append(candidate)
            except (ImportError, KeyError, TypeError, ValueError, OSError) as error:
                self.source_issues.append(_issue('prf22_invalide', str(error), reference=path.name))
        return designs

    def _compile(self, mission_id):
        prepared = self.akor.prepare(mission_id)
        mission = self.missions[mission_id]
        source_steps = {step['id']: step for step in mission['steps']}
        issues = []
        stages = []
        for step in prepared['etapes']:
            sid = step['id']
            matches = self.activities.get((mission_id, sid), [])
            activity = matches[0] if len(matches) == 1 else {'kristal': None, 'pratique': None, 'activite': None}
            if len(matches) > 1:
                issues.append(_issue('kristal_ambigu', 'Plusieurs activités canoniques correspondent à cette étape.', step_id=sid))
            elif not matches and source_steps[sid]['validation'] != 'logistical_only':
                issues.append(_issue('kristal_non_documente', 'Aucune activité canonique vérifiée pour cette étape.', step_id=sid))
            elif matches and activity['activite'] is None:
                issues.append(_issue('activite_locale_indisponible', 'La projection Inkuisite de ce Kristal est absente ou divergente.', step_id=sid))
            for course in step['cours']:
                if course['id'] not in self.akor.courses:
                    issues.append(_issue('cours_hors_pack', 'Référence de cours absente du paquet de 3e année.',
                                         step_id=sid, reference=course['id']))
            stages.append({**step, 'type_action': source_steps[sid]['kind'], **activity})

        designs = self.designs.get(mission_id, [])
        if not designs:
            issues.append(_issue('prf22_absent', 'Aucun dossier de conception PRF-22 vérifié et relié à cette mission.'))
        elif any(design['references_non_resolues'] for design in designs):
            issues.append(_issue('prf22_references_non_resolues', 'Les références du dossier PRF-22 restent en revue.'))

        try:
            cards = self.project_cards(mission)
        except (ValueError, KeyError, TypeError) as error:
            kamel = {'statut': 'bloque', 'motif': str(error), 'nombre_cartes': 0}
            issues.append(_issue('kamel_projection_bloquee', str(error)))
        else:
            kamel = {'statut': 'pour_revue', 'motif': None, 'nombre_cartes': len(cards['cards'])}

        result = {'format': PLAN_FORMAT, 'profil_arketype': PROFILE, 'statut': 'preparation_enseignant',
                  'mission': prepared['mission'], 'source_kontexte_sha256': self.mission_digests[mission_id],
                  'roles': prepared['roles'], 'etapes': stages, 'prf22': designs,
                  'canaux': {'akor': {'statut': 'pour_revue', 'motif': None}, 'kamel': kamel},
                  'ecarts': issues}
        result['version_plan'] = _digest(json.dumps(result, ensure_ascii=False, sort_keys=True,
                                                     separators=(',', ':')).encode('utf-8'))
        return result

    def inputs(self, mission_id, course_id=None):
        if course_id is not None and course_id not in self.akor.courses:
            raise KeyError(course_id)
        return deepcopy(self.missions[mission_id]), deepcopy(self.plans[mission_id])

    def prepare(self, mission_id, course_id=None):
        existing = self.akor.prepare(mission_id, course_id)
        plan = deepcopy(self.plans[mission_id])
        for step in plan['etapes']:
            piste = self.pistes.get((mission_id, step['id']))
            if piste:
                step['piste'] = deepcopy(piste)
        return {**existing, 'etapes': plan['etapes'], 'compilation': plan}

    def report(self):
        summary = []
        counts = Counter(issue['code'] for issue in self.source_issues)
        for plan in self.plans.values():
            counts.update(issue['code'] for issue in plan['ecarts'])
            summary.append({key: plan[key] for key in ('mission', 'version_plan', 'canaux', 'ecarts', 'prf22')})
        stages = [step for plan in self.plans.values() for step in plan['etapes']]
        kamel = sum(plan['canaux']['kamel']['statut'] == 'pour_revue' for plan in self.plans.values())
        return deepcopy({'format': 'ekole.compilation-missions/1', 'profil_arketype': PROFILE,
                         'statut': 'preparation_enseignant', 'missions': summary,
                         'totaux': {'missions': len(summary), 'etapes': len(stages), 'kamel_pour_revue': kamel,
                                    'kamel_bloque': len(summary) - kamel,
                                    'kristals_eligibles': sum(len(items) for items in self.activities.values()),
                                    'etapes_avec_kristal': sum(step['kristal'] is not None for step in stages)},
                         'ecarts_par_type': dict(sorted(counts.items())), 'ecarts_sources': self.source_issues})

    def learner(self, mission_id):
        plan = self.plans[mission_id]
        steps = [{key: step[key] for key in ('id', 'role', 'consigne', 'precedents', 'pratique', 'activite')}
                 for step in plan['etapes']]
        for step in steps:
            piste = self.pistes.get((mission_id, step['id']))
            if piste:
                step['piste'] = {k: v for k, v in piste.items() if k != 'critere'}
        return deepcopy({'format': 'ekole.akor-apercu-eleve/1', 'mode': 'fiction_local_only',
                         'mission': plan['mission'], 'roles': plan['roles'],
                         'etapes': steps, 'version_plan': plan['version_plan']})
