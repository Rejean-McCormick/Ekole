"""Répétition à trois postes. Service éphémère distinct du portail scolaire et d’Orgo."""
import argparse
import ipaddress
import json
import secrets
import socket
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from launcher import Environment

ROOT = Path(__file__).resolve().parent
MISSION = 'spectacle-des-histoires'
WORKSHOPS = ('station-personnage', 'lecture-voix', 'bande-son')
PRIVATE = tuple(ipaddress.ip_network(net) for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16'))


def address(value):
    if value == 'auto':
        # Le choix de l’interface se fait localement, sans envoyer de paquet.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(('192.0.2.1', 9))
            value = probe.getsockname()[0]
    ip = ipaddress.IPv4Address(value)
    if ip != ipaddress.IPv4Address('127.0.0.1') and not any(ip in net for net in PRIVATE):
        raise ValueError('Choisis une adresse IPv4 privée du poste enseignant.')
    return str(ip)


def choice(value, size):
    if type(value) is not int or not 0 <= value < size:
        raise ValueError('Choix invalide.')
    return value


class Rehearsal:
    def __init__(self, preview, pistes):
        self.steps = {step['id']: step for step in preview['etapes']}
        if set(self.steps['scene']['precedents']) != set(WORKSHOPS):
            raise ValueError('Plan de scène incompatible.')
        self.roles = preview['roles']
        self.teacher = secrets.token_urlsafe(24)
        self.tokens = [secrets.token_urlsafe(24) for _ in WORKSHOPS]
        self.seats = list(WORKSHOPS)
        self.present = set()
        self.lock = threading.Lock()
        self.revision = 0
        self.story = self.ending = 0
        self.done = {}
        self.pistes = pistes
        self.traces = {}
        self.reviews = {}
        self.revisions = {}
        self.hints = {}
        self.opened = False
        self.closed = False
        self.origin = ''

    def snapshot(self, seat):
        state = dict(revision=self.revision, story=self.story, ending=self.ending,
                     steps={k: self.steps[k] for k in WORKSHOPS}, roles=self.roles,
                     done=self.done, hints=self.hints, opened=self.opened, closed=self.closed,
                     seats=self.seats, present=sorted(self.present), traces=self.traces)
        if seat is None:
            state['links'] = [self.origin + '/#' + token for token in self.tokens]
            state['criteria'] = {k: p['critere'] for k, p in self.pistes.items()}
            state['reviews'] = self.reviews
            state['revisions'] = self.revisions
        else:
            state['seat'] = seat
            role = self.seats[seat]
            state['reviews'] = {role: self.reviews.get(role)}
            state['revisions'] = {role: self.revisions.get(role)}
        return json.dumps(state, ensure_ascii=False).encode()

    def teacher_action(self, data):
        action = data.get('action')
        if action == 'fermer':
            self.closed = True
            return
        if action in ('retour', 'reprendre'):
            role = data.get('role')
            if role not in WORKSHOPS or role not in self.done:
                raise ValueError('Attends la contribution de cet atelier.')
            comment = data.get('comment')
            if not isinstance(comment, str) or not 1 <= len(comment.strip()) <= 500:
                raise ValueError('Écris un commentaire de 500 caractères ou moins.')
            if action == 'reprendre' and self.opened:
                raise ValueError('La représentation a déjà commencé.')
            self.reviews[role] = comment.strip()
            if action == 'reprendre':
                self.revisions[role] = {'values': self.done.pop(role), 'trace': self.traces.pop(role, '')}
            return
        if self.opened:
            raise ValueError('Le rideau est déjà levé.')
        if action == 'histoire':
            if self.done:
                raise ValueError('La troupe a déjà commencé à transmettre ses idées.')
            story = choice(data.get('story'), 3)
            ending = choice(data.get('ending'), 2)
            self.story, self.ending = story, ending
            self.hints.clear()
        elif action == 'indice':
            role = data.get('role')
            if role not in WORKSHOPS or role in self.done:
                raise ValueError('Cet atelier a déjà envoyé son travail.')
            self.hints[role] = True
        elif action == 'echanger':
            first = choice(data.get('first'), 3)
            second = choice(data.get('second'), 3)
            if self.seats[first] in self.done or self.seats[second] in self.done:
                raise ValueError('Un des ateliers a déjà transmis son travail.')
            self.seats[first], self.seats[second] = self.seats[second], self.seats[first]
        elif action == 'ouvrir':
            if not all(k in self.done for k in self.steps['scene']['precedents']):
                raise ValueError('Il manque une contribution.')
            if not isinstance(data.get('checks'), list) or len(data['checks']) != 4 or not all(x is True for x in data['checks']):
                raise ValueError('Vérifie les quatre points de régie.')
            self.opened = True
        else:
            raise ValueError('Action inconnue.')

    def submit(self, seat, data):
        role = self.seats[seat]
        if data.get('action') != 'envoyer' or data.get('role') != role:
            raise ValueError('Ton atelier a changé. Regarde le nouveau rôle.')
        if self.opened or role in self.done:
            raise ValueError('Ta contribution est déjà dans le carnet.')
        if data.get('story') != self.story or data.get('ending') != self.ending:
            raise ValueError('La troupe a changé d’histoire.')
        values = data.get('values')
        if not isinstance(values, list) or len(values) != (3 if role == 'bande-son' else 1):
            raise ValueError('Contribution incomplète.')
        trace = data.get('trace', '')
        if not isinstance(trace, str) or len(trace) > 500 or (role in self.pistes and not trace.strip()):
            raise ValueError('Décris ta contribution en 500 caractères ou moins.')
        self.done[role] = [choice(value, 2) for value in values]
        self.traces[role] = trace.strip()

    def request(self, token, teacher, data):
        with self.lock:
            if teacher:
                if not secrets.compare_digest(token, self.teacher):
                    raise PermissionError()
                seat = None
            elif token in self.tokens:
                seat = self.tokens.index(token)
                self.present.add(seat)
            else:
                raise PermissionError()
            if data is not None:
                if self.closed:
                    raise ValueError('Cette répétition est terminée.')
                if seat is None:
                    self.teacher_action(data)
                else:
                    self.submit(seat, data)
                self.revision += 1
            return self.snapshot(seat)


def assets(content, room):
    site = ROOT / 'site'
    base = site / 'mission-apercu'
    files = {'/': base / 'classe.html', '/classe.js': base / 'classe.js',
             '/spectacle.js': base / 'spectacle.js', '/style.css': base / 'style.css',
             '/classe.css': base / 'classe.css'}
    for name in ('lanterne', 'vent', 'luciole', 'cloche', 'bateau', 'nuages'):
        path = 'media/spectacle-' + name + '.webp'
        files['/' + path] = site / path
    for workshop in WORKSHOPS:
        role = room.steps[workshop]['role']
        files['/portrait/' + role + '.png'] = content / 'personnages/images/illustrations-libres' / role / 'neutre.png'
    types = {'.js': 'text/javascript; charset=utf-8', '.css': 'text/css; charset=utf-8',
             '.html': 'text/html; charset=utf-8', '.webp': 'image/webp', '.png': 'image/png'}
    return {route: (types[path.suffix], path.read_bytes()) for route, path in files.items()}


def handler(room, files, teacher):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def reply(self, status, body, kind='application/json; charset=utf-8'):
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in files:
                kind, body = files[self.path]
                return self.reply(200, body, kind)
            self.api(False)

        def do_POST(self):
            self.api(True)

        def api(self, write):
            if self.path != '/etat':
                return self.reply(404, b'{}')
            host = '%s:%s' % self.server.server_address
            if self.headers.get('Host') != host or (write and self.headers.get('Origin') != 'http://' + host):
                return self.reply(403, b'{}')
            try:
                data = None
                if write:
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 0 < size <= 8192 or self.headers.get_content_type() != 'application/json':
                        raise ValueError('Format invalide.')
                    data = json.loads(self.rfile.read(size))
                    if not isinstance(data, dict):
                        raise ValueError('Format invalide.')
                token = self.headers.get('Authorization', '').removeprefix('Bearer ')
                self.reply(200, room.request(token, teacher, data))
            except PermissionError:
                self.reply(401, b'{}')
            except (ValueError, UnicodeError) as error:
                self.reply(409, json.dumps({'error': str(error)}).encode())
    return Handler


def main():
    parser = argparse.ArgumentParser(description='Répétition du spectacle des histoires inventées')
    parser.add_argument('--contenu', type=Path, default=ROOT.parent / 'ekole-quebec/dist/annee-3-univers')
    parser.add_argument('--adresse', default='127.0.0.1')
    parser.add_argument('--test', action='store_true')
    args = parser.parse_args()
    ip = address(args.adresse)
    env = Environment(args.contenu.resolve(), False)
    compiler = env.mission_compilation
    room = Rehearsal(compiler.learner(MISSION), {role: compiler.pistes[(MISSION, role)]
                     for role in WORKSHOPS if (MISSION, role) in compiler.pistes})
    files = assets(args.contenu, room)
    with ThreadingHTTPServer((ip, 0), handler(room, files, False)) as pupils, \
            ThreadingHTTPServer(('127.0.0.1', 0), handler(room, files, True)) as teacher:
        room.origin = f'http://{ip}:{pupils.server_port}'
        url = f'http://127.0.0.1:{teacher.server_port}/#{room.teacher}'
        for server in (pupils, teacher):
            threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            if args.test:
                print(json.dumps({'teacher': url}), flush=True)
                input()
            else:
                if not webbrowser.open(url):
                    print('Ouvre ce lien sur le poste enseignant :', url)
                print('Répétition ouverte. Garde cette fenêtre ouverte pendant la séance.')
                input('Appuie sur Entrée pour terminer la répétition. ')
        except (EOFError, KeyboardInterrupt):
            pass
        finally:
            pupils.shutdown()
            teacher.shutdown()


if __name__ == '__main__':
    main()
