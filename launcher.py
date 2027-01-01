#!/usr/bin/env python3
"""Ekole: serveur local indépendant des curriculums (stdlib Python 3.10+).
Dépôts frères : ./ekole (moteur), ./ekole-quebec et ./ecole-pastorale (contenus).
Le contenu n'est jamais copié ni importé dans le dépôt moteur.
"""
from __future__ import annotations
import argparse
import base64
import hashlib
import http.server
import json
import os
import pathlib
import re
import secrets
import socket
import sqlite3
import sys
import threading
import time
import urllib.parse
import webbrowser
import visuals
import graphe_local
import visuels_themes
import personnages
import publications
import prf22_bridge
from activite_locale import Activity, Catalogue, teacher_attempt
from mondes_v12 import ASSETS as WORLD_ASSETS, ROOT as WORLD_ROOT
import missions_demo  # EKOLE_MISSIONS_INTEGREES_20261024
from akor_missions import AkorMissions
from tandem import load_synthetic_preview, PreviewError

ENGINE = pathlib.Path(__file__).resolve().parent
SAFE_ID = re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
EMPTY_PACK = {
    'format': 'ekole.content-pack/0.1', 'id': 'sans-contenu',
    'nom': 'Moteur Ekole sans corpus',
    'description': 'Déposez un dépôt de contenu à côté du moteur ou fournissez --contenu.',
    'langue': 'fr-CA', 'statut': 'aucun_contenu', 'cours': [], 'parcours': []
}


def load_pack(root: pathlib.Path | None) -> dict:
    if root is None:
        return EMPTY_PACK.copy()
    p = root / 'pack.json'
    if not p.is_file() or p.is_symlink():
        raise ValueError(f'Manifeste absent ou lien symbolique interdit : {p}')
    pack = json.loads(p.read_text(encoding='utf-8-sig'))
    if pack.get('format') != 'ekole.content-pack/0.1':
        raise ValueError('Format de manifeste non reconnu')
    if not isinstance(pack.get('cours'), list) or not isinstance(pack.get('parcours'), list):
        raise ValueError('Cours/parcours doivent être des listes')
    if not isinstance(pack.get('id'), str) or not SAFE_ID.fullmatch(pack['id']):
        raise ValueError('Identifiant de paquet invalide')
    if not isinstance(pack.get('nom'), str):
        raise ValueError('Nom du paquet manquant')
    fallbacks = pack.get('repli_visuels_themes', [])
    if (not isinstance(fallbacks, list)
            or any(not isinstance(theme, str) or not visuels_themes.THEME.fullmatch(theme) for theme in fallbacks)):
        raise ValueError('Thèmes de repli des visuels invalides')
    ids = set()
    for c in pack['cours']:
        cid = c.get('id')
        if not isinstance(cid, str) or not SAFE_ID.fullmatch(cid) or cid in ids:
            raise ValueError(f'Identifiant de cours invalide ou dupliqué : {cid}')
        if c.get('fichier') != f'cours/{cid}.json':
            raise ValueError(f'Chemin de cours non autorisé : {cid}')
        if not isinstance(c.get('titre'), str) or not isinstance(c.get('prerequis', []), list):
            raise ValueError(f'Champs de cours invalides : {cid}')
        cp = root / 'cours' / (cid + '.json')
        if cp.is_symlink() or not cp.is_file() or not cp.resolve().is_relative_to(root.resolve()):
            raise ValueError(f'Fichier de cours manquant ou dangereux : {cid}')
        ids.add(cid)
    for c in pack['cours']:
        if not set(c.get('prerequis', [])).issubset(ids):
            raise ValueError(f'Prérequis inconnus : {c["id"]}')
    paths = set()
    for p in pack['parcours']:
        pid = p.get('id')
        if not isinstance(pid, str) or not SAFE_ID.fullmatch(pid) or pid in paths:
            raise ValueError(f'Parcours invalide : {pid}')
        if not isinstance(p.get('cours_ids'), list) or not set(p['cours_ids']).issubset(ids):
            raise ValueError(f'Références de parcours invalides : {pid}')
        paths.add(pid)
    return pack


def jsonify(value: object) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')


class RequestError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class Environment:
    def __init__(self, content: pathlib.Path | None, edition: bool, port_public: int = 21150, tandem_preview: dict | None = None):
        self.content = content
        self.pack = load_pack(content)
        self.personnages = personnages.load(content, self.pack)
        self.by_id = {c['id']: c for c in self.pack['cours']}
        self.akor = None
        if (self.pack.get('revue_akor') is True and self.pack['id'] == 'ekole-quebec-demo-3e'
                and [p['id'] for p in self.pack['parcours']] == ['annee-3']
                and (content / 'integrations/seances-enseignant.json').is_file()):
            self.akor = AkorMissions(ENGINE, self.by_id)
        self.mission_compilation = None
        self.kamel = None
        if self.akor and self.pack.get('compilation_akor_kamel') is True:
            from compilation_missions_3e import MissionCompilation
            from compilation_kamel_3e import KamelProjection

            self.mission_compilation = MissionCompilation(ENGINE, content, self.akor)
            self.kamel = KamelProjection(ENGINE)
        self.materiel = None
        if self.mission_compilation and self.pack.get('materiel_3e') is True:
            from materiel_3e import Materiel3e

            self.materiel = Materiel3e(content, self.mission_compilation)
        self.edition = edition
        self.port_public = port_public
        self.key = secrets.token_urlsafe(32)
        self.csrf = secrets.token_urlsafe(32)
        self.student_course_cache = {}
        # Projeté seulement dans l'éditeur local; aucune identité/mission distribuée aux enfants.
        self.tandem_preview = tandem_preview
        self.activity = None
        self.activity_catalogue = None

    def activities(self):
        if self.activity_catalogue:
            return self.activity_catalogue.activities
        return {self.activity.id: self.activity} if self.activity else {}

    def find_activity(self, aid=None, *, include_closed=False):
        items = self.activities()
        if aid and self.activity_catalogue and not include_closed:
            theme = self.activity_catalogue.activity_themes.get(aid)
            if theme and theme not in self.activity_catalogue.univers.profile()['choices']:
                return None
            if aid in self.activity_catalogue.learning_sessions:
                cid = items[aid].course
                local = self.activity_catalogue.editorial
                if not self.student_status(cid, local.publication_states() if local else {})[0]:
                    return None
        return items.get(aid) if aid else next(iter(items.values()), None)

    def student_course(self, cid):
        if cid not in self.by_id: return None
        editorial = self.activity_catalogue.editorial if self.activity_catalogue else None
        if editorial:
            state, local = editorial.publication_state(cid)
            if state == 'publie_local_b2':
                return local
            if state != 'jamais_publie_local_b2':
                # A withdrawn or blocked local release must not silently
                # re-expose a historical file through the compatibility path.
                messages = {
                    'retire_local_b2': 'Cette leçon a été retirée de la diffusion locale.',
                    'retenu_local_b2': 'Cette leçon reste réservée à la revue enseignante.',
                }
                return {'id':cid, 'titre':self.by_id[cid]['titre'], 'statut_publication':state,
                        'modules':[], 'message':messages.get(state, 'Cette leçon est indisponible.')}
        return self._pack_student_course(cid)

    def student_status(self, cid, local_states):
        """Availability is a local projection state, not approval or mastery."""
        if cid in local_states:
            state = local_states[cid]
            return state == 'publie_local_b2', state
        try:
            data = self._pack_student_course(cid)
            if not data.get('modules'):
                return False, 'en_preparation'
            if data.get('statut_publication') in ('pilote_non_valide', 'pilote_a_valider'):
                return True, 'pilote_legacy'
            return True, 'publication_fichier_locale'
        except (OSError, ValueError):
            # A malformed file cannot make the rest of the catalogue disappear.
            return False, 'indisponible'

    def student_available(self, cid, local_states):
        return self.student_status(cid, local_states)[0]

    def student_media_allowed(self, cid):
        # Slot/theme authorization is separate from the lesson's body approval,
        # but cannot bypass an explicit owner denial or a withdrawn/blocked B2 release.
        if cid not in self.by_id or not publications.allowed(self.pack) or not publications.allowed(self.by_id[cid]):
            return False
        editorial = self.activity_catalogue.editorial if self.activity_catalogue else None
        if editorial:
            state, _ = editorial.publication_state(cid)
            if state not in ('publie_local_b2', 'jamais_publie_local_b2'):
                return False
        source = self.course_path(cid)
        if source is None:
            return False
        try:
            view = self.content / 'publications' / 'eleve' / (cid + '.json')
            for index, p in enumerate((source, view)):
                if index and not p.exists() and not p.is_symlink():
                    continue
                if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(self.content.resolve()):
                    return False
                doc = json.loads(p.read_text(encoding='utf-8-sig'))
                if not isinstance(doc, dict) or doc.get('id') != cid or not publications.allowed(doc):
                    return False
        except (ValueError, OSError):
            return False
        return True

    def _pack_student_course(self, cid):
        # Pour les paquets à vues séparées, le portail ne lit jamais le dossier expert.
        source = self.content / 'publications' / 'eleve' / (cid + '.json') if self.content else None
        if source and source.is_file() and not source.is_symlink() and source.resolve().is_relative_to(self.content.resolve()):
            data = json.loads(source.read_text(encoding='utf-8-sig'))
            if not isinstance(data,dict) or data.get('id') != cid or not isinstance(data.get('modules'),list): raise ValueError('Publication élève invalide')
            # A derived learner file is not automatically an authorized public release.
            # Owner content packs (e.g. pastoral candidates) explicitly mark drafts
            # as unpublished. Never serve their lesson bodies through the public API.
            if not publications.allowed(data):
                return {'id':cid, 'titre':self.by_id[cid]['titre'],
                        'statut_publication':'en_preparation', 'modules':[],
                        'message':'Cette leçon reste réservée à la revue enseignante.'}
            return data
        # Ancien format de paquet sans vues distinctes: compatibilité pour les écoles
        # qui publient déjà leurs textes comme du contenu public.
        if self.pack.get('politique_publication') != 'vues_separees':
            legacy=self.course_path(cid)
            if not legacy:
                raise ValueError('Cours indisponible')
            data=json.loads(legacy.read_text(encoding='utf-8-sig'))
            if not isinstance(data,dict):
                raise ValueError('Cours invalide')
            if publications.allowed(data):
                return data
        return {'id':cid,'titre':self.by_id[cid]['titre'],'statut_publication':'en_preparation',
                'modules':[], 'message':'Cette leçon est en préparation pour les élèves. Demande une autre activité à ton enseignant.'}

    def course_path(self, cid):
        if cid not in self.by_id or not SAFE_ID.fullmatch(cid) or self.content is None:
            return None
        p = self.content / 'cours' / (cid + '.json')
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(self.content.resolve()):
            return None
        return p


def education_destination(value: str | None = None) -> str:
    """Only deployment-operator configuration; never a URL from the browser."""
    value = value or os.environ.get('EKOLE_ORGO_EDUCATION_URL') or 'http://127.0.0.1:21110/education-session'
    u = urllib.parse.urlsplit(value)
    if (not u.hostname or u.username or u.password or u.query or u.fragment or
        u.path != '/education-session' or any(ord(c) < 33 or ord(c) == 127 for c in value) or
        not (u.scheme == 'https' or (u.scheme == 'http' and u.hostname in ('127.0.0.1', 'localhost', '::1')))):
        raise ValueError('EKOLE_ORGO_EDUCATION_URL invalide')
    _ = u.port  # rejects malformed port
    return value

def create_handler(env: Environment, teacher: bool = False):
    directory = ENGINE / ('enseignant-app' if teacher else 'site')
    shared_assets = {'/facet/ekole-icons.svg': 'image/svg+xml',
                     '/facet/ekole-icons.js': 'text/javascript; charset=utf-8',
                     '/facet/koa-accessibility.mjs': 'text/javascript; charset=utf-8',
                     '/facet/ekole-accessibility.mjs': 'text/javascript; charset=utf-8',
                     '/facet/notions.js': 'text/javascript; charset=utf-8'}

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(directory), **kwargs)

        def end_headers(self):
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Content-Security-Policy', self.spek_policy if hasattr(self, 'spek_policy') else "default-src 'self'; connect-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            super().end_headers()

        def respond(self, status, body=b'', typ='text/plain; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type', typ)
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def spek_html(self, body):
            hashes = ' '.join("'sha256-" + base64.b64encode(hashlib.sha256(script).digest()).decode() + "'"
                              for script in re.findall(rb'<script(?:\s[^>]*)?>(.*?)</script>', body, re.S))
            self.spek_policy = ("default-src 'none'; style-src 'unsafe-inline'; img-src 'self'; base-uri 'none'; "
                                "frame-ancestors 'none'; script-src " + (hashes or "'none'"))
            return self.respond(200, body, 'text/html; charset=utf-8')

        def json(self, status, value):
            return self.respond(status, jsonify(value), 'application/json; charset=utf-8')

        def materiel_store(self):
            activity = env.find_activity()
            return activity.store if activity else None

        def preparation_materiel(self, kind, identifier, store, data=None, retain=False):
            if kind == 'mission':
                prepare, save = env.materiel.mission, env.materiel.sauvegarder_mission
                editable = ('affectations', 'eleves', 'equipes')
            elif kind == 'seance':
                prepare, save = env.materiel.seance, env.materiel.sauvegarder_seance
                editable = ('contexte', 'eleves', 'equipes')
            else:
                raise ValueError('Choisir une mission ou une séance de 3e année.')
            if retain:
                return save(identifier, store, {k: v for k, v in data.items() if k not in ('type', 'id')})
            options = {key: data[key] for key in editable if data is not None and key in data}
            return prepare(identifier, store, **options)

        def get_materiel(self, route, query, editorial):
            store = self.materiel_store()
            identifier = query.get('id', [''])[0]
            try:
                if teacher and route == '/api/materiel/contextes.json':
                    return self.json(200, env.materiel.inventaire(store))
                if teacher and route in ('/api/materiel/preparation.json', '/api/materiel/fiche.html'):
                    kind = query.get('type', [''])[0]
                    plan = self.preparation_materiel(kind, identifier, store)
                    if route.endswith('.json'):
                        return self.json(200, plan)
                    from materiel_impression_3e import fiche_materiel

                    return self.impression_html(fiche_materiel(plan))
                if not teacher and route == '/api/materiel/seance.json':
                    catalogue = env.activity_catalogue
                    if not catalogue or identifier not in catalogue.learning_sessions or not env.find_activity(identifier):
                        raise KeyError(identifier)
                    return self.json(200, env.materiel.projection_seance(identifier, store))
                if not teacher and route == '/api/materiel/mission.json':
                    return self.json(200, env.materiel.projection_mission(query.get('mission', [''])[0], store))
            except KeyError:
                return self.json(404, {'error': 'Activité ou mission de 3e année indisponible.'})
            except (ValueError, TypeError) as exc:
                return self.json(422, {'error': str(exc)})
            except sqlite3.Error:
                return self.json(503, {'error': 'Inventaire local indisponible.'})
            return self.respond(404, b'API inconnue')

        def post_materiel(self, route):
            if not teacher or not self.authed():
                return self.respond(401, b'Session enseignant requise')
            if not env.edition or not secrets.compare_digest(self.headers.get('X-Ekole-CSRF', ''), env.csrf):
                return self.respond(403, b'Edition locale ou jeton requis')
            from materiel_3e import ConflitMateriel

            try:
                data = self.local_json(65536)
                store = self.materiel_store()
                if store is None:
                    return self.json(503, {'error': 'Stockage de la préparation indisponible.'})
                if route == '/api/materiel/contextes.json':
                    return self.json(200, env.materiel.sauvegarder(store, data))
                return self.json(200, self.preparation_materiel(data['type'], data['id'], store, data,
                                                               retain=route == '/api/materiel/retenir.json'))
            except RequestError as exc:
                return self.json(exc.status, {'error': str(exc)})
            except ConflitMateriel as exc:
                return self.json(409, {'error': str(exc)})
            except KeyError:
                return self.json(404, {'error': 'Activité ou mission de 3e année indisponible.'})
            except (ValueError, TypeError) as exc:
                return self.json(422, {'error': str(exc)})
            except sqlite3.Error:
                return self.json(503, {'error': 'Inventaire local indisponible.'})

        def impression_html(self, html):
            body = html.encode('utf-8')
            styles = re.findall(rb'<style>(.*?)</style>', body, re.S)
            hashes = ' '.join("'sha256-" + base64.b64encode(hashlib.sha256(css).digest()).decode()
                              + "'" for css in styles)
            self.spek_policy = ("default-src 'none'; img-src data:; base-uri 'none'; "
                                "form-action 'none'; frame-ancestors 'none'; style-src " + (hashes or "'none'"))
            return self.respond(200, body, 'text/html; charset=utf-8')

        def authed(self):
            cookies = self.headers.get('Cookie', '')
            return any(secrets.compare_digest(chunk.strip().split('=', 1)[1], env.key)
                       for chunk in cookies.split(';') if chunk.strip().startswith('EkoleTeacher='))

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            route = u.path
            editorial = env.activity_catalogue.editorial if env.activity_catalogue else None
            if teacher and route == '/open':
                candidate = urllib.parse.parse_qs(u.query).get('key', [''])[0]
                if not secrets.compare_digest(candidate, env.key):
                    return self.respond(403, b'Lien de session invalide')
                self.send_response(303)
                self.send_header('Location', '/')
                self.send_header('Set-Cookie', f'EkoleTeacher={env.key}; HttpOnly; SameSite=Strict; Path=/')
                self.end_headers()
                return
            if teacher and not self.authed():
                return self.respond(401, b'Espace local protege. Relancer le lanceur et utiliser son lien de session.')
            if env.materiel and route.startswith('/api/materiel/'):
                return self.get_materiel(route, urllib.parse.parse_qs(u.query), editorial)
            if teacher and route in shared_assets:
                try:
                    body = (ENGINE / 'site' / route.lstrip('/')).read_bytes()
                except OSError:
                    return self.respond(404)
                return self.respond(200, body, shared_assets[route])
            if route == '/education-session':
                try:
                    destination = education_destination()
                except ValueError:
                    return self.respond(503, b'Portail de classe non configure')
                self.send_response(303)
                self.send_header('Location', destination)
                self.end_headers()
                return
            univers = env.activity_catalogue.univers if env.activity_catalogue else None
            if univers and route.startswith('/api/univers'):
                try:
                    if route == '/api/univers.json':
                        return self.json(200, univers.listing(teacher))
                    detail = re.fullmatch(r'/api/univers/([a-z0-9-]+)\.json', route)
                    if detail:
                        query = urllib.parse.parse_qs(u.query)
                        return self.json(200, univers.describe(detail[1], query.get('cours', [None])[0], teacher))
                    image = re.fullmatch(r'/api/univers/image/([a-z0-9-]+)/([a-z0-9-]+)', route)
                    if image:
                        mime, body = univers.image(*image.groups())
                        return self.respond(200, body, mime)
                except KeyError:
                    return self.respond(404)
                except sqlite3.Error:
                    return self.json(503, {'error': 'Univers indisponible'})
            universe_page = re.fullmatch(r'/univers-spek/([a-z0-9-]+)/([a-z0-9-]+)/fr/(index\.html|document\.json)', route)
            if not teacher and univers and universe_page:
                try:
                    body = univers.spek(*universe_page.groups())
                    if universe_page[3] == 'document.json':
                        return self.respond(200, body, 'application/json; charset=utf-8')
                    return self.spek_html(body)
                except (KeyError, OSError, ValueError):
                    return self.respond(404, b'Fiche de contexte indisponible')
                except sqlite3.Error:
                    return self.respond(503)
            role_paths = env.activity_catalogue.role_paths if env.activity_catalogue else None
            if role_paths and (route == '/api/parcours-roles.json' or route.startswith('/api/parcours-roles/')):
                try:
                    if route == '/api/parcours-roles.json':
                        return self.json(200, role_paths.listing(teacher))
                    detail = re.fullmatch(r'/api/parcours-roles/([a-z0-9-]+)/([a-z0-9-]+)\.json', route)
                    if detail and not teacher:
                        return self.json(200, role_paths.detail(*detail.groups()))
                    return self.json(404, {'error': 'Mission indisponible.'})
                except KeyError:
                    return self.json(404, {'error': 'Univers ou rôle indisponible.'})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible.'})
            kolor = env.activity_catalogue.kolor if env.activity_catalogue else None
            if teacher and kolor:
                try:
                    if route == '/api/kolor/portraits.json':
                        return self.json(200, kolor.listing())
                    candidate = re.fullmatch(r'/api/kolor/candidat/([a-z0-9-]+)/([a-f0-9]{64})', route)
                    if candidate:
                        return self.respond(200, kolor.candidate(*candidate.groups()), 'image/png')
                except (OSError, ValueError):
                    return self.json(404, {'error': 'Portrait Kolor indisponible.'})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible.'})
            # Catalogue facultatif séparé des images et prompts des Kristals.
            if route == '/api/personnages/catalogue.json':
                try:
                    return self.json(200, personnages.public_inventory(env.personnages, kolor.published() if kolor else ()))
                except (OSError, ValueError, sqlite3.Error):
                    return self.respond(404, b'Catalogue personnages indisponible')
            character = re.fullmatch(r'/api/personnages/image/([a-z][a-z0-9-]{0,79})', route)
            if character:
                try:
                    # Une image « pret » du pack fait autorité; Kolor est un repli historique.
                    f = personnages.image_file(env.personnages, character[1])
                    if f is not None: return self.respond(200, f.read_bytes(), 'image/png')
                    portrait = kolor.image(character[1]) if kolor else None
                    if portrait is not None: return self.respond(200, portrait, 'image/png')
                except (OSError, ValueError, sqlite3.Error):
                    pass
                return self.respond(404, b'Illustration de personnage indisponible')
            # Inventaire visuel : prompts et images brutes sont réservés à l'enseignant.
            image_theme = urllib.parse.parse_qs(u.query).get('theme', [''])[0]
            # Reject direct asset requests on owner-denied or B2 withdrawn courses,
            # even if the raster already exists in a theme publication directory.
            media_course = re.fullmatch(r'/api/(?:visuels(?:-themes)?/([A-Za-z0-9_-]{1,80})\.json|media/([A-Za-z0-9_-]{1,80})/[A-Za-z0-9_-]{1,40})', route)
            if not teacher and media_course:
                try:
                    if not env.student_media_allowed(media_course[1] or media_course[2]):
                        return self.respond(404, b'Visuels indisponibles')
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            # Iconik : ne lister que les variantes déjà intégrées au pack.
            themed = re.fullmatch(r'/api/visuels-themes/([A-Za-z0-9_-]{1,80})\.json', route)
            if themed:
                cid = themed[1]
                if cid not in env.by_id or env.content is None:
                    return self.respond(404,b'Visuels indisponibles')
                folder = env.content / 'publications' / 'visuels-themes'
                choices = []
                if folder.is_dir() and folder.resolve().is_relative_to(env.content.resolve()):
                    for sub in sorted(folder.iterdir()):
                        if not sub.is_dir() or sub.is_symlink() or not visuels_themes.THEME.fullmatch(sub.name):
                            continue
                        for slot in visuals.entries(env.content,cid):
                            path = visuels_themes.image(env.content,cid,slot,sub.name)
                            if path:
                                try:
                                    visuals.image_info(path.read_bytes())
                                except (OSError, ValueError):
                                    continue
                                choices.append(sub.name)
                                break
                return self.json(200, {'cours_id':cid,'themes':choices})
            visual = re.fullmatch(r'/api/visuels/([A-Za-z0-9_-]{1,80})\.json', route)
            if visual:
                cid=visual[1]
                if cid not in env.by_id or env.content is None: return self.respond(404,b'Visuels indisponibles')
                result = (visuals.teacher_inventory(env.content, cid) if teacher else
                          visuels_themes.inventory(env.content, cid, image_theme, env.pack.get('repli_visuels_themes', [])))
                return self.json(200,result)
            media = re.fullmatch(r'/api/media/([A-Za-z0-9_-]{1,80})/([A-Za-z0-9_-]{1,40})', route)
            if media:
                cid,slot=media.groups()
                if cid not in env.by_id or env.content is None or slot not in visuals.entries(env.content,cid):
                    return self.respond(404,b'Image introuvable')
                f=visuals.locate(env.content,cid,slot) if teacher else (
                    visuels_themes.image(env.content,cid,slot,image_theme) or visuals.published_file(env.content,cid,slot))
                if not f:return self.respond(404,b'Image non publiee')
                try:
                    raw=f.read_bytes();fmt,w,h=visuals.image_info(raw)
                    return self.respond(200,raw,visuals.MIMES[fmt])
                except (OSError,ValueError):return self.respond(404,b'Image invalide')
            # Adaptateurs de ressources, en lecture seule, définis par le dépôt de contenu.
            # Aucun chemin de fichier arbitraire ni répertoire historique n'est exposé.
            if route in ('/api/integrations/graphe.json', '/api/integrations/graphe-prive.json',
                         '/api/integrations/navigation.json'):
                if env.content is None or (not teacher and route != '/api/integrations/graphe.json'):
                    return self.respond(404, b'Integration indisponible')
                try:
                    if route == '/api/integrations/navigation.json':
                        return self.json(200, graphe_local.navigation_inventory(
                            env.pack, graphe_local.sibling_wormhole(env.content)))
                    local_states = editorial.publication_states() if editorial else {}
                    statuses = {cid: env.student_status(cid, local_states) for cid in env.by_id}
                    projection = (graphe_local.teacher_projection if route == '/api/integrations/graphe-prive.json'
                                  else graphe_local.public_projection)
                    return self.json(200, projection(env.content, env.pack, statuses))
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
                except (OSError, ValueError, KeyError, TypeError):
                    return self.json(422, {'error': 'Source du graphe ou du catalogue invalide'})
            if route in ('/api/integrations/spek.json', '/api/integrations/activites.json',
                         '/api/integrations/seances-enseignant.json'):
                if env.content is None:
                    return self.respond(404, b'Integration indisponible')
                filename = route.rsplit('/', 1)[-1]
                if filename == 'seances-enseignant.json' and not teacher:
                    return self.respond(404, b'Guide indisponible')
                # Les neuf fiches Spek historiques sont des scénarios enseignants,
                # jamais publiées telles quelles aux enfants.
                if not teacher and filename == 'spek.json':
                    filename = 'spek-eleve.json'
                candidate = env.content / 'integrations' / filename
                if candidate.is_symlink() or not candidate.is_file() or not candidate.resolve().is_relative_to(env.content.resolve()):
                    return self.respond(404, b'Integration indisponible')
                if candidate.stat().st_size > 2_000_000:
                    return self.respond(413, b'Ressource trop grande')
                if not teacher and filename == 'activites.json':
                    try:
                        data = json.loads(candidate.read_bytes())
                        items = data['activites']
                        return self.json(200, {**data, 'activites': [
                            {key: item[key] for key in ('cours_id', 'titre', 'type', 'consigne',
                                                        'texte', 'question', 'choix') if key in item}
                            for item in items]})
                    except (ValueError, OSError, KeyError, TypeError):
                        return self.respond(500, b'Catalogue des activites invalide')
                if not teacher and filename == 'spek-eleve.json' and env.activity_catalogue and env.activity_catalogue.learning_sessions:
                    try:
                        plan = json.loads(candidate.read_bytes())
                        local_states = editorial.publication_states() if editorial else {}
                        active = {cid for cid in plan['seances'] if cid in env.by_id
                                  and env.student_status(cid, local_states)[0]}
                        plan['seances'] = {cid: sessions for cid, sessions in plan['seances'].items() if cid in active}
                        for week in plan['semaines']:
                            week['seances'] = [entry for entry in week['seances'] if entry['cours'] in active]
                        return self.json(200, plan)
                    except sqlite3.Error:
                        return self.json(503, {'error': 'Stockage local indisponible'})
                    except (ValueError, OSError, KeyError, TypeError):
                        return self.respond(500, b'Plan annuel invalide')
                return self.respond(200, candidate.read_bytes(), 'application/json; charset=utf-8')
            # PRF-22 : catalogue et conceptions réservés au serveur enseignant.
            if route == '/api/prf22/index.json' and teacher:
                try:return self.json(200,prf22_bridge.index())
                except (ValueError,OSError,KeyError,TypeError):return self.json(503,{'error':'Banque PRF-22 indisponible'})
            prf_revision=re.fullmatch(r'/api/prf22/revision/([a-z0-9-]{1,116})/(rev-[0-9TZ-]{8,40}-[a-f0-9]{8})\.json',route)
            if prf_revision and teacher:
                try:return self.json(200,prf22_bridge.read_revision(*prf_revision.groups()))
                except FileNotFoundError:return self.json(404,{'error':'Révision inconnue'})
                except (ValueError,OSError,KeyError,TypeError):return self.json(422,{'error':'Révision non conforme'})
            if route == '/api/prf22/catalogue.json' and teacher:
                try:return self.json(200,prf22_bridge.catalogue())
                except (ValueError,OSError,KeyError,TypeError):return self.json(503,{'error':'Catalogue PRF-22 indisponible'})
            item = re.fullmatch(r'/api/prf22/situation/([a-z0-9-]{1,116})\.json',route)
            if item and teacher:
                try:return self.json(200,prf22_bridge.detail(item[1]))
                except FileNotFoundError:return self.json(404,{'error':'Situation inconnue'})
                except (ValueError,OSError,KeyError,TypeError):return self.json(422,{'error':'Situation ou empreinte non conforme'})
            if route == '/api/tandem/preview.json':
                # La session de l'enseignant est vérifiée au début de do_GET.
                # Aucune route publique n'expose les fragments ou les tâches.
                if not teacher or env.tandem_preview is None:
                    return self.respond(404, b'Projection non disponible')
                return self.json(200, env.tandem_preview)
            # EKOLE_MISSIONS_INTEGREES_20261024 : vue élève filtrée par Kompose.
            if not teacher and route == '/api/demo-missions/catalogue.json':
                try:return self.json(200,missions_demo.catalogue(ENGINE))
                except (ValueError,OSError,ImportError,KeyError,TypeError) as exc:
                    return self.json(503,{'error':'Missions indisponibles : '+str(exc)})
            if not teacher and route == '/api/demo-missions/role.json':
                p=urllib.parse.parse_qs(u.query)
                try:return self.json(200,missions_demo.role(ENGINE,p.get('mission',[''])[0],p.get('role',[''])[0]))
                except (ValueError,OSError,ImportError,KeyError,TypeError) as exc:
                    return self.json(400,{'error':str(exc)})
            if route == '/api/activite-locale.json':
                query = urllib.parse.parse_qs(u.query)
                locale = query.get('locale', ['fr-CA'])[0]
                activity = env.find_activity(query.get('id', [None])[0])
                if activity is None or locale not in activity.views:
                    return self.respond(404, b'Activite locale indisponible')
                return self.json(200, activity.view(locale))
            page = re.fullmatch(
                r'/(apercus-spek|portail-spek|notions-spek)/([a-z][a-z0-9-]{1,79})/(fr|en)/(index\.html|document\.json)', route)
            if not teacher and page and env.activity_catalogue:
                try:
                    if page[1] == 'apercus-spek' and (page[2] in env.activity_catalogue.activity_themes
                                                     or page[2] in env.activity_catalogue.learning_sessions):
                        if env.find_activity(page[2]) is None:
                            return self.respond(404)
                    body = env.activity_catalogue.page(*page.groups())
                    if page[4] == 'document.json':
                        return self.respond(200, body, 'application/json; charset=utf-8')
                    if page[1] == 'apercus-spek' and (theme := env.activity_catalogue.activity_themes.get(page[2])):
                        body = univers.decorate(body, univers.describe(theme))
                    return self.spek_html(body)
                except (KeyError, OSError, ValueError):
                    return self.respond(404, b'Page Spek indisponible')
            if not teacher and route.startswith('/eleve/konstellation/') and env.activity_catalogue:
                name = route.removeprefix('/eleve/konstellation/') or 'index.html'
                types = {'html': 'text/html', 'js': 'text/javascript', 'mjs': 'text/javascript',
                         'css': 'text/css', 'json': 'application/json', 'svg': 'image/svg+xml'}
                try:
                    return self.respond(200, env.activity_catalogue.explorer_file(name),
                                        types[name.rsplit('.', 1)[-1]])
                except (KeyError, OSError, ValueError):
                    return self.respond(404, b'Apercu Konstellation indisponible')
            if not teacher and route.startswith('/eleve/mondes-v12/'):
                worlds = env.activity_catalogue.worlds if env.activity_catalogue else None
                if not worlds or not worlds.node:
                    return self.respond(404, b'Micro-mondes indisponibles')
                name = route.removeprefix('/eleve/mondes-v12/') or 'index.html'
                if name == 'data/catalogue.json':
                    return self.json(200, {'verification': 'server', 'items': worlds.catalogue})
                if name not in WORLD_ASSETS:
                    return self.respond(404, b'Ressource indisponible')
                return self.respond(200, (WORLD_ROOT / name).read_bytes(), WORLD_ASSETS[name] + '; charset=utf-8')
            if not teacher and route == '/api/portail-spek.json' and env.activity_catalogue:
                return self.json(200, [{'id': key, 'titre': item['title']}
                                      for key, item in env.activity_catalogue.portal.items()])
            if teacher and route == '/api/activites-locales/scenarios.json' and env.activity_catalogue:
                return self.json(200, env.activity_catalogue.scenarios)
            if teacher and env.akor:
                if route == '/api/akor/missions.json':
                    return self.json(200, env.akor.listing())
                if route == '/api/akor/revue.json':
                    query = urllib.parse.parse_qs(u.query)
                    try:
                        planner = env.mission_compilation or env.akor
                        return self.json(200, planner.prepare(query.get('mission', [''])[0],
                                                              query.get('cours', [None])[0]))
                    except KeyError:
                        return self.json(404, {'error': 'Mission ou cours de 3e année indisponible.'})
            if env.mission_compilation:
                if teacher and route == '/api/akor/compilation.json':
                    return self.json(200, env.mission_compilation.report())
                if teacher and route in ('/api/akor/cartes.html', '/api/akor/cartes-manifeste.json'):
                    query = urllib.parse.parse_qs(u.query, keep_blank_values=True)
                    mission_id = query.get('mission', [''])[0]
                    view = 'cards'
                    monochrome = True
                    if route.endswith('.html'):
                        if 'vue' in query:
                            views = query['vue']
                            if len(views) != 1 or views[0] not in ('scenario', 'roles'):
                                return self.json(400, {'error': 'Choisir la vue scenario ou roles.'})
                            view = views[0]
                        colors = query.get('couleur', ['noir-blanc'])
                        if len(colors) != 1 or colors[0] not in ('noir-blanc', 'couleur'):
                            return self.json(400, {'error': 'Choisir l’impression en noir et blanc ou en couleur.'})
                        monochrome = colors[0] == 'noir-blanc'
                    try:
                        mission, plan = env.mission_compilation.inputs(mission_id)
                        compiled = env.kamel.project(mission, plan, view=view, monochrome=monochrome)
                    except KeyError:
                        return self.json(404, {'error': 'Mission de 3e année indisponible.'})
                    except ValueError as exc:
                        return self.json(422, {'error': str(exc)})
                    if route.endswith('.json'):
                        return self.json(200, compiled['manifest'])
                    html = compiled['html']
                    if view == 'cards' and env.materiel:
                        from materiel_impression_3e import ajouter_annexe

                        try:
                            mat = env.materiel.projection_mission(mission_id, self.materiel_store())
                        except sqlite3.Error:
                            return self.json(503, {'error': 'Préparation de matériel locale indisponible.'})
                        html = ajouter_annexe(html, mat, compiled['cards']['title'], plan['roles'])
                    return self.impression_html(html)
                if not teacher and route == '/api/akor/apercu-eleve.json':
                    mission_id = urllib.parse.parse_qs(u.query).get('mission', [''])[0]
                    try:
                        preview = env.mission_compilation.learner(mission_id)
                        catalogue = env.activity_catalogue
                        local_states = editorial.publication_states() if editorial else {}
                        for step in preview['etapes']:
                            link = step['activite']
                            activity = catalogue.activities.get(link['id']) if catalogue and link else None
                            if not activity or not env.student_available(activity.course, local_states):
                                step['activite'] = None
                                step['pratique'] = None
                        if env.materiel:
                            preview['materiel'] = env.materiel.projection_mission(mission_id, self.materiel_store())
                        return self.json(200, preview)
                    except KeyError:
                        return self.json(404, {'error': 'Mission de 3e année indisponible.'})
                    except sqlite3.Error:
                        return self.json(503, {'error': 'La disponibilité des activités ne peut pas être vérifiée.'})
            if teacher and route == '/api/activites-locales/couverture.json' and env.activity_catalogue:
                catalog = env.activity_catalogue
                activities = {}
                variants = {}
                for activity in catalog.activities.values():
                    rows = variants if activity.id in catalog.activity_themes else activities
                    rows.setdefault(activity.course, []).append(activity.id)
                worlds = {}
                if catalog.worlds:
                    for world in catalog.worlds.catalogue:
                        worlds.setdefault(world['kristal_id'], []).append(world['id'])
                try:
                    local_states = editorial.publication_states() if editorial else {}
                    rows = []
                    for cid, course in env.by_id.items():
                        available, state = env.student_status(cid, local_states)
                        rows.append({'id': cid, 'titre': course['titre'], 'discipline': course.get('discipline', ''),
                                     'lecon_eleve': available, 'etat_publication_eleve': state,
                                     'activites': activities.get(cid, []), 'variantes': variants.get(cid, []),
                                     'micro_mondes': worlds.get(cid, [])})
                    return self.json(200, rows)
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            if teacher and editorial:
                try:
                    if route == '/api/lecons-locales.json':
                        return self.json(200, editorial.summary())
                    preview = re.fullmatch(r'/api/lecons-locales/preview/([A-Za-z0-9_-]{1,80})\.json', route)
                    if preview:
                        return self.json(200, editorial.preview(preview[1]))
                    lesson = re.fullmatch(r'/api/lecons-locales/([A-Za-z0-9_-]{1,80})\.json', route)
                    if lesson:
                        return self.json(200, editorial.detail(lesson[1]))
                except (ValueError, OSError, sqlite3.Error) as exc:
                    return self.json(422, {'error': str(exc)})
            banks = env.activity_catalogue.banks if env.activity_catalogue else None
            if teacher and banks:
                try:
                    if route == '/api/banques-locales.json':
                        return self.json(200, banks.summary())
                    bank = re.fullmatch(r'/api/banques-locales/([A-Za-z0-9_-]{1,80})\.json', route)
                    if bank:
                        return self.json(200, banks.detail(bank[1]))
                except (ValueError, OSError, sqlite3.Error):
                    return self.json(422, {'error': 'Banque de travail indisponible'})
            if not teacher and banks and route == '/api/banques-locales/disponibles.json':
                try:
                    return self.json(200, list(banks.counts()))
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            if teacher and route == '/api/activites-locales/tentatives.json' and env.find_activity():
                try:
                    return self.json(200, env.find_activity().store.list_attempts())
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            if route == '/api/pack.json':
                if teacher: return self.json(200,env.pack)
                try:
                    local_states = editorial.publication_states() if editorial else {}
                except sqlite3.Error:
                    # Do not fall back to historical files just because a
                    # catalogue with local release decisions is unavailable.
                    return self.json(503, {'error': 'Stockage local indisponible'})
                public=dict(env.pack)
                public['cours']=[]
                for c in env.pack['cours']:
                    available, state = env.student_status(c['id'], local_states)
                    public['cours'].append({
                        **{k:v for k,v in c.items() if k in ('id','titre','discipline','objectif','statut','fichier','prerequis')},
                        'publication_eleve': available, 'etat_publication_eleve': state,
                    })
                if univers:
                    public['univers_classe'] = True
                if env.activity_catalogue and env.activity_catalogue.portal:
                    public['portail_spek'] = True
                if env.activity_catalogue and env.activity_catalogue.explorer:
                    public['exploration_konstellation'] = True
                projected = {c['id']: c for c in public['cours']}
                if env.activity_catalogue and env.activity_catalogue.worlds and env.activity_catalogue.worlds.node:
                    public['micro_mondes'] = True
                    for world in env.activity_catalogue.worlds.catalogue:
                        projected[world['kristal_id']]['micro_mondes'] = True
                if env.activity_catalogue:
                    for cid in env.activity_catalogue.notions:
                        projected[cid]['fiche_decouverte'] = True
                for item in env.activities().values():
                    if env.activity_catalogue and item.id in env.activity_catalogue.activity_themes:
                        continue
                    course = projected[item.course]
                    session = env.activity_catalogue.learning_sessions.get(item.id, {}) if env.activity_catalogue else {}
                    if session and not course['publication_eleve'] and not teacher:
                        continue
                    course['activite_locale'] = True
                    course.setdefault('activites_locales', []).append({
                        'id': item.id, 'titre': item.views['fr-CA']['title'],
                        'spek': bool(env.activity_catalogue), **session,
                    })
                return self.json(200, public)
            if route == '/api/health':
                return self.json(200, {'service': 'ekole', 'espace': 'editeur' if teacher else 'public',
                                       'contenu_charge': env.content is not None, 'cours': len(env.by_id)})
            student_draft=re.fullmatch(r'/api/brouillon-eleve/([A-Za-z0-9_-]{1,80})\.json',route)
            if teacher and student_draft:
                cid=student_draft[1];p=env.course_path(cid)
                if p is None:return self.respond(404,b'Cours inconnu')
                try:
                    draft=publications.draft_read(env.content,cid,json.loads(p.read_text(encoding='utf-8-sig')))
                    local_states = editorial.publication_states() if editorial else {}
                    draft['_published_exists'], draft['_publication_state'] = env.student_status(cid, local_states)
                    draft['_authority'] = 'b2' if editorial else 'legacy_json'
                    return self.json(200,draft)
                except (ValueError,OSError,sqlite3.Error):return self.respond(500,b'Brouillon invalide')
            student_preview=re.fullmatch(r'/api/publication-eleve/([A-Za-z0-9_-]{1,80})\.json',route)
            if teacher and student_preview:
                cid=student_preview[1]
                if cid not in env.by_id:return self.respond(404,b'Cours inconnu')
                try:return self.json(200,env.student_course(cid))
                except (ValueError,OSError,json.JSONDecodeError):return self.respond(500,b'Publication invalide')
            if route == '/api/editor-config' and teacher:
                return self.json(200, {'csrf': env.csrf, 'edition': env.edition, 'port_public': env.port_public,
                                       'cours_activites_locales': sorted({item.course for item in env.activities().values()}),
                                       'banque_scenarios': bool(env.activity_catalogue),
                                       'revue_akor': bool(env.akor),
                                       'compilation_akor_kamel': bool(env.mission_compilation),
                                       'materiel_3e': bool(env.materiel),
                                       'plan_annuel': bool(env.activity_catalogue and env.activity_catalogue.learning_sessions),
                                       'banques_questions': bool(env.activity_catalogue and env.activity_catalogue.banks),
                                       'lecons_locales': bool(editorial), 'univers': bool(univers),
                                       'kolor': bool(kolor) and env.pack.get('ateliers_creatifs') is not True})
            match = re.fullmatch(r'/api/cours/([A-Za-z0-9_-]{1,80})\.json', route)
            if match:
                file = env.course_path(match[1])
                if not file:
                    return self.respond(404, b'Cours indisponible')
                try:
                    # Même URL pour les deux vues mais une provenance différente.
                    return self.respond(200,file.read_bytes(),'application/json; charset=utf-8') if teacher else self.json(200,env.student_course(match[1]))
                except (OSError,ValueError,sqlite3.Error):
                    return self.respond(500,b'Erreur de lecture')
            if route.startswith('/api/'):
                return self.respond(404, b'API inconnue')
            return super().do_GET()

        def send_head(self):
            if not teacher:
                target = pathlib.Path(self.translate_path(self.path))
                if target.is_relative_to(directory / 'ateliers'):
                    if env.pack.get('ateliers_creatifs') is not True or not target.is_file():
                        self.send_error(404)
                        return None
                if target.is_relative_to(directory / 'mission-apercu') and not env.mission_compilation:
                    self.send_error(404)
                    return None
            return super().send_head()

        def local_json(self, max_length, parser=None):
            host = self.headers.get('Host')
            if (host not in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')
                    or self.headers.get('Origin') != f'http://{host}'):
                raise RequestError(403, 'Origine locale attendue')
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                raise RequestError(415, 'JSON requis')
            length = self.headers.get('Content-Length', '')
            if (not re.fullmatch(r'[0-9]{1,6}', length) or not 1 <= int(length) <= max_length
                    or self.headers.get('Transfer-Encoding') is not None):
                raise RequestError(413, 'Taille de réponse invalide')
            data = (parser or json.loads)(self.rfile.read(int(length)))
            if not isinstance(data, dict):
                raise ValueError('Objet JSON attendu')
            return data

        def do_POST(self):
            route = urllib.parse.urlsplit(self.path).path
            if env.materiel and route in ('/api/materiel/contextes.json', '/api/materiel/preparation.json',
                                          '/api/materiel/retenir.json'):
                return self.post_materiel(route)
            if route == '/api/prf22/reviser':
                if not teacher or not self.authed():
                    return self.respond(401, b'Session enseignant requise')
                if not env.edition or not secrets.compare_digest(self.headers.get('X-Ekole-CSRF', ''),env.csrf):
                    return self.respond(403, b'Edition locale ou jeton requis')
                try:return self.json(200,prf22_bridge.revise(self.local_json(240000)))
                except RequestError as exc:return self.json(exc.status,{'error':str(exc)})
                except (ValueError,KeyError,TypeError):return self.json(422,{'error':'Revue PRF-22 invalide'})
                except OSError:return self.json(503,{'error':'Ecriture locale impossible'})
            kolor = env.activity_catalogue.kolor if env.activity_catalogue else None
            if kolor and route in ('/api/kolor/publier', '/api/kolor/retirer'):
                if not teacher or not self.authed():
                    return self.respond(401, b'Session requise')
                if not env.edition or not secrets.compare_digest(self.headers.get('X-Ekole-CSRF', ''), env.csrf):
                    return self.respond(403, b'Edition ou jeton requis')
                try:
                    data = self.local_json(8192)
                    if route == '/api/kolor/publier':
                        return self.json(200, kolor.publish(data.get('portraits')))
                    return self.json(200, kolor.withdraw(data.get('role'), data.get('sha256')))
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except ValueError as exc:
                    return self.json(422, {'error': str(exc)})
                except OSError:
                    return self.json(422, {'error': 'Export Kolor indisponible.'})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible.'})
            univers = env.activity_catalogue.univers if env.activity_catalogue else None
            if univers and route in ('/api/univers/publier', '/api/univers/image'):
                if not teacher or not self.authed():
                    return self.respond(401, b'Session requise')
                if not env.edition or not secrets.compare_digest(self.headers.get('X-Ekole-CSRF', ''), env.csrf):
                    return self.respond(403, b'Edition ou jeton requis')
                try:
                    data = self.local_json(820000)
                    if route == '/api/univers/publier':
                        return self.json(200, univers.publish(data))
                    raw = base64.b64decode(data['image'], validate=True)
                    univers.save_image(data['theme'], data['style'], data['alt'], raw)
                    return self.json(200, {'published': True})
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except (KeyError, TypeError, ValueError):
                    return self.json(422, {'error': 'Sélection, image ou description invalide.'})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            lesson_route = re.fullmatch(r'/api/lecons-locales/(prepare|save|review|publish|withdraw)',
                                        urllib.parse.urlsplit(self.path).path)
            editorial = env.activity_catalogue.editorial if env.activity_catalogue else None
            if lesson_route and editorial:
                if not teacher or not self.authed():
                    return self.respond(401, b'Session requise')
                if not env.edition or not secrets.compare_digest(self.headers.get('X-Ekole-CSRF', ''), env.csrf):
                    return self.respond(403, b'Edition ou jeton requis')
                try:
                    data = self.local_json(160000, env.find_activity().loads)
                    action = lesson_route[1]
                    if action == 'prepare':
                        result = editorial.prepare(data.get('parcours'))
                    elif action == 'publish':
                        result = editorial.publish(data.get('courses'), data.get('confirmed'))
                    else:
                        result = getattr(editorial, action)(data.get('course'), data)
                    return self.json(200, result)
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except (ValueError, OSError, TypeError) as exc:
                    return self.json(422, {'error': str(exc)})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            role_paths = env.activity_catalogue.role_paths if env.activity_catalogue else None
            role_route = re.fullmatch(r'/api/parcours-roles/(pratique|banque)', urllib.parse.urlsplit(self.path).path)
            if role_paths and role_route:
                if teacher:
                    return self.json(403, {'error': 'Ouvre cette mission dans l’espace Élève.'})
                try:
                    return self.json(200, role_paths.start(role_route[1], self.local_json(512)))
                except KeyError:
                    return self.json(404, {'error': 'Univers ou rôle indisponible.'})
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except (ValueError, TypeError) as exc:
                    return self.json(422, {'error': str(exc)})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible.'})
            bank_route = re.fullmatch(r'/api/banques-locales/(start|review|withdraw)',
                                      urllib.parse.urlsplit(self.path).path)
            banks = env.activity_catalogue.banks if env.activity_catalogue else None
            if bank_route and banks:
                action = bank_route[1]
                if action == 'start':
                    if teacher:
                        return self.respond(403)
                else:
                    if not teacher or not self.authed():
                        return self.respond(401, b'Session requise')
                    if not env.edition or not secrets.compare_digest(self.headers.get('X-Ekole-CSRF', ''), env.csrf):
                        return self.respond(403, b'Edition ou jeton requis')
                try:
                    data = self.local_json(32768, env.find_activity().loads)
                    if action == 'start':
                        return self.json(200, banks.create_attempt(data.get('cours')))
                    return self.json(200, banks.change(data, withdraw=action == 'withdraw'))
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except (ValueError, OSError, TypeError) as exc:
                    return self.json(422, {'error': str(exc)})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            if not teacher and urllib.parse.urlsplit(self.path).path == '/api/micro-mondes/verifier':
                worlds = env.activity_catalogue.worlds if env.activity_catalogue else None
                if not worlds or not worlds.node:
                    return self.respond(404, b'Micro-mondes indisponibles')
                try:
                    return self.json(200, worlds.evaluate(self.local_json(8192)))
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except (ValueError, TypeError) as exc:
                    return self.json(422, {'error': str(exc)})
                except OSError:
                    return self.json(503, {'error': 'Vérification indisponible'})
            if not teacher and urllib.parse.urlsplit(self.path).path == '/api/integrations/activites/verifier':
                try:
                    data = self.local_json(512)
                    if set(data) != {'cours', 'choix'} or type(data['choix']) is not int:
                        raise ValueError('Choix invalide')
                    source = env.content / 'integrations' / 'activites.json' if env.content else None
                    if (source is None or source.is_symlink() or not source.is_file()
                            or not source.resolve().is_relative_to(env.content.resolve())
                            or source.stat().st_size > 2_000_000):
                        return self.respond(404, b'Activite indisponible')
                    entry = next((item for item in json.loads(source.read_bytes())['activites']
                                  if item['cours_id'] == data['cours'] and item['type'] == 'question-choix'), None)
                    if entry is None or not 0 <= data['choix'] < len(entry['choix']):
                        raise ValueError('Choix invalide')
                    return self.json(200, {'correct': data['choix'] == entry['reponse'],
                                           'retroaction': entry['retroaction']})
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except (ValueError, OSError, KeyError, TypeError):
                    return self.json(422, {'error': 'Exercice ou choix invalide'})
            route = urllib.parse.urlsplit(self.path).path
            activity = re.fullmatch(r'/api/activite-locale/(start|submit|result)', route)
            if activity and not teacher:
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                item = env.find_activity(query.get('id', [None])[0], include_closed=activity[1] != 'start')
                if item is None:
                    return self.respond(404, b'Activite locale indisponible')
                try:
                    data = self.local_json(32768, item.loads)
                    return self.json(200, item.perform(activity[1], data))
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except (ValueError, TypeError, UnicodeError) as exc:
                    return self.json(422, {'error': str(exc)})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            # EKOLE_MISSIONS_INTEGREES_20261024 : calcul fictif, aucun état scolaire.
            if not teacher and urllib.parse.urlsplit(self.path).path == '/api/demo-missions/check':
                if self.headers.get('Origin') != f'http://127.0.0.1:{self.server.server_port}':
                    return self.json(403,{'error':'Origine locale attendue'})
                if self.headers.get('Content-Type','').split(';')[0] != 'application/json':
                    return self.json(415,{'error':'JSON requis'})
                sz=self.headers.get('Content-Length','')
                if not sz.isdecimal() or not (1 <= int(sz) <= 512):
                    return self.json(413,{'error':'Réponse trop grande'})
                try:
                    data=json.loads(self.rfile.read(int(sz)))
                    if not isinstance(data,dict):raise ValueError('Objet JSON attendu')
                    result=missions_demo.verify(ENGINE,data.get('mission_id'),data.get('exercise_id'),data.get('answer'))
                    return self.json(200,result)
                except (ValueError,OSError,ImportError,KeyError,TypeError,json.JSONDecodeError) as exc:
                    return self.json(400,{'error':str(exc)})
            correction = re.fullmatch(r'/api/activites-locales/tentatives/(inspect|review|release)', route)
            if correction and teacher and env.find_activity():
                if not self.authed():
                    return self.respond(401, b'Session requise')
                if not secrets.compare_digest(self.headers.get('X-Ekole-CSRF', ''), env.csrf):
                    return self.respond(403, b'Protection CSRF')
                if correction[1] != 'inspect' and not env.edition:
                    return self.respond(403, b'Edition desactivee')
                item = env.find_activity()
                try:
                    return self.json(200, teacher_attempt(item.store, correction[1],
                                                          self.local_json(32768, item.loads)))
                except RequestError as exc:
                    return self.json(exc.status, {'error': str(exc)})
                except (ValueError, TypeError) as exc:
                    return self.json(422, {'error': str(exc)})
                except sqlite3.Error:
                    return self.json(503, {'error': 'Stockage local indisponible'})
            if not teacher or not env.edition:
                return self.respond(403, b'Edition desactivee')
            if not self.authed():
                return self.respond(401, b'Session requise')
            if self.headers.get('Origin') != f'http://127.0.0.1:{self.server.server_port}':
                return self.respond(403, b'Origine non autorisee')
            if not secrets.compare_digest(self.headers.get('X-Ekole-CSRF', ''), env.csrf):
                return self.respond(403, b'Protection CSRF')
            route=urllib.parse.urlsplit(self.path).path
            draft_post=re.fullmatch(r'/api/brouillon-eleve/([A-Za-z0-9_-]{1,80})\.json',route)
            draft_publish=re.fullmatch(r'/api/brouillon-eleve/([A-Za-z0-9_-]{1,80})/publier',route)
            if draft_post or draft_publish:
                cid=(draft_post or draft_publish)[1]
                p=env.course_path(cid)
                if p is None:return self.respond(404,b'Cours inconnu')
                if draft_publish and editorial:
                    return self.respond(409, 'La diffusion est gérée par les leçons structurées de ce catalogue.'.encode('utf8'))
                n=self.headers.get('Content-Length','')
                if not n.isascii() or not n.isdigit() or int(n)>500000:return self.respond(413,b'Taille de fichier invalide')
                if self.headers.get('Content-Type','').split(';')[0]!='application/json':return self.respond(415,b'JSON attendu')
                try:
                    raw=self.rfile.read(int(n));expert=json.loads(p.read_text(encoding='utf8'))
                    if draft_post:
                        result=publications.draft_save(env.content,cid,json.loads(raw),expert)
                    else:
                        if self.headers.get('X-Ekole-Reviewed')!='yes':return self.respond(422,b'Confirmation de revue requise')
                        review=json.loads(raw)
                        if not isinstance(review,dict):raise ValueError('Révision relue requise')
                        result=publications.publish(env.content,cid,expert,review.get('_revision'))
                    return self.json(200,result)
                except FileExistsError as e:return self.respond(409,str(e).encode('utf8'))
                except (ValueError,OSError,json.JSONDecodeError) as e:return self.respond(422,str(e).encode('utf8'))
            upload=re.fullmatch(r'/api/visuels/([A-Za-z0-9_-]{1,80})/([A-Za-z0-9_-]{1,40})',route)
            publication=re.fullmatch(r'/api/visuels/([A-Za-z0-9_-]{1,80})/([A-Za-z0-9_-]{1,40})/(publier|retirer)',route)
            if upload or publication:
                cid,slot=(upload or publication).group(1,2)
                if cid not in env.by_id or env.content is None or slot not in visuals.entries(env.content,cid):
                    return self.respond(404,b'Emplacement inconnu')
                size=self.headers.get('Content-Length','')
                if not size.isascii() or not size.isdigit() or not 0<=int(size)<=visuals.MAX_BYTES:
                    return self.respond(413,b'Taille invalide')
                try:
                    if publication:
                        if self.headers.get('X-Ekole-Reviewed')!='yes':return self.respond(422,b'Validation manuelle requise')
                        if int(size):self.rfile.read(int(size))
                        result=visuals.set_publication(env.content,cid,slot,publication[3]=='publier')
                    else:
                        if self.headers.get('Content-Type','').split(';')[0]!='application/octet-stream':
                            return self.respond(415,b'Image binaire attendue')
                        raw=self.rfile.read(int(size))
                        result=visuals.save_image(env.content,cid,slot,raw,self.headers.get('X-Ekole-Replace')=='yes')
                    return self.json(200,result)
                except FileExistsError as err:return self.respond(409,str(err).encode('utf8'))
                except (ValueError,OSError) as err:return self.respond(422,str(err).encode('utf8'))
            m = re.fullmatch(r'/api/cours/([A-Za-z0-9_-]{1,80})\.json', urllib.parse.urlsplit(self.path).path)
            if not m:
                return self.respond(404, b'Ressource inconnue')
            path = env.course_path(m[1])
            if not path:
                return self.respond(404, b'Cours indisponible')
            n = self.headers.get('Content-Length', '')
            if not n.isascii() or not n.isdigit() or not (1 <= int(n) <= 2_000_000):
                return self.respond(413, b'Taille invalide')
            if self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json':
                return self.respond(415, b'JSON attendu')
            try:
                incoming = json.loads(self.rfile.read(int(n)))
                old_bytes = path.read_bytes()
                old = json.loads(old_bytes)
                if incoming.get('id') != m[1] or incoming.get('id') != old.get('id'):
                    return self.respond(422, b'Identite du cours refusee')
                # Simple text edition: metadata / provenance / invariant IDs remain untouched.
                previous = old.get('modules', [])
                updated = incoming.get('modules')
                if not isinstance(updated, list) or len(updated) != len(previous):
                    return self.respond(422, b'Structure des modules inchangeable')
                for i, (before, after) in enumerate(zip(previous, updated)):
                    if not isinstance(after, dict) or after.get('id') != before.get('id') or after.get('titre') != before.get('titre') or not isinstance(after.get('texte'), str):
                        return self.respond(422, f'Module {i} invalide'.encode())
                    if len(after['texte']) > 150_000:
                        return self.respond(422, b'Texte trop long')
                old_digest = hashlib.sha256(old_bytes).hexdigest()
                if incoming.get('_revision') != old_digest:
                    return self.respond(409, b'Fichier modifie depuis le chargement')
                for i, after in enumerate(updated):
                    previous[i]['texte'] = after['texte']
                # Atomic replacement and an adjacent, uniquely named backup.
                data = jsonify(old)
                backup = path.with_suffix(path.suffix + '.backup-' + secrets.token_hex(4))
                backup.write_bytes(old_bytes)
                staged = path.with_suffix('.tmp-' + secrets.token_hex(4))
                try:
                    staged.write_bytes(data)
                    os.replace(staged, path)
                finally:
                    staged.unlink(missing_ok=True)
                return self.json(200, {'resultat': 'enregistre', '_revision': hashlib.sha256(data).hexdigest(),
                                       'copie': backup.name})
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
                return self.respond(422, ('Modification invalide: ' + str(exc)).encode('utf-8'))

        def log_message(self, format, *args):
            sys.stderr.write(('[EDITEUR] ' if teacher else '[PUBLIC] ') + format % args + '\n')

    return Handler


def run():
    args = argparse.ArgumentParser(description='Ekole neutre — moteur partagé entre plusieurs dépôts de contenus')
    args.add_argument('--contenu', default='auto', help='Dossier de contenu, "auto" (frère), ou "none"')
    args.add_argument('--port', type=int, default=21150)
    args.add_argument('--port-editeur', type=int, default=21151)
    args.add_argument('--sans-editeur', action='store_true')
    args.add_argument('--edition', action='store_true', help='Active la modification locale des textes; sauvegardes adjacentes')
    opening = args.add_mutually_exclusive_group()
    opening.add_argument('--ouvrir', action='store_true', help='Ouvrir les pages dans le navigateur')
    opening.add_argument('--ouvrir-parcours', metavar='PARCOURS',
                         help='Ouvrir un parcours dans l’espace apprenant et ouvrir l’atelier disponible')
    modes = args.add_mutually_exclusive_group()
    modes.add_argument('--verifier', action='store_true', help='Valider le corpus, sans démarrer le serveur')
    modes.add_argument('--compiler-missions', action='store_true',
                       help='Émettre le rapport Akor–Kamel de 3e année sans démarrer le serveur')
    args.add_argument('--tandem-preview', metavar='FICHIER', help='Aperçu enseignant local de missions synthétiques; aucune connexion Orgo')
    activity_flags = args.add_mutually_exclusive_group()
    activity_flags.add_argument('--activites-locales', type=pathlib.Path, metavar='CATALOGUE',
                                help='Active le catalogue local et ses pages Spek compilées')
    activity_flags.add_argument('--activite-locale', type=pathlib.Path, metavar='PROJECTION',
                      help='Active la démonstration locale avec une projection privée compilée')
    args.add_argument('--base-tentatives', type=pathlib.Path, metavar='SQLITE',
                      help='Conserve les travaux indépendamment du paquet de contenu')
    a = args.parse_args()
    if a.contenu.lower() == 'none':
        content = None
    elif a.contenu == 'auto':
        candidates = [(ENGINE.parent / name).resolve() for name in ('ekole-quebec', 'ecole-pastorale')]
        available = [p for p in candidates if p.is_dir()]
        if len(available) > 1:
            args.error('Plusieurs contenus disponibles : utilisez le lanceur du dépôt souhaité ou --contenu CHEMIN')
        content = available[0] if available else None
    else:
        content = pathlib.Path(a.contenu).expanduser().resolve()
        if not content.is_dir():
            args.error(f'Dépôt de contenu absent : {content}')
    try:
        projection = load_synthetic_preview(a.tandem_preview) if a.tandem_preview else None
        env = Environment(content, a.edition, a.port, tandem_preview=projection)
        if a.compiler_missions:
            if env.mission_compilation is None:
                raise ValueError('Le parcours annuel de 3e année avec compilation Akor–Kamel est requis.')
            sys.stdout.buffer.write(jsonify(env.mission_compilation.report()))
            return
        if a.ouvrir_parcours is not None and a.ouvrir_parcours not in {p['id'] for p in env.pack['parcours']}:
            raise ValueError(f'Parcours inconnu : {a.ouvrir_parcours}')
        inkui_root = pathlib.Path(os.environ.get('EKOLE_INKUISITE', ENGINE.parent / 'Inkuisite')).resolve()
        if a.activites_locales:
            index = a.activites_locales.resolve()
            if index.is_relative_to(ENGINE):
                raise ValueError('Placer le catalogue privé en dehors du dépôt moteur')
            database = a.base_tentatives
            if database is not None:
                if database.is_symlink():
                    raise ValueError('Base de tentatives symbolique interdite')
                database = database.resolve()
                if database.is_relative_to(ENGINE) or database.is_relative_to(index.parent):
                    raise ValueError('Utilisez un dossier de travaux distinct du moteur et du contenu')
                if not a.verifier:
                    database.parent.mkdir(parents=True, exist_ok=True)
            env.activity_catalogue = Catalogue(index, env.by_id, inkui_root, a.verifier, database=database,
                                               content=content, pack=env.pack)
        if a.activite_locale:
            path = a.activite_locale.resolve()
            if path.is_relative_to(ENGINE):
                raise ValueError('Placer la projection privée en dehors du dépôt moteur')
            db_path = path.with_name('tentatives.sqlite3')
            if db_path.is_symlink():
                raise ValueError('Base de tentatives symbolique interdite')
            env.activity = Activity(path, db_path, env.by_id, inkui_root, a.verifier)
    except (OSError, ValueError, KeyError, TypeError, ImportError, sqlite3.Error) as exc:
        args.error('Corpus / projection invalide : ' + str(exc))
    print(f'[EKOLE] Moteur    : {ENGINE}')
    print(f'[EKOLE] Contenu   : {content if content else "aucun (moteur autonome)"}')
    print(f'[EKOLE] Cours     : {len(env.by_id)} ; parcours : {len(env.pack["parcours"])}')
    print('[TANDEM]   : aperçu synthetique enseignant UNIQUEMENT (lecture seule, pas de reseau Orgo)' if projection else '[TANDEM]   : desactive par defaut')
    if a.verifier:
        print('[EKOLE] Validation du manifeste OK.')
        return
    if not (1 <= a.port <= 65535 and 1 <= a.port_editeur <= 65535 and a.port != a.port_editeur):
        args.error('Ports incorrects ou identiques')
    servers = []
    try:
        servers.append(http.server.ThreadingHTTPServer(('127.0.0.1', a.port), create_handler(env)))
        if not a.sans_editeur:
            servers.append(http.server.ThreadingHTTPServer(('127.0.0.1', a.port_editeur), create_handler(env, True)))
        for srv in servers:
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
        public_url = f'http://127.0.0.1:{a.port}/'
        learner_url = public_url + 'eleve/'
        if a.ouvrir_parcours:
            learner_url += '?' + urllib.parse.urlencode({'parcours': a.ouvrir_parcours})
        print('[EKOLE] Accueil   : ' + public_url)
        print('[EKOLE] Apprenant: ' + learner_url)
        if len(servers) > 1:
            teacher_url = f'http://127.0.0.1:{a.port_editeur}/open?key={env.key}'
            print('[EKOLE] Éditeur  : ' + teacher_url)
            print('[EKOLE] Modifications : ' + ('ACTIVÉES avec sauvegarde' if env.edition else 'lecture seule (--edition pour activer)'))
        print('[EKOLE] Local seulement (127.0.0.1). Arrêt : Ctrl+C.', flush=True)
        if a.ouvrir or a.ouvrir_parcours:
            webbrowser.open(learner_url if a.ouvrir_parcours else public_url)
            if len(servers) > 1:
                webbrowser.open(teacher_url)
        while True:
            time.sleep(0.2)
    except KeyboardInterrupt:
        print('\n[EKOLE] Arrêt demandé.')
    except OSError as exc:
        print('[EKOLE] Port indisponible : ' + str(exc), file=sys.stderr)
        sys.exit(1)
    finally:
        for srv in servers:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    run()
