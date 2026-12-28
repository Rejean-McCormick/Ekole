"""Read-only graph navigation: existing public metadata and owner-reviewed graph stay separate."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode

TYPES = ('requires', 'recommends_before', 'reinforces')
MAX_JSON = 2_000_000


def _read(root, relative):
    if root is None:
        return None, None
    root = Path(root).resolve()
    path = root / relative
    for item in (path, *path.parents):
        if item == root:
            break
        if item.is_symlink():
            raise ValueError('Lien symbolique interdit dans une source du graphe')
    if not path.exists():
        return None, None
    if not path.is_file() or not path.resolve().is_relative_to(root) or path.stat().st_size > MAX_JSON:
        raise ValueError('Source du graphe ou catalogue invalide')
    raw = path.read_bytes()
    if len(raw) > MAX_JSON:
        raise ValueError('Source du graphe trop grande')
    return json.loads(raw.decode('utf-8-sig')), hashlib.sha256(raw).hexdigest()


def _pack_parts(pack, statuses):
    statuses = statuses or {}
    nodes = {}
    paths = {}
    for row in pack['cours']:
        cid = row['id']
        if cid in nodes:
            raise ValueError('Notion dupliquée')
        available, state = statuses.get(cid, (False, 'non_verifie'))
        nodes[cid] = {'titre': row['titre'], 'discipline': row.get('discipline', ''),
                      'parcours': [], 'publication_eleve': bool(available),
                      'etat_publication_eleve': state}
    for path in pack['parcours']:
        pid = path['id']
        if pid in paths or any(cid not in nodes for cid in path['cours_ids']):
            raise ValueError('Parcours invalide')
        paths[pid] = {'titre': path.get('titre', pid), 'cours_ids': list(dict.fromkeys(path['cours_ids']))}
        for cid in paths[pid]['cours_ids']:
            nodes[cid]['parcours'].append(pid)
    for node in nodes.values():
        # Compatibility for older consumers of ekole.graph-preview/1.
        node['dans_parcours_3e'] = 'annee-3' in node['parcours']
    declared = set()
    for row in pack['cours']:
        cid = row['id']
        for target in row.get('prerequis', []):
            key = (cid, 'requires', target)
            if target not in nodes or target == cid or key in declared:
                raise ValueError('Prérequis déclaré invalide ou dupliqué')
            declared.add(key)
    return nodes, paths, declared


def _relations(doc, expected_format, nodes):
    if doc is None:
        return {}
    if (not isinstance(doc, dict) or doc.get('format') != expected_format
            or not isinstance(doc.get('relations'), list)):
        raise ValueError('Format de graphe inconnu')
    rows = doc['relations']
    if 'count' in doc and doc['count'] != len(rows):
        raise ValueError('Nombre de relations incohérent')
    rels = {}
    ids = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Relation invalide')
        src, kind, target = (row.get(k) for k in ('from', 'type', 'to'))
        if (not all(isinstance(v, str) for v in (src, kind, target)) or
                src not in nodes or target not in nodes or src == target or kind not in TYPES):
            raise ValueError('Relation hors catalogue ou type inconnu')
        key = (src, kind, target)
        rid = row.get('id')
        if not isinstance(rid, str) or rid in ids or key in rels:
            raise ValueError('Identifiant de relation invalide ou dupliqué')
        ids.add(rid)
        rels[key] = row
    return rels


def _minimal(key, origin):
    src, kind, target = key
    return {'id': f'{src}/{kind}/{target}', 'from': src, 'type': kind, 'to': target,
            'origine_projection': origin}


def _projection_parts(content, pack, statuses):
    nodes, paths, declared = _pack_parts(pack, statuses)
    doc, preview_sha = _read(content, 'integrations/graphe.json')
    preview = _relations(doc, 'ekole.graph-preview/1', nodes)
    # Existing preview is owner-selected; existing manifest exposes prerequisites as metadata.
    # Do not expose canonical-only relations, internal justification, or provenance to pupils.
    # A stale preview cannot reintroduce a removed prerequisite; the manifest
    # is the source of truth for public prerequisite declarations.
    selected = {key for key in preview if key[1] != 'requires'}
    edges = [_minimal(key, 'prerequis_catalogue' if key in declared else 'apercu_existant')
             for key in sorted(declared | selected)]
    return nodes, paths, declared, preview, preview_sha, edges


def public_projection(content, pack, statuses=None):
    nodes, paths, _, _, _, edges = _projection_parts(content, pack, statuses)
    return {'format': 'ekole.graph-preview/1', 'statut': 'navigation_pedagogique_non_certificative',
            'pack_id': pack['id'], 'noeuds': nodes, 'parcours': paths, 'relations': edges,
            'note': 'Liens du catalogue public et de son aperçu historique uniquement. '
                    'La disponibilité d’une leçon est distincte de la relation pédagogique.'}


def teacher_projection(content, pack, statuses=None):
    nodes, paths, declared, preview, preview_sha, public = _projection_parts(content, pack, statuses)
    doc, digest = _read(content, 'catalogue/graphe_pedagogique.json')
    canonical = _relations(doc, 'qc.learning-graph/1.2', nodes)
    requires = {key for key in canonical if key[1] == 'requires'}
    aligned = (requires == declared) if doc is not None else None
    subset = (all(key in canonical and row['id'] == canonical[key]['id']
                  for key, row in preview.items()) if doc is not None else None)
    audit = {'status': ('PASS' if aligned and subset else 'REVIEW') if doc is not None else 'MANIFEST_ONLY',
             'canonical_relations': len(canonical), 'preview_relations': len(preview),
             'public_relations': len(public), 'canonical_requires': len(requires),
             'pack_prerequisites': len(declared), 'requires_aligned': aligned,
             'preview_is_subset': subset, 'canonical_sha256': digest,
             'preview_sha256': preview_sha, 'automatic_publication': False}
    if doc is not None:
        # Allowlist the existing teacher graph fields; never pull arbitrary extensions from disk.
        fields = ('id', 'type', 'from', 'to', 'justification', 'statut_validation', 'provenance', 'version')
        edges = [{k: row[k] for k in fields if isinstance(row.get(k), str)}
                 for _, row in sorted(canonical.items())]
    else:
        edges = public
    return {'format': 'ekole.graph-review/2', 'statut': 'revue_enseignante_non_certificative',
            'pack_id': pack['id'], 'noeuds': nodes, 'parcours': paths, 'relations': edges,
            'audit': audit, 'source': 'catalogue/graphe_pedagogique.json' if doc else 'pack.json',
            'autorite': doc.get('autorite', '') if doc else 'catalogue_proprietaire',
            'interpretation': doc.get('interpretation', '') if doc else 'Prérequis déclarés; pas de décision de maîtrise.'}


def navigation_inventory(pack, wormhole_root=None):
    """Cross-check Wormhole's existing *demo* addresses, never authorize live access."""
    nodes, paths, _ = _pack_parts(pack, None)
    source, source_sha = _read(wormhole_root, 'data/packs.json')
    index, index_sha = _read(wormhole_root, 'data/index.json')
    def rows(dataset):
        if dataset is None:
            return None, {}
        if not isinstance(dataset, list):
            raise ValueError('Catalogue Wormhole invalide')
        matches = [row for row in dataset if isinstance(row, dict) and row.get('id') == pack['id']]
        if len(matches) != 1:
            raise ValueError('Paquet absent ou dupliqué dans Wormhole')
        item = matches[0]
        courses = {}
        for row in item['courses']:
            if (not isinstance(row, list) or len(row) != 3 or not all(isinstance(v, str) for v in row)
                    or row[0] in courses):
                raise ValueError('Adresse de cours Wormhole invalide ou dupliquée')
            courses[row[0]] = row[1:]
        return item.get('status'), courses
    a_status, a = rows(source)
    if index is not None and not isinstance(index, dict):
        raise ValueError('Index Wormhole invalide')
    b_status, b = rows(index.get('packs') if index is not None else None)
    expected = {cid: [node['titre'], node['discipline']] for cid, node in nodes.items()}
    complete = source is not None and index is not None
    mismatches = sorted(cid for cid in expected if a.get(cid) != expected[cid] or b.get(cid) != expected[cid])
    extra = sorted((a.keys() | b.keys()) - expected.keys())
    status_match = a_status == b_status == pack.get('statut') if complete else None
    links = []
    for cid, node in nodes.items():
        route = '/eleve/?' + urlencode({'cours': cid, **({'retour': node['parcours'][0]} if node['parcours'] else {})})
        links.append({'cours_id': cid, 'adresse_wormhole_demo': 'pack/' + pack['id'] + '/' + cid,
                      'present_dans_wormhole': cid in a and cid in b,
                      'href_local': route})
    return {'format': 'ekole.wormhole-navigation-audit/1', 'pack_id': pack['id'],
            'status': ('PASS' if not mismatches and not extra and status_match else 'REVIEW') if complete else 'DEMO_SOURCE_MISSING',
            'cours_catalogue': len(nodes), 'cours_wormhole': len(a), 'cours_index': len(b),
            'statut_aligne': status_match, 'ecarts': mismatches if complete else [],
            'extras': extra, 'source_sha256': source_sha, 'index_sha256': index_sha,
            'destination_reelle_verifiee': False, 'publication_automatique': False,
            'note': 'Adresses Wormhole de démonstration uniquement; les liens relatifs ouvrent le pack Ekole actuellement connecté sans modifier ses autorisations.',
            'liens': links}


def sibling_wormhole(content):
    if content is None:
        return None
    matches = [p for p in Path(content).resolve().parent.iterdir()
               if p.name.casefold() == 'koa-wormhole' and p.is_dir() and not p.is_symlink()]
    return matches[0] if len(matches) == 1 else None
