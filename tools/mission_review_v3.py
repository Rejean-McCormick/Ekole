#!/usr/bin/env python3
"""Réconcilier les registres candidats propriétaires, sans approuver un lien ni admettre une séance.

Réutilise le validateur Kontexte, la préparation de couverture V2 et le graphe
propriétaire Québec. Les décisions restent des recommandations locales privées;
le passage Orgo, facultatif, préserve les curriculum_ids du plan source et
laisse toutes les cases de rattachement décochées dans l'interface Orgo.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE))
# Le planificateur ne doit pas même créer des __pycache__ dans les dépôts propriétaires.
sys.dont_write_bytecode = True
from tools import tandem_handoff_v2 as tandem
from tools import prepare_education_session as coverage_owner
import graphe_local

REVIEW = 'ekole.mission-review/3'
DECISIONS = 'ekole.mission-review-decisions/3'
RECOMMENDATIONS = 'ekole.mission-recommendations/3'
KON_CANDIDATES = 'integrations/ekole/banque-worlds.curriculum-candidates.json'
KON_SAFETY = 'integrations/ekole/securite-missions-historiques-a-revoir.json'
QC_CANDIDATES = 'integrations/education-scenario-candidates.json'
PSEUDO = re.compile(r'prof-[a-z0-9][a-z0-9-]{2,79}\Z')
LIMIT = 4_000_000


def _ensure(condition, message):
    if not condition:
        raise ValueError(message)


def _raw(path):
    return tandem.read_bytes(path, LIMIT)


def _doc(raw):
    doc = tandem.strict_json(raw)
    _ensure(isinstance(doc, dict), 'Document JSON structuré requis')
    return doc


def _hash(raw):
    return hashlib.sha256(raw).hexdigest()


def _source(root, path):
    root = Path(root).resolve()
    p = root / path
    _ensure(p.resolve().is_relative_to(root), 'Source hors dépôt propriétaire')
    for item in (p, *p.parents):
        if item == root:
            break
        _ensure(not item.is_symlink(), 'Lien dans une source propriétaire interdit')
    return p


def _snapshot(roots, sources):
    """Bind relevant exact bytes, including owner input and validation code."""
    values = {}
    for owner, rel in sources:
        p = _source(roots[owner], rel)
        values[f'{owner}/{rel}'] = _hash(_raw(p))
    return values


def _source_files(roots):
    files = {
        ('Kontexte', KON_CANDIDATES), ('Kontexte', KON_SAFETY),
        ('Kontexte', 'data/catalogue/202_kristals.json'),
        ('Kontexte', 'data/elastic-catalog.json'),
        ('Kontexte', 'src/kontexte/curriculum_candidates.py'),
        ('Kontexte', 'src/kontexte/kidaxion_cards.py'),
        ('Ekole-Quebec', QC_CANDIDATES), ('Ekole-Quebec', 'catalogue/202_kristals.json'),
        ('Ekole-Quebec', 'pack.json'), ('Ekole-Quebec', 'catalogue/graphe_pedagogique.json'),
        ('Ekole-Quebec', 'integrations/graphe.json'),
        ('Ekole', 'tools/prepare_education_session.py'),
        ('Ekole', 'graphe_local.py'), ('Ekole', 'tools/tandem_handoff_v2.py'),
        ('Ekole', 'tools/preparer_mission_collaborative.py'),
    }
    for rel in ('data/missions', 'data/roles'):
        directory = _source(roots['Kontexte'], rel)
        files.update(('Kontexte', p.relative_to(roots['Kontexte']).as_posix()) for p in directory.glob('*.json'))
    # Bind owner package files (not generated caches); changed compiler code invalidates the review too.
    for owner, rel in [('Kompose', 'src/kompose'), ('Akor', 'src/akor')]:
        directory = _source(roots[owner], rel)
        files.update((owner, p.relative_to(roots[owner]).as_posix()) for p in directory.rglob('*.py'))
    return sorted(files)


def _owner_audit(kontexte):
    path = _source(kontexte, 'src/kontexte/curriculum_candidates.py')
    spec = importlib.util.spec_from_file_location('ekole_v3_owner_candidate_audit', path)
    _ensure(spec is not None and spec.loader is not None, 'Validateur Kontexte absent')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = module.audit(kontexte)
    _ensure(result['teacher_review_required'] is True and result['official_alignment_verified'] is False
            and result['remaining_approved_links_created'] == 0 and result['runtime_dispatch_allowed'] is False,
            'Registre Kontexte non candidat')
    return result


def _unique(rows, key):
    return coverage_owner._unique(rows, key)


def build_review(*, coverage, graph, kontexte, quebec, kompose, akor):
    """Recompute V2 sources and compare exact semantic reports; stale data fails closed."""
    roots = {name: Path(value).resolve() for name, value in [
        ('Ekole', CORE), ('Kontexte', kontexte), ('Ekole-Quebec', quebec),
        ('Kompose', kompose), ('Akor', akor)]}
    coverage, graph = Path(coverage), Path(graph)
    cov_raw, graph_raw = _raw(coverage), _raw(graph)
    cov, graph_doc = _doc(cov_raw), _doc(graph_raw)
    files = _source_files(roots)
    before = _snapshot(roots, files)
    owner_audit = _owner_audit(roots['Kontexte'])
    live = coverage_owner.prepare(SimpleNamespace(kontexte=roots['Kontexte'], quebec=roots['Ekole-Quebec'],
        kompose=roots['Kompose'], akor=roots['Akor'], mission=None, course=None, coverage=True))
    for owner, name in [('Kompose', 'kompose.education_plan'), ('Akor', 'akor.education_review')]:
        module = sys.modules.get(name)
        _ensure(module is not None and Path(module.__file__).resolve().is_relative_to(roots[owner]),
                'Module propriétaire chargé depuis un autre dépôt : ' + name)
    # Reuse coverage and graph producers rather than infer relationships from filenames or text similarity.
    _ensure(cov == live, 'Couverture V2 périmée ou divergente; refaire la préparation')
    qc = roots['Ekole-Quebec']; kon = roots['Kontexte']
    pack = _doc(_raw(_source(qc, 'pack.json')))
    live_graph = graphe_local.teacher_projection(qc, pack)
    _ensure(live_graph == graph_doc and live_graph['audit']['status'] == 'PASS',
            'Graphe V2 périmé ou divergent; refaire la préparation')
    courses = _unique(_doc(_raw(_source(qc, 'catalogue/202_kristals.json')))['kristals'], 'id')
    kon_courses = _unique(_doc(_raw(_source(kon, 'data/catalogue/202_kristals.json')))['kristals'], 'id')
    _ensure(set(courses) == set(kon_courses) == set(live_graph['noeuds']), 'Catalogues ou graphe divergents')
    for cid, course in courses.items():
        node = live_graph['noeuds'][cid]
        _ensure(all(course[k] == kon_courses[cid][k] == node[k] for k in ('titre', 'discipline')),
                f'Titre ou discipline propriétaire divergente: {cid}')
    kon_rows = _doc(_raw(_source(kon, KON_CANDIDATES)))['proposals']
    kon_options = {(r['mission_id'], r['step_id']): r for r in kon_rows}
    _ensure(len(kon_options) == owner_audit['proposals_checked'], 'Propositions Kontexte dupliquées')
    qc_rows = _doc(_raw(_source(qc, QC_CANDIDATES)))['missions']
    qc_by_mission = _unique(qc_rows, 'mission_id')
    safety = _doc(_raw(_source(kon, KON_SAFETY)))
    _ensure(safety.get('format') == 'kontexte.legacy-safety-review/1'
            and safety.get('no_automatic_unlock') is True and safety.get('not_teacher_authorization') is True
            and safety.get('scope') == 'editorial_register_only', 'Registre sécurité divergent')
    safety_index = _unique(safety['missions'], 'mission_id')
    rows, safety_queue = [], []
    seen_kon, blocked = set(), set()
    for cov_mission in live['missions']:
        mid, version = cov_mission['mission_id'], cov_mission['source_version']
        mission = _doc(_raw(_source(kon, f'data/missions/{mid}.json')))
        steps = _unique(mission['steps'], 'id')
        available = cov_mission['cards']['available']
        _ensure(mission['version'] == version, 'Version propriétaire divergente')
        if not available:
            blocked.add(mid)
            record = safety_index.get(mid)
            _ensure(record and record['review_status'] == 'pending_human_safety_review'
                    and record['teacher_preview_unlocked'] is False and record['step_count'] == len(steps)
                    and isinstance(record['checks_required'], list), 'Registre de garde des missions divergent')
            safety_queue.append({**record, 'source_version': version, 'cards_available': False,
                'source': f'Kontexte/{KON_SAFETY}', 'block_reason': cov_mission['cards']['reason']})
        qc_options = {}
        for link in qc_by_mission[mid].get('proposed_step_associations', []):
            qc_options.setdefault(link['step_id'], {})[link['course_id']] = link
        for cov_step in cov_mission['steps']:
            sid = cov_step['step_id']; step = steps[sid]
            declared = cov_step['declared_ids']
            kon_row = kon_options.get((mid, sid))
            q = qc_options.get(sid, {})
            k = {kon_row['internal_kristal_id']: kon_row} if kon_row else {}
            if k:
                seen_kon.add((mid, sid))
            _ensure(set(q) == set(cov_step['proposed_ids']) and set(declared) == set(step['curriculum_ids']),
                    'Couverture propriétaire divergente')
            _ensure(not (declared and (q or k)), 'Proposition superposée à une association déclarée : revue source requise')
            candidate_state = ('declared' if declared else 'shared' if q and k and set(q) == set(k)
                               else 'disagreement' if q and k else 'kontexte_only' if k
                               else 'quebec_only' if q else 'unmapped')
            choices = []
            for cid in sorted(set(q) | set(k)):
                c = courses[cid]; source = []
                if cid in k:
                    kr = k[cid]
                    _ensure(kr['mission_version'] == version and kr['instruction_sha256'] == _hash(step['instruction']['fr-CA'].encode('utf-8'))
                            and kr['internal_title'] == c['titre'] and kr['discipline'] == c['discipline'], 'Candidat périmé')
                    source.append({'owner': 'Kontexte', 'register': KON_CANDIDATES, 'reason': kr['rationale'],
                                   'source_state': kr['mapping_status']})
                if cid in q:
                    qr = q[cid]
                    _ensure(qr.get('titre', c['titre']) == c['titre'] and qr.get('discipline', c['discipline']) == c['discipline'],
                            'Proposition Québec divergente')
                    source.append({'owner': 'Ekole-Quebec', 'register': QC_CANDIDATES, 'reason': qr['reason'],
                                   'source_state': qr['status']})
                choices.append({'course_id': cid, 'titre': c['titre'], 'discipline': c['discipline'],
                    'objectif': c['objectif'], 'preuve': c['preuve'], 'sources': source})
            instruction = step['instruction']['fr-CA']
            rows.append({'mission_id': mid, 'source_version': version, 'step_id': sid, 'instruction': instruction,
                         'instruction_sha256': _hash(instruction.encode('utf-8')), 'role': step['role'],
                         'state': cov_step['state'], 'declared_ids': declared, 'candidate_state': candidate_state,
                         'choices': choices, 'cards_available': available})
    _ensure(seen_kon == set(kon_options) and blocked == set(safety_index), 'Registre propriétaire incomplet ou hors couverture')
    # Re-read everything used across compilers to detect changed owner files during this run.
    _ensure(files == _source_files(roots) and before == _snapshot(roots, files)
            and cov_raw == _raw(coverage) and graph_raw == _raw(graph), 'Sources modifiées pendant la revue')
    summary = {'missions': len(live['missions']), 'steps': len(rows),
               'declared': sum(r['candidate_state'] == 'declared' for r in rows),
               'candidate_steps': sum(bool(r['choices']) for r in rows),
               'owner_only_steps': sum(r['candidate_state'] == 'kontexte_only' for r in rows),
               'quebec_only_steps': sum(r['candidate_state'] == 'quebec_only' for r in rows),
               'shared_steps': sum(r['candidate_state'] == 'shared' for r in rows),
               'disagreement_steps': sum(r['candidate_state'] == 'disagreement' for r in rows),
               'unmapped_steps': sum(r['candidate_state'] == 'unmapped' for r in rows),
               'candidate_options': sum(len(r['choices']) for r in rows),
               'blocked_missions': len(safety_queue), 'approved_links': 0,
               'missions_with_cards': sum(m['cards']['available'] for m in live['missions'])}
    plan = {'format': REVIEW, 'private_teacher_only': True, 'automatic_curriculum_approval': False,
            'official_curriculum_alignment': False, 'runtime_admitted': False, 'publication_authorized': False,
            'summary': summary, 'rows': rows, 'safety_queue': safety_queue, 'kontexte_owner_audit': owner_audit,
            'source_sha256': {'coverage_report': _hash(cov_raw), 'graph_report': _hash(graph_raw), **before}}
    plan['review_id'] = tandem.digest(plan)
    return plan


def decisions_template(plan):
    return {'format': DECISIONS, 'review_id': plan['review_id'], 'reviewer_ref': None,
            'attestation_humaine': False,
            'decisions': [{'mission_id': r['mission_id'], 'step_id': r['step_id'], 'decision': 'a_revoir',
                           'course_ids': [], 'criteres': {}, 'commentaire': ''} for r in plan['rows'] if r['choices']]}


def _roots(kwargs):
    return [CORE] + [kwargs[k] for k in ('kontexte', 'quebec', 'kompose', 'akor')]


def prepare_review(*, out, **kwargs):
    plan = build_review(**kwargs)
    def write(stage):
        tandem.write(stage / 'mission-revue.json', plan)
        tandem.write(stage / 'mission-decisions.json', decisions_template(plan))
        return plan['summary']
    return tandem.new_dir(out, _roots(kwargs), write)


def validate_decisions(plan, decisions):
    _ensure(isinstance(decisions, dict) and set(decisions) == {'format', 'review_id', 'reviewer_ref',
        'attestation_humaine', 'decisions'} and decisions['format'] == DECISIONS and decisions['review_id'] == plan['review_id'],
        'Décisions hors revue ou périmées')
    _ensure(isinstance(decisions['decisions'], list) and type(decisions['attestation_humaine']) is bool
            and (decisions['reviewer_ref'] is None or (isinstance(decisions['reviewer_ref'], str)
                 and PSEUDO.fullmatch(decisions['reviewer_ref']))), 'Liste ou identité pseudonyme de décision invalide')
    expected = {(r['mission_id'],r['step_id']):r for r in plan['rows'] if r['choices']}
    seen, recommendations = set(), []
    for row in decisions['decisions']:
        _ensure(isinstance(row, dict) and set(row) == {'mission_id','step_id','decision','course_ids','criteres','commentaire'},
                'Décision non structurée')
        key = (row['mission_id'], row['step_id'])
        _ensure(key in expected and key not in seen, 'Étape inconnue ou décision dupliquée')
        seen.add(key)
        valid = expected[key]
        choices = {c['course_id']: c for c in valid['choices']}
        ids, criteria, comment = row['course_ids'], row['criteres'], row['commentaire']
        decision = row['decision']
        _ensure(isinstance(ids,list) and all(isinstance(i,str) for i in ids) and len(ids)==len(set(ids))
                and set(ids) <= set(choices) and isinstance(criteria,dict) and isinstance(comment,str) and len(comment)<=2000,
                'Cours ou commentaires de décision invalides')
        _ensure(decision in ('a_revoir','recommander','ecarter'), 'Décision non reconnue')
        if decision != 'a_revoir':
            _ensure(decisions['attestation_humaine'] is True and isinstance(decisions['reviewer_ref'], str)
                    and PSEUDO.fullmatch(decisions['reviewer_ref']) and comment.strip(),
                    'Attestation humaine, pseudonyme prof-… et commentaire requis')
        if decision == 'recommander':
            _ensure(ids and set(criteria)==set(ids) and all(isinstance(c, str) and 0<len(c.strip())<=2000 for c in criteria.values()),
                    'Critère observable requis pour chaque cours recommandé')
        else:
            _ensure(not ids and not criteria, 'Aucun choix pour une étape écartée ou à revoir')
        recommendations.append({**row, 'source_version': valid['source_version'],
                                'instruction_sha256': valid['instruction_sha256'],
                                'cards_available': valid['cards_available'],
                                'choices': [choices[i] for i in sorted(ids)]})
    _ensure(seen == set(expected), 'Décisions incomplètes; conserver toutes les étapes candidates')
    return {'format': RECOMMENDATIONS, 'private_teacher_only': True, 'review_id': plan['review_id'],
            'reviewer_ref': decisions['reviewer_ref'], 'attestation_humaine': decisions['attestation_humaine'],
            'automatic_curriculum_approval': False, 'official_curriculum_alignment': False,
            'authority_verified': False, 'runtime_admitted': False, 'publication_authorized': False,
            'summary': {state: sum(r['decision']==state for r in recommendations) for state in ('a_revoir','recommander','ecarter')},
            'recommendations': recommendations}


def _checked(*, plan, decisions, **kwargs):
    current = build_review(**kwargs)
    raw = _raw(plan)
    _ensure(current == _doc(raw), 'Plan de revue modifié ou périmé: générer une nouvelle revue')
    decision_doc = _doc(_raw(decisions))
    return current, validate_decisions(current, decision_doc)


def check_review(*, out, plan, decisions, **kwargs):
    current, result = _checked(plan=plan, decisions=decisions, **kwargs)
    def write(stage):
        tandem.write(stage/'mission-recommandations.json', result)
        return result['summary']
    return tandem.new_dir(out, _roots(kwargs), write)


def prepare_handoff(*, out, plan, decisions, mission, confirm=False, kamel=None, **kwargs):
    """Passage candidat uniquement, après revue humaine explicite de la mission.

    Reprend le dossier V2, y change seulement les suggestions privées (pas le
    plan), et garde sa compatibilité avec tandem_handoff_v2.evidence. Orgo
    présente encore chaque rattachement comme une case non cochée. Jamais
    d'appel API, d'admission ou de modification de fichiers propriétaires.
    """
    _ensure(confirm is True and isinstance(mission, str) and tandem.REF.fullmatch(mission),
            'Confirmation explicite du dossier candidat et mission requises')
    current, reviewed = _checked(plan=plan, decisions=decisions, **kwargs)
    decision_raw = _raw(decisions)
    _ensure(validate_decisions(current, _doc(decision_raw)) == reviewed, 'Décisions modifiées pendant la revue')
    relevant = [r for r in current['rows'] if r['mission_id'] == mission]
    _ensure(relevant and all(r['cards_available'] for r in relevant),
            'Mission absente ou bloquée : la revue de sécurité propriétaire reste requise')
    rows = [r for r in reviewed['recommendations'] if r['mission_id'] == mission]
    _ensure(rows and all(r['decision'] != 'a_revoir' for r in rows),
            'Tous les rattachements candidats de cette mission doivent être revus explicitement')
    suggestions = []
    for row in rows:
        for course in row['choices']:
            reasons = ' | '.join(source['owner'] + ': ' + source['reason'] for source in course['sources'])
            suggestions.append({'step_id': row['step_id'], 'course_id': course['course_id'],
                                'titre': course['titre'], 'reason': reasons + ' — Proposition à confirmer dans Orgo.'})
    # V2 writes a private bundle first. This is inside the new staging directory;
    # the owner's original plan/curriculum_ids/card content remain byte-independent.
    def write(stage):
        target = stage / 'liaison-mission'
        tandem.prepare(**{k: kwargs[k] for k in ('kontexte','quebec','kompose','akor')},
                       mission=mission, kamel=kamel, out=target)
        meta, draft = tandem.handoff(target)
        _ensure(meta['cards']['available'] is True, 'Mission devenue indisponible')
        original_draft_sha256 = meta['draft_sha256']
        original_plan_digest = tandem.digest(draft['plan'])
        draft['review']['curriculum_candidates'] = suggestions
        _ensure(tandem.digest(draft['plan']) == original_plan_digest, 'Plan source modifié')
        new_bytes = tandem.json_bytes(draft)
        _ensure(len(new_bytes) <= 500_000, 'Dossier trop grand pour Orgo')
        meta['draft_sha256'] = _hash(new_bytes)
        # Preserve the V2 format and behavior. V3 provenance has no runtime authority.
        meta['mission_review_v3'] = {'review_id': current['review_id'], 'source_draft_sha256': original_draft_sha256,
            'source_plan_digest': original_plan_digest, 'decisions_sha256': _hash(decision_raw),
            'candidate_options': len(suggestions), 'official_curriculum_alignment': False, 'automatic_curriculum_approval': False}
        (target/'teacher-draft.json').unlink()
        (target/'teacher-draft.json').write_bytes(new_bytes)
        (target/'liaison.json').unlink()
        tandem.write(target/'liaison.json', meta)
        checked_meta, checked_draft = tandem.handoff(target)
        _ensure(checked_meta == meta and checked_draft == draft and current == build_review(**kwargs)
                and decision_raw == _raw(decisions), 'Sources ou décision modifiées pendant le passage')
        tandem.write(stage/'mission-recommandations.json', reviewed)
        return {'mission_id': mission, 'candidate_options': len(suggestions), 'runtime_admitted': False,
                'automatic_curriculum_approval': False, 'draft': 'liaison-mission/teacher-draft.json',
                'handoff': 'liaison-mission', 'publication_authorized': False}
    return tandem.new_dir(out, _roots(kwargs) + [kamel], write)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    for command in ('plan','check','handoff'):
        s = sub.add_parser(command)
        for key in ('coverage','graph','kontexte','quebec','kompose','akor','out'):
            s.add_argument('--'+key, type=Path, required=True)
        if command in ('check','handoff'):
            s.add_argument('--plan', type=Path, required=True)
            s.add_argument('--decisions', type=Path, required=True)
        if command == 'handoff':
            s.add_argument('--mission', required=True)
            s.add_argument('--kamel', type=Path)
            s.add_argument('--confirm', action='store_true')
    args = vars(p.parse_args(argv)); cmd=args.pop('command')
    try:
        result = {'plan': prepare_review, 'check': check_review, 'handoff': prepare_handoff}[cmd](**args)
    except (ValueError, KeyError, OSError, TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print('Revue privée uniquement. Aucun curriculum, accès ou droit de publication créé.')


if __name__ == '__main__':
    main()
