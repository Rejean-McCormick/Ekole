"""Inventaire local et fiches de préparation du parcours annuel de 3e année."""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import sys


PROFILS = {'classe': 'Classe de démonstration', 'domicile': 'Domicile de démonstration',
           'hopital': 'Milieu hospitalier de démonstration'}
CANAUX = ('ecrit', 'oral')
NIVEAUX = {'requis', 'optionnel', 'a_preciser'}
PORTEES = {'eleve', 'role', 'equipe', 'classe', 'a_preciser'}
TABLE = 'ekole_materiel_3e'


class ConflitMateriel(ValueError):
    """Une autre opération a changé l'inventaire ou la préparation."""


def _read(path):
    value = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError('Document de matériel invalide.')
    return value


def _fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() <= set(required) | set(optional):
        raise ValueError('Données de préparation invalides.')


def _integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError('Nombre hors des limites prévues.')
    return value


def _short_text(value, *, allow_empty=False):
    if (not isinstance(value, str) or len(value) > 80 or any(ord(c) < 32 for c in value)
            or (not allow_empty and not value.strip())):
        raise ValueError('Indique un libellé de 80 caractères ou moins.')
    return value.strip()


def _get(db, key):
    if db is None or not db.execute('SELECT 1 FROM sqlite_master WHERE type=? AND name=?',
                                    ('table', TABLE)).fetchone():
        return 0, None
    row = db.execute('SELECT revision, contenu FROM ekole_materiel_3e WHERE cle=?', (key,)).fetchone()
    return (row[0], json.loads(row[1])) if row else (0, None)


def _begin(db):
    db.execute('BEGIN IMMEDIATE')
    db.execute('CREATE TABLE IF NOT EXISTS ekole_materiel_3e '
               '(cle TEXT PRIMARY KEY, revision INTEGER NOT NULL, contenu TEXT NOT NULL)')


def _save(db, key, revision, value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True)
    db.execute('INSERT INTO ekole_materiel_3e (cle, revision, contenu) VALUES (?, ?, ?) '
               'ON CONFLICT (cle) DO UPDATE SET revision=excluded.revision, contenu=excluded.contenu',
               (key, revision, payload))


class Materiel3e:
    def __init__(self, content_root, compilation):
        if compilation is None:
            raise ValueError('Le catalogue annuel de missions 3e est requis.')
        self.compilation = compilation
        content = Path(content_root)
        catalogue = _read(content / 'materiel/catalogue.json')
        data = _read(content / 'materiel/besoins.json')
        self.version_catalogue = catalogue.get('version')
        self.articles = catalogue.get('articles')
        if (catalogue.get('format') != 'ekole.catalogue-materiel/1' or not self.version_catalogue
                or not isinstance(self.articles, dict) or not self.articles
                or data.get('format') != 'ekole.besoins-materiel/1'
                or data.get('catalogue_version') != self.version_catalogue):
            raise ValueError('Le catalogue et les besoins 3e doivent correspondre.')
        for article in self.articles.values():
            if not all(isinstance(article.get(key), str) and article[key]
                       for key in ('titre', 'categorie', 'unite')):
                raise ValueError('Une fiche du catalogue de matériel est incomplète.')

        self.seances = data['seances']
        self.missions = data['missions']
        guide = _read(content / 'integrations/seances-enseignant.json')
        self.guide = {session['activite']: {**session, 'cours': cid}
                      for cid, sessions in guide['seances'].items() for session in sessions}
        if self.seances.keys() != self.guide.keys() or self.missions.keys() != compilation.plans.keys():
            raise ValueError('Le matériel doit couvrir les séances et missions du parcours de 3e année.')
        for session in self.seances.values():
            self._validate_needs(session['besoins'])
        for mid, mission in self.missions.items():
            stages = self.compilation.plans[mid]['etapes']
            if mission['etapes'].keys() != {step['id'] for step in stages}:
                raise ValueError('Le matériel ne correspond pas aux étapes de la mission.')
            for step in stages:
                entry = mission['etapes'][step['id']]
                if entry['role'] != step['role']:
                    raise ValueError('Le besoin de matériel ne correspond pas au rôle de l’étape.')
                self._validate_needs(entry['besoins'])

        kompose = str(Path(__file__).resolve().parent.parent / 'Kompose/src')
        if kompose not in sys.path:
            sys.path.insert(0, kompose)
        from kompose.materiel_scolaire import AllocationMateriel
        self.allocator = AllocationMateriel

    def _validate_needs(self, needs):
        if not isinstance(needs, list):
            raise ValueError('Liste de matériel invalide.')
        for need in needs:
            if (need.get('niveau') not in NIVEAUX or need.get('portee') not in PORTEES
                    or not isinstance(need.get('texte'), str) or not need['texte'].strip()
                    or not isinstance(need.get('options'), list)):
                raise ValueError('Besoin de matériel invalide.')
            for option in need['options']:
                if not isinstance(option, list) or not option:
                    raise ValueError('Alternative de matériel invalide.')
                for item in option:
                    if item.get('article') not in self.articles or 'quantite' not in item:
                        raise ValueError('Article de matériel inconnu.')
                    if item['quantite'] is not None:
                        _integer(item['quantite'], 1, 10000)

    def _profiles_by_default(self):
        return {key: {'titre': title, 'salle': '', 'creneau': '',
                      'stock': {aid: None for aid in self.articles}, 'canaux': []}
                for key, title in PROFILS.items()}

    def _profiles(self, profiles):
        _fields(profiles, PROFILS)
        result = {}
        for contexte, profile in profiles.items():
            _fields(profile, ('titre', 'stock', 'canaux'), ('salle', 'creneau'))
            stock = profile['stock']
            if not isinstance(stock, dict) or not stock.keys() <= self.articles.keys():
                raise ValueError('Article de matériel inconnu dans l’inventaire.')
            canaux = profile['canaux']
            if (not isinstance(canaux, list) or len(canaux) > len(CANAUX)
                    or any(c not in CANAUX for c in canaux) or len(canaux) != len(set(canaux))):
                raise ValueError('Moyen d’échange invalide.')
            result[contexte] = {'titre': _short_text(profile['titre']),
                                'salle': _short_text(profile.get('salle', ''), allow_empty=True),
                                'creneau': _short_text(profile.get('creneau', ''), allow_empty=True),
                                'stock': {aid: _integer(stock[aid], 0, 10000) if stock.get(aid) is not None
                                          else None for aid in self.articles},
                                'canaux': sorted(canaux)}
        return result

    def _inventory(self, db):
        revision, value = _get(db, 'inventaire')
        if value is None:
            return revision, self._profiles_by_default()
        # Une mise à jour du catalogue peut ajouter ou retirer des références.
        profiles = deepcopy(value['profils'])
        for profile in profiles.values():
            profile['stock'] = {aid: number for aid, number in profile['stock'].items() if aid in self.articles}
        return revision, self._profiles(profiles)

    def _inventory_result(self, revision, profiles):
        return {'format': 'ekole.inventaire-materiel/1', 'version_catalogue': self.version_catalogue,
                'articles': deepcopy(self.articles), 'revision': revision, 'profils': profiles}

    def inventaire(self, store=None):
        if store is None:
            return self._inventory_result(*self._inventory(None))
        with store.connect() as db:
            return self._inventory_result(*self._inventory(db))

    def sauvegarder(self, store, payload):
        _fields(payload, ('revision', 'profils'))
        expected = _integer(payload['revision'], 0, 2**63-2)
        profiles = self._profiles(payload['profils'])
        with store.connect() as db:
            _begin(db)
            revision, _ = self._inventory(db)
            if revision != expected:
                raise ConflitMateriel('L’inventaire a changé. Recharge la fiche.')
            _save(db, 'inventaire', revision + 1, {'profils': profiles})
        return self._inventory_result(revision + 1, profiles)

    def couverture(self):
        return {'seances': len(self.seances), 'missions': len(self.missions),
                'etapes': sum(len(mission['etapes']) for mission in self.missions.values()),
                'articles': len(self.articles)}

    @staticmethod
    def _effectif(eleves, equipes):
        return {'eleves': _integer(eleves, 1, 200), 'equipes': _integer(equipes, 1, eleves)}

    def _param_seance(self, payload, previous):
        _fields(payload, (), ('contexte', 'eleves', 'equipes'))
        values = {**previous, **payload}
        if not isinstance(values['contexte'], str) or values['contexte'] not in PROFILS:
            raise ValueError('Lieu de séance inconnu.')
        return {'contexte': values['contexte'], **self._effectif(values['eleves'], values['equipes'])}

    def _param_mission(self, payload, previous, roles):
        _fields(payload, (), ('affectations', 'eleves', 'equipes'))
        values = {**previous, **payload}
        affectations = values['affectations']
        _fields(affectations, roles)
        if any(not isinstance(value, str) or value not in PROFILS for value in affectations.values()):
            raise ValueError('Lieu d’un rôle inconnu.')
        return {'affectations': affectations, **self._effectif(values['eleves'], values['equipes'])}

    def _default(self, kind, identifier):
        if kind == 'seance':
            self.seances[identifier]
            return {'contexte': 'classe', 'eleves': 1, 'equipes': 1}
        roles = self.compilation.plans[identifier]['roles']
        return {'affectations': dict.fromkeys(roles, 'classe'), 'eleves': len(roles), 'equipes': 1}

    def _config(self, kind, identifier, payload, previous):
        if kind == 'seance':
            return self._param_seance(payload, previous)
        return self._param_mission(payload, previous, self.compilation.plans[identifier]['roles'])

    @staticmethod
    def _record(besoin, contexte, ronde, values, *, roles=None, etape=None):
        per_student = values['eleves']
        if roles is not None:
            # Chiffrer un besoin individuel par rôle seulement quand la répartition est connue.
            per_student = values['equipes'] if values['eleves'] == roles * values['equipes'] else None
        multiplier = {'eleve': per_student, 'role': values['equipes'], 'equipe': values['equipes'],
                      'classe': 1, 'a_preciser': None}[besoin['portee']]
        return {'besoin': besoin, 'contexte': contexte, 'ronde': ronde, 'etape': etape,
                'multiplicateur': multiplier}

    def _calculate(self, records, profils):
        allocation = self.allocator(self.articles, {key: profile['stock'] for key, profile in profils.items()})
        results = allocation.resolve(records)
        preparation = {'approvisionnement': allocation.approvisionnement(), 'a_confirmer': [], 'reports': [],
                       'optionnels': []}
        for record, row in zip(records, results, strict=True):
            row['multiplicateur'] = record['multiplicateur']
            target = {'a_preciser': 'a_confirmer', 'a_confirmer': 'a_confirmer', 'manquant': 'reports',
                      'optionnel_indisponible': 'optionnels'}.get(row['statut'])
            if target:
                preparation[target].append({'texte': row['texte'], 'contexte': record['contexte'],
                                            'etape': record['etape'], 'motif': row['motif']})
        return results, preparation

    def _session_plan(self, identifier, values, profils):
        besoins = self.seances[identifier]['besoins']
        records = [self._record(need, values['contexte'], 0, values) for need in besoins]
        results, preparation = self._calculate(records, profils)
        session = self.guide[identifier]
        return {'id': identifier, 'titre': session['titre'], 'cours': session['cours'],
                'objectif': session['objectif'], 'critere': session['critere'],
                'besoins': results, 'preparation': preparation}

    @staticmethod
    def _channel(left, right, profils):
        if left == right == 'classe':
            return 'meme_lieu', None
        common = set(profils[left]['canaux']) & set(profils[right]['canaux'])
        picked = next((channel for channel in CANAUX if channel in common), None)
        return ('canal_disponible', picked) if picked else ('a_confirmer', None)

    def _exchanges(self, steps, values, profils):
        exchanges = {}
        by_id = {step['id']: step for step in steps}
        for step in steps:
            receiver = step['role']
            for predecessor in step['precedents']:
                sender = by_id[predecessor]['role']
                if sender == receiver:
                    continue
                state, channel = self._channel(values['affectations'][sender], values['affectations'][receiver], profils)
                exchanges.setdefault(predecessor, []).append(
                    {'role': receiver, 'sens': 'envoyer', 'statut': state, 'canal': channel})
                exchanges.setdefault(step['id'], []).append(
                    {'role': sender, 'sens': 'recevoir', 'statut': state, 'canal': channel})
        return exchanges

    def _mission_plan(self, identifier, values, profils):
        plan = self.compilation.plans[identifier]
        data = self.missions[identifier]['etapes']
        steps = plan['etapes']
        roles = plan['roles']
        by_id = {step['id']: step for step in steps}

        @lru_cache(maxsize=None)
        def phase(sid):
            return max((1 + phase(dep) for dep in by_id[sid]['precedents']), default=0)

        records = [self._record(need, values['affectations'][step['role']], phase(step['id']), values,
                                roles=len(roles), etape=step['id'])
                   for step in steps for need in data[step['id']]['besoins']]
        results, preparation = self._calculate(records, profils)
        per_step = {step['id']: [] for step in steps}
        for record, row in zip(records, results, strict=True):
            per_step[record['etape']].append(row)
        exchanges = self._exchanges(steps, values, profils)
        role_plans = {role: {'titre': name, 'contexte': values['affectations'][role],
                             'echange': {'statut': 'sans_echange', 'canal': None}, 'etapes': {}}
                      for role, name in roles.items()}
        priority = {'sans_echange': 0, 'meme_lieu': 1, 'canal_disponible': 2, 'a_confirmer': 3}
        for step in steps:
            sid, role = step['id'], step['role']
            role_plan = role_plans[role]
            source = data[sid]
            links = exchanges.get(sid, [])
            role_plan['etapes'][sid] = {'besoins': per_step[sid], 'statut': source['statut'],
                                       'contribution': source.get('contribution'),
                                       'transmission': source.get('transmission'), 'echanges': links,
                                       'ronde': phase(sid) + 1}
            if source['statut'] != 'documente' and not per_step[sid]:
                preparation['a_confirmer'].append({'texte': 'Matériel à préciser pour cette étape.',
                                                  'contexte': role_plan['contexte'], 'etape': sid})
            for link in links:
                if priority[link['statut']] > priority[role_plan['echange']['statut']]:
                    role_plan['echange'] = {key: link[key] for key in ('statut', 'canal')}
                if link['statut'] == 'a_confirmer' and link['sens'] == 'recevoir':
                    preparation['reports'].append({
                        'texte': 'Échange à organiser avant de pouvoir observer la collaboration.',
                        'contexte': role_plan['contexte'], 'etape': sid})
        return {'id': identifier, 'titre': plan['mission']['titre'], 'roles': role_plans,
                'preparation': preparation}

    @staticmethod
    def _public_needs(needs):
        output = []
        for need in needs:
            items = []
            if need['statut'] == 'pret':
                for item in need['choix']:
                    factor = need['multiplicateur']
                    count = item['quantite'] // factor if factor and item['quantite'] is not None else None
                    items.append({'titre': item['titre'], 'quantite': count, 'unite': item['unite']})
            output.append({'texte': need['texte'], 'niveau': need['niveau'], 'portee': need['portee'],
                           'statut': need['statut'], 'choix': items})
        return output

    def _public_plan(self, kind, plan, *, selected=True):
        if kind == 'seance':
            return {'besoins': self._public_needs(plan['besoins'])}
        roles = {}
        role_names = {role: row['titre'] for role, row in plan['roles'].items()}
        for role, row in plan['roles'].items():
            stages = {}
            for sid, step in row['etapes'].items():
                instructions = []
                for link in step['echanges'] if selected else ():
                    partner = role_names[link['role']]
                    mode = {'ecrit': ' par écrit', 'oral': ' à l’oral'}.get(link['canal'], '')
                    if link['statut'] == 'a_confirmer':
                        instructions.append(f'Confirme avec ton enseignant comment échanger avec le rôle {partner}.')
                    elif link['sens'] == 'envoyer':
                        instructions.append(f'Transmets ta contribution{mode} au rôle {partner} par le moyen convenu.')
                    else:
                        instructions.append(f'Attends la contribution du rôle {partner} avant de poursuivre.')
                stages[sid] = {'besoins': self._public_needs(step['besoins']),
                               'transmission': ' '.join(dict.fromkeys(instructions)) or None}
            roles[role] = {'etapes': stages}
        return {'roles': roles}

    def _plan(self, kind, identifier, values, profils):
        if kind == 'seance':
            return self._session_plan(identifier, values, profils)
        return self._mission_plan(identifier, values, profils)

    def _result(self, kind, plan, values, revision, inventory_revision, selection, profils):
        return {'format': 'ekole.preparation-materiel/1', 'type': kind, **plan, **values,
                'revision': revision, 'revision_inventaire': inventory_revision, 'retenu': selection is not None,
                'a_retenir': (selection is None or selection['parametres'] != values
                              or selection['revision_inventaire'] != inventory_revision
                              or selection['version_catalogue'] != self.version_catalogue
                              or selection['projection'] != self._public_plan(kind, plan)),
                'lieux': {key: {field: profile[field] for field in ('titre', 'salle', 'creneau')}
                          for key, profile in profils.items()}}

    def _preview(self, db, kind, identifier, changes):
        baseline = self._default(kind, identifier)
        revision, selection = _get(db, f'{kind}:{identifier}')
        values = self._config(kind, identifier, changes, selection['parametres'] if selection else baseline)
        inventory_revision, profils = self._inventory(db)
        plan = self._plan(kind, identifier, values, profils)
        return self._result(kind, plan, values, revision, inventory_revision, selection, profils)

    def _preview_store(self, kind, identifier, store, changes):
        if store is None:
            return self._preview(None, kind, identifier, changes)
        with store.connect() as db:
            db.execute('BEGIN')
            return self._preview(db, kind, identifier, changes)

    def seance(self, activity_id, store=None, *, contexte=None, eleves=None, equipes=None):
        changes = {key: value for key, value in {'contexte': contexte, 'eleves': eleves, 'equipes': equipes}.items()
                   if value is not None}
        return self._preview_store('seance', activity_id, store, changes)

    def mission(self, mission_id, store=None, *, affectations=None, eleves=None, equipes=None):
        changes = {key: value for key, value in {'affectations': affectations, 'eleves': eleves, 'equipes': equipes}.items()
                   if value is not None}
        return self._preview_store('mission', mission_id, store, changes)

    def _retain(self, kind, identifier, store, payload, fields):
        _fields(payload, ('revision', *fields), ('revision_inventaire',))
        expected = _integer(payload['revision'], 0, 2**63-2)
        inventory_expected = payload.get('revision_inventaire')
        if 'revision_inventaire' in payload:
            _integer(inventory_expected, 0, 2**63-2)
        values = self._config(kind, identifier, {key: payload[key] for key in fields}, self._default(kind, identifier))
        key = f'{kind}:{identifier}'
        with store.connect() as db:
            _begin(db)
            revision, _ = _get(db, key)
            inventory_revision, profils = self._inventory(db)
            if revision != expected or (inventory_expected is not None and inventory_revision != inventory_expected):
                raise ConflitMateriel('La préparation ou l’inventaire a changé. Recharge puis vérifie la variante.')
            plan = self._plan(kind, identifier, values, profils)
            selection = {'parametres': values, 'revision_inventaire': inventory_revision,
                         'version_catalogue': self.version_catalogue, 'projection': self._public_plan(kind, plan)}
            _save(db, key, revision + 1, selection)
        return self._result(kind, plan, values, revision + 1, inventory_revision, selection, profils)

    def sauvegarder_seance(self, activity_id, store, payload):
        return self._retain('seance', activity_id, store, payload, ('contexte', 'eleves', 'equipes'))

    def sauvegarder_mission(self, mission_id, store, payload):
        return self._retain('mission', mission_id, store, payload, ('affectations', 'eleves', 'equipes'))

    def _projection(self, kind, identifier, store):
        if store is None:
            return None
        with store.connect() as db:
            _, selection = _get(db, f'{kind}:{identifier}')
        if selection is not None:
            return deepcopy(selection['projection'])
        return None

    def projection_seance(self, activity_id, store=None):
        self.seances[activity_id]
        selected = self._projection('seance', activity_id, store)
        if selected is None:
            return {'retenu': False, 'besoins': self._public_needs(self.seance(activity_id)['besoins'])}
        return {'retenu': True, **selected}

    def projection_mission(self, mission_id, store=None):
        self.missions[mission_id]
        selected = self._projection('mission', mission_id, store)
        if selected is None:
            return {'retenu': False, **self._public_plan('mission', self.mission(mission_id), selected=False)}
        return {'retenu': True, **selected}
