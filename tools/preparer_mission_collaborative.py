#!/usr/bin/env python3
"""Un seul parcours de préparation Ékole/Kompose/Kontexte/Kamel.

Ne crée PAS de World réel, n'envoie PAS de messages, ne distribue PAS de
rôles à des enfants et ne déclare aucune compétence maîtrisée.
Les fichiers sont préparés pour la revue d'un enseignant; l'admission du
runtime devra passer par les propriétaires Orgo/Konnaxion autorisés.
"""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import os
import re
import tempfile
import uuid
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import sys


def _file_inside(root: Path, candidate: Path):
    root=root.resolve(strict=True)
    target=candidate.absolute()
    if target.is_symlink() or not target.is_file() or not target.resolve().is_relative_to(root):
        raise ValueError('Mission hors de Kontexte ou lien symbolique interdit')
    return target


def _load_module(name, path: Path):
    if not path.is_file() or path.is_symlink():
        raise ValueError('Module propriétaire absent : '+str(path))
    spec=importlib.util.spec_from_file_location(name,path)
    if spec is None or spec.loader is None:raise ValueError('Module illisible')
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_NAMES = ('plan-enseignant.json', 'cartes.json', 'cartes-impression.html')
_CURRENT = 'courant.json'
_FORMAT = 'ekole.teacher-bundle/1'


def _sync_dir(folder):
    if os.name == 'posix':
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _write(path, content):
    with path.open('xb') as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())


@contextmanager
def _exclusive_writer(folder):
    lock = folder / 'preparation.lock'
    if lock.is_symlink():
        raise ValueError('Verrou de préparation invalide')
    with lock.open('a+b') as stream:
        if os.name == 'nt':
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def read_current_bundle(out: Path) -> dict[str, bytes]:
    """Take one snapshot. Never consult flat mirrors, even after an interruption."""
    return _read_snapshot(out, out / _CURRENT)


def _read_snapshot(out, pointer):
    if pointer.is_symlink():
        raise ValueError('Pointeur de génération invalide')
    ref = json.loads(pointer.read_bytes())
    if (not isinstance(ref, dict) or ref.get('format') != _FORMAT
            or not isinstance(ref.get('generation'), str)
            or not re.fullmatch('[0-9a-f]{32}', ref['generation'])
            or not isinstance(ref.get('sha256'), dict)
            or set(ref['sha256']) not in (set(_NAMES[:2]), set(_NAMES))):
        raise ValueError('Pointeur de génération invalide')
    root = out / '.ekole-generations'
    generation = root / ref['generation']
    if root.is_symlink() or generation.is_symlink():
        raise ValueError('Répertoire de génération invalide')
    snapshot = {}
    for name, digest in ref['sha256'].items():
        path = generation / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Fichier de génération absent ou invalide : {name}')
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f'Fichier de génération divergent : {name}')
        snapshot[name] = data
    return snapshot


def _stage_snapshot(root, files, pointer):
    generation = root / uuid.uuid4().hex
    generation.mkdir(mode=0o700)
    hashes = {}
    for name, data in files.items():
        _write(generation / name, data)
        hashes[name] = hashlib.sha256(data).hexdigest()
    _sync_dir(generation)
    _sync_dir(root)
    record = {'format': _FORMAT, 'generation': generation.name, 'sha256': hashes}
    _write(pointer, (json.dumps(record, sort_keys=True) + '\n').encode('utf8'))


def _mirror(out, files, staging):
    # Compatibility only. The pointer is the sole commit boundary.
    for name in reversed(_NAMES):
        if name in files:
            _write(staging / name, files[name])
            (staging / name).replace(out / name)
        else:
            (out / name).unlink(missing_ok=True)


def _install_bundle(out: Path, files: dict[str, str]):
    """Commit one immutable generation by replacing a single pointer."""
    if set(files) not in (set(_NAMES[:2]), set(_NAMES)):
        raise ValueError('Fichiers de préparation invalides')
    out.mkdir(parents=True, exist_ok=True)
    root = out / '.ekole-generations'
    if root.is_symlink():
        raise ValueError('Répertoire de générations invalide')
    root.mkdir(mode=0o700, exist_ok=True)
    pointer = out / _CURRENT
    staging = out / '.ekole-preparation'
    with _exclusive_writer(root):
        for path in [pointer, *(out / name for name in _NAMES)]:
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError(f'Sortie non régulière : {path.name}')
        if staging.is_symlink() or staging.exists():
            # Preserve R1 backups and unknown directories for manual recovery.
            marker = staging / '.generation-v1'
            if (staging.is_symlink() or not marker.is_file() or marker.is_symlink()
                    or marker.read_bytes() not in (_FORMAT.encode(), b'first-generation')
                    or any(
                        p.name not in (*_NAMES, _CURRENT, marker.name)
                        or p.is_symlink() or not p.is_file() for p in staging.iterdir())):
                raise FileExistsError(f'Préparation interrompue à vérifier : {staging}')
            if pointer.exists():
                read_current_bundle(out)
            elif marker.read_bytes() == b'first-generation':
                # A first publication can leave partial mirrors but no pointer.
                # Remove only byte-identical copies of that staged generation.
                present = {n: (out/n).read_bytes() for n in _NAMES if (out/n).is_file()}
                if present:
                    pending = _read_snapshot(out, staging / _CURRENT)
                    if any(pending.get(n) != data for n, data in present.items()):
                        raise ValueError('Fichiers modifiés pendant la préparation interrompue')
                    for name in present:
                        (out/name).unlink()
            else:
                raise FileExistsError('Pointeur manquant après interruption')
            shutil.rmtree(staging)
        if pointer.exists():
            old = read_current_bundle(out)
        else:
            old = {n: (out / n).read_bytes() for n in _NAMES if (out / n).is_file()}
            if old and not set(_NAMES[:2]).issubset(old):
                raise ValueError('Préparation historique incomplète à vérifier')
            if old:
                # Freeze a flat legacy bundle before its first replacement.
                first = root / uuid.uuid4().hex
                _stage_snapshot(root, old, first)
                first.replace(pointer)
                _sync_dir(out)
        staging.mkdir(mode=0o700)
        try:
            _write(staging / '.generation-v1', _FORMAT.encode() if old else b'first-generation')
            new = {name: data.encode('utf8') for name, data in files.items()}
            _stage_snapshot(root, new, staging / _CURRENT)
            _mirror(out, new, staging)
            (staging / _CURRENT).replace(pointer)
        except BaseException:
            # If the commit succeeded just before an interrupt, restore the
            # committed snapshot, never an obsolete cache.
            committed = read_current_bundle(out) if pointer.exists() else old
            with tempfile.TemporaryDirectory(dir=root) as recovery:
                _mirror(out, committed, Path(recovery))
            shutil.rmtree(staging)
            raise
        _sync_dir(out)
        shutil.rmtree(staging)


def prepare(*,kontexte:Path,kompose:Path,mission_id:str,out:Path,
            participants:Path|None=None,kamel:Path|None=None,base_url:str|None=None):
    # Conserve les propriétaires: les règles de sécurité des cartes et de
    # distribution ne sont PAS recodées dans Ékole.
    cards_mod=_load_module('ekole_owner_kontexte_cards',kontexte/'src/kontexte/kidaxion_cards.py')
    roles_mod=_load_module('ekole_owner_kompose_roles',kompose/'src/kompose/school_role_proposals.py')
    if not cards_mod.IDENTIFIER.fullmatch(mission_id):raise ValueError('Identifiant de mission invalide')
    mission_path=_file_inside(kontexte,kontexte/'data/missions'/f'{mission_id}.json')
    raw=mission_path.read_bytes()
    mission=json.loads(raw)
    if mission.get('id')!=mission_id:raise ValueError('Référence de mission divergente')
    card_pack=cards_mod.project_cards(mission)
    suggestions=None
    if participants:
        if participants.is_symlink() or not participants.is_file() or participants.stat().st_size>128000:
            raise ValueError('Dossier anonymisé des participants invalide')
        people=json.loads(participants.read_text(encoding='utf8'))
        suggestions=roles_mod.propose_roles(mission,people)
    output={
      'format':'ekole.collaborative-teacher-plan/1',
      'mission_ref':mission_id,'mission_sha256':hashlib.sha256(raw).hexdigest(),
      'role_count':len(mission['roles']),'step_count':len(mission['steps']),
      'preparation_mode':'teacher_review_only', 'authorizations':{
          'orgo_runtime_admitted':False,'konnaxion_project_linked':False,
          'teacher_approved':False,'dispatch_allowed':False},
      'role_proposals':suggestions,
      'cards_file':'cartes.json',
      'print_file':'cartes-impression.html' if kamel else None,
    }
    # Complete rendering and serialization before touching any existing bundle.
    files = {
        'cartes.json': json.dumps(card_pack,ensure_ascii=False,indent=2)+'\n',
        'plan-enseignant.json': json.dumps(output,ensure_ascii=False,indent=2)+'\n',
    }
    if kamel:
        printmod=_load_module('ekole_owner_kamel_print',kamel/'tools/ekole/print_mission_cards.py')
        files['cartes-impression.html']=printmod.render(card_pack,base_url=base_url,monochrome=True)
    _install_bundle(out.resolve(), files)
    return output


def main(argv=None):
    parser=argparse.ArgumentParser(description='Préparer une aventure multi-rôles en revue seulement')
    home=Path(__file__).resolve().parents[2]
    parser.add_argument('--kontexte',type=Path,default=home/'Kontexte')
    parser.add_argument('--kompose',type=Path,default=home/'Kompose')
    parser.add_argument('--mission',default='fete-sorciere')
    parser.add_argument('--participants',type=Path,help='Profils PSEUDONYMES, aucun nom ou courriel')
    parser.add_argument('--kamel',type=Path,help='Racine du dépôt Kamel pour produire un HTML imprimable')
    parser.add_argument('--url',help='Portail HTTPS authentifié, QR de consultation seulement')
    parser.add_argument('--out',required=True,type=Path)
    args=parser.parse_args(argv)
    payload=prepare(kontexte=args.kontexte,kompose=args.kompose,mission_id=args.mission,out=args.out,
                    participants=args.participants,kamel=args.kamel,base_url=args.url)
    print(json.dumps({'ok':True,'mission':payload['mission_ref'],'etapes':payload['step_count'],
                      'statut':'REVUE_SEULEMENT','out':str(args.out)},ensure_ascii=False))
if __name__=='__main__':main()
