"""Rend les documents Kamel de revue à partir d'une préparation de 3e année."""
from __future__ import annotations

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import re

from missions_demo import _source


_HASH = re.compile(r'(?:sha256:)?[0-9a-f]{64}\Z')


def _owner_module(name, path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Module propriétaire indisponible ({name}).')
    spec = spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ValueError(f'Module propriétaire illisible ({name}).')
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _kristal_reference(source):
    if source is None:
        return None
    contract = source['logical_contract']
    return {
        'artifact_id': source['artifact_id'],
        'logical_contract': {'id': contract['id'], 'version': contract['version']},
        'revision': source['revision'],
        'sha256': source['sha256'],
        'activite_id': source['activite_id'],
        'objectif': source['objectif'],
        'course_id': source['course_id'],
    }


class KamelProjection:
    def __init__(self, engine_root):
        engine_root = Path(engine_root).resolve()
        kontexte, _ = _source(engine_root)
        self.project_cards = _owner_module(
            'ekole_kontexte_cards_3e', kontexte / 'src/kontexte/kidaxion_cards.py'
        ).project_cards
        candidates = (
            engine_root.parent / 'Kamel',
            engine_root.parent / 'Kamel/Kamel',
            engine_root.parent.parent / 'Kamel/Kamel',
        )
        renderer = next((root / 'tools/ekole/print_mission_cards.py' for root in candidates
                         if (root / 'tools/ekole/print_mission_cards.py').is_file()), None)
        if renderer is None:
            raise ValueError('Moteur de rendu Kamel indisponible.')
        self.render_cards = _owner_module('ekole_kamel_print_3e', renderer).render

    def project(self, mission, plan, *, view='cards', monochrome: bool = True):
        if view not in ('cards', 'scenario', 'roles'):
            raise ValueError('Vue d’impression Kamel inconnue.')
        if mission.get('year_suggestion') != 3:
            raise ValueError('Mission hors du parcours de 3e année.')
        version = plan.get('version_plan')
        if (plan.get('format') != 'ekole.compilation-mission/1'
                or not isinstance(version, str) or not _HASH.fullmatch(version)):
            raise ValueError('Version de préparation commune invalide.')

        cards = self.project_cards(mission)
        paper = plan['canaux']['kamel']
        if paper['statut'] != 'pour_revue':
            raise ValueError('La préparation commune indique que les cartes sont bloquées.')
        scope = plan['mission']
        if (scope['id'], scope['version'], scope['titre']) != (
                cards['mission_ref'], cards['mission_version'], cards['title']):
            raise ValueError('La mission et sa préparation commune diffèrent.')
        if not len(plan['etapes']) == len(cards['cards']) == paper['nombre_cartes']:
            raise ValueError('Le nombre de cartes diffère de la préparation commune.')

        mapping = []
        for step, card in zip(plan['etapes'], cards['cards'], strict=True):
            if (step['id'], step['role'], step['consigne'], step['precedents']) != (
                    card['task_ref'], card['role_code'], card['instruction'], card['depends_on_design_only']):
                raise ValueError(f'La carte {card["card_ref"]} diffère de la préparation commune.')
            kristal = _kristal_reference(step.get('kristal'))
            practice = step.get('pratique')
            if practice is not None:
                if kristal is None:
                    raise ValueError('Pratique sans activité Kristal résolue.')
                card['instruction'] = '\n'.join((
                    practice['titre'], practice['contexte'], *practice['consignes'], *practice['questions'],
                    'Écris tes réponses et montre ta démarche sur une feuille.',
                ))
            mapping.append({'card_ref': card['card_ref'], 'task_ref': card['task_ref'], 'kristal': kristal})

        # Le contrat Kidaxion reste intact. Le manifeste est réservé à la revue.
        manifest = {
            'format': 'ekole.kamel-sources/1',
            'mission': {'id': scope['id'], 'version': scope['version']},
            'version_plan': version,
            'distribution': cards['distribution'],
            'cartes': mapping,
        }
        if view == 'cards':
            html = self.render_cards(cards, monochrome=monochrome)
            # La règle Lettre remplace le format A4 à l'impression au Québec.
            print_style = '<style>.instruction{white-space:pre-line}@page{size:letter}</style>'
            html = html.replace('</head>', print_style + '</head>', 1)
        else:
            html = self.render_cards(cards, monochrome=monochrome, view=view,
                                     situation=scope.get('mise_en_situation'), roles=plan['roles'])
        return {'cards': cards, 'manifest': manifest, 'html': html}
