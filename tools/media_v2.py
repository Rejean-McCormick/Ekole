#!/usr/bin/env python3
"""Résolution des illustrations existantes, sélection SHA-256 et revue privée.

Ne génère ni ne publie aucun média. Ne modifie aucune source. Réutilise le
contrat visuel du moteur et les arborescences propriétaires d'Iconik/Atelier.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import io
import json
import os
import re
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

# Moteur existant; le script est installé dans Ekole/tools.
if str(Path(__file__).resolve().parents[1]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import visuals

try:
    from PIL import Image
except ImportError:
    Image = None

PACKS = {'primaire-qc':'ecole-quebec', 'ecole-pastorale':'ecole-pastorale'}
TOKEN = re.compile(r'[a-z0-9][a-z0-9-]{0,79}\Z')
SLOT = re.compile(r'[a-zA-Z_][a-zA-Z0-9_]{0,39}\Z')
SHA = re.compile(r'[0-9a-f]{64}\Z')
EXTENSIONS = {'.png':'png', '.jpg':'jpeg', '.jpeg':'jpeg', '.webp':'webp'}
PRIVATE_POLICY = 'PRIVATE_REVIEW_NEVER_PUBLISH'
MAX_PLAN = 32 * 1024 * 1024
MAX_PIXELS = 50_000_000


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def safe(path, root, file=False):
    """Refuse les symlinks/jonctions traversés, pas seulement le dernier nom."""
    try:
        path.relative_to(root)
        if not path.resolve().is_relative_to(root.resolve()):
            return False
        for node in (path, *path.parents):
            if node.is_symlink() or (hasattr(node, 'is_junction') and node.is_junction()):
                return False
            if node == root:
                return path.is_file() if file else path.is_dir()
    except (OSError, ValueError):
        return False
    return False


def read_json(path, root):
    if not safe(path,root,True) or path.stat().st_size > MAX_PLAN:
        raise ValueError('JSON absent ou chemin interdit : '+path.name)
    return json.loads(path.read_text(encoding='utf-8-sig'))


def bank_states(bank_roots, pack):
    found = []
    for base in bank_roots:
        base = Path(base).absolute()
        if base.is_symlink():
            raise ValueError('Une banque symbolique est interdite.')
        # Dossier de données direct, dépôt Atelier, dépôt Iconik compatible.
        possible = ([base] if base.name.casefold() == pack else []) + [
            base/'donnees'/pack, base/'compat'/'ekole'/'donnees'/pack]
        for state in possible:
            if safe(state,base) and state.resolve() not in found:
                found.append(state.resolve())
    return found


def owner_layout(parts):
    """Reconnaît les collections, productions historiques et grades fixes.

    Retourne (origine, collection/version, thème, discipline, cours, slot,
    répertoire d'état). Les noms seuls hors contrat ne sont pas des liens.
    """
    if len(parts) < 5: return None
    i=len(parts)-5
    lane,theme,disc,cid,filename=parts[i:]
    prefix=parts[:i]
    if lane not in ('lots','-lots','validations'): return None
    if not all(TOKEN.fullmatch(s) for s in (theme,disc,cid.casefold())): return None
    if not prefix:
        origin,variant='production_historique','default'
    elif len(prefix)==2 and prefix[0]=='collections' and TOKEN.fullmatch(prefix[1]):
        origin,variant='collection',prefix[1]
    elif len(prefix)==2 and prefix[0]=='comparaisons' and TOKEN.fullmatch(prefix[1]):
        origin,variant='comparaison',prefix[1]
    elif (len(prefix) in (4,5) and prefix[0]=='qualites'
          and prefix[1] in {'g1','g2','g3','g4','g5'}
          and prefix[2]=='versions' and re.fullmatch(r'[0-9a-f]{16}',prefix[3])
          and (len(prefix)==4 or prefix[4] in {'recraft-v4-1','nano-banana-pro'})):
        origin,variant='qualite_versionnee','/'.join(prefix[1:])
    else:
        return None
    return origin,variant,theme,disc,cid,filename,tuple(prefix),lane


def inspect_raster(path, root):
    """Contrôle taille, format réel, dimensions, puis décodage complet si possible."""
    if not safe(path,root,True):
        raise ValueError('Fichier hors périmètre')
    if not 30 <= path.stat().st_size <= visuals.MAX_BYTES:
        raise ValueError('Taille invalide')
    with path.open('rb') as f:
        raw=f.read(visuals.MAX_BYTES+1)
    if not 30 <= len(raw) <= visuals.MAX_BYTES:
        raise ValueError('Taille invalide')
    try:
        fmt,w,h=visuals.image_info(raw)
    except Exception as exc:
        raise ValueError('En-tête raster invalide') from exc
    if path.suffix.lower() not in EXTENSIONS or EXTENSIONS[path.suffix.lower()]!=fmt:
        raise ValueError('Extension et MIME réel divergent')
    if w*h>MAX_PIXELS: raise ValueError('Trop de pixels')
    decoded=False
    if Image is not None:
        try:
            with Image.open(io.BytesIO(raw)) as img:
                if img.size!=(w,h) or getattr(img,'n_frames',1)!=1:
                    raise ValueError('Raster animé ou dimensions incohérentes')
                img.verify()
            with Image.open(io.BytesIO(raw)) as img:
                img.load()
            decoded=True
        except Exception as exc:
            raise ValueError('Décodage raster invalide') from exc
    return raw,dict(sha256=digest(raw),size=len(raw),format=fmt,mime=visuals.MIMES[fmt],
                    dimensions=[w,h],decoded=decoded)


def read_marker(path,root):
    if not path.exists(): return None
    if not safe(path,root,True) or path.stat().st_size>256: return 'INVALID'
    try: value=path.read_text(encoding='ascii').strip().lower()
    except (OSError,UnicodeError): return 'INVALID'
    return value if SHA.fullmatch(value) else 'INVALID'


def walk_files(root):
    for directory,dirs,files in os.walk(root,followlinks=False):
        d=Path(directory)
        dirs[:]=sorted(n for n in dirs if not n.startswith('.') or n=='.tous-les-themes')
        dirs[:]=[n for n in dirs if safe(d/n,root)]
        for name in sorted(files):
            p=d/name
            if safe(p,root,True):
                yield p


def inventory(pack_root,bank_roots=(),theme=None):
    """Rapport lisible, déterministe; pas d'écriture ni de qualification."""
    report,_= _inventory(Path(pack_root),bank_roots,theme)
    return report


def _inventory(pack_root,bank_roots,theme,scene_keys=None):
    # V3: targeted revalidation for staging/comparison. Read all owner declarations
    # and plans, but decode only requested scenes. No stale report substitutes for
    # physical raster or validation-marker checks.
    selected_keys=frozenset(scene_keys) if scene_keys is not None else None
    def wanted(key):
        return (theme is None or key[2]==theme) and (selected_keys is None or key in selected_keys)
    pack_root=Path(pack_root).absolute()
    pack=read_json(pack_root/'pack.json',pack_root)
    pack_id=pack.get('id')
    if pack_id not in PACKS or pack.get('format')!='ekole.content-pack/0.1':
        raise ValueError('Pack Québec/Pastorale non reconnu.')
    if theme is not None and theme!='canonique' and not TOKEN.fullmatch(theme):
        raise ValueError('Thème invalide')
    course_ids={}
    for row in pack['cours']:
        cid=row.get('id','')
        if not TOKEN.fullmatch(cid.casefold()) or cid.casefold() in course_ids:
            raise ValueError('ID de cours invalide/ambigu')
        course_ids[cid.casefold()]=cid
    slots={}
    for cid in course_ids.values():
        mf=pack_root/'kristals'/cid/'experience'/'RESSOURCES_VISUELLES.json'
        if not mf.exists():continue
        # Validate containment, then reuse Ekole declaration parser.
        read_json(mf,pack_root)
        for slot,item in visuals.entries(pack_root,cid).items():
            if not SLOT.fullmatch(slot):raise ValueError('Slot hors contrat')
            slots[(cid,slot)]={'declaration':'manifest_pack','placement':item.get('placement',''),
                'alt':item.get('texte_alternatif','')}
    states=bank_states(bank_roots,PACKS[pack_id])
    bank_labels={p:'bank-'+str(i+1) for i,p in enumerate(states)}
    sources={'pack':pack_root,**{label:p for p,label in bank_labels.items()}}
    scene_plans={}
    scene_alts={}
    plan_details={}
    markers={}
    candidates={}
    invalid_candidates=[]
    warnings=[]
    bank_files={}
    for state in states:
        label=bank_labels[state]
        files=list(walk_files(state))
        bank_files[state]=files
        for file in files:
            if file.name.startswith('PLAN-') and file.suffix.lower()=='.csv':
                rel=file.relative_to(state).parts
                # PLAN must be directly in a theme directory of a recognized lot.
                if len(rel)<3 or rel[-3] not in ('lots','-lots'):continue
                origin_probe=owner_layout((*rel[:-3],rel[-3],'test','test','test','test.webp'))
                if not origin_probe:continue
                if file.stat().st_size>MAX_PLAN:
                    warnings.append({'source':label,'path':file.relative_to(state).as_posix(),'reason':'PLAN_TROP_GRAND'});continue
                try:
                    with file.open(encoding='utf-8-sig',newline='') as f:
                        for row in csv.DictReader(f,delimiter=';'):
                            th,disc,cid,slot=(row.get(x,'') or '' for x in ('theme','discipline','cours_id','slot'))
                            actual=course_ids.get(cid.casefold())
                            if not (actual and TOKEN.fullmatch(th) and TOKEN.fullmatch(disc) and SLOT.fullmatch(slot)):
                                continue
                            if rel[-2] not in ('.tous-les-themes',th):continue
                            # CSV path is descriptive; must point exactly to its stated scene.
                            if (row.get('sortie') or '').replace('\\','/')!=f'lots/{th}/{disc}/{cid}/{slot}.webp':
                                continue
                            key=(actual,slot,th)
                            if (actual,slot) not in slots:
                                # Pastorale uses a separate owner profile; never fabricate a manifest.
                                if slot not in ('concept','situation'):continue
                                slots[(actual,slot)]={'declaration':'plan_proprietaire_seulement',
                                    'placement':'decouvrir' if slot=='concept' else 'explorer','alt':''}
                            scene_plans.setdefault(key,set()).add((label,file.relative_to(state).as_posix()))
                            origin=origin_probe[:2]
                            jobkey=(label,origin,th,disc,cid.casefold(),slot)
                            detail=plan_details.setdefault(jobkey,{'prompt_hashes':set(),'alts':set()})
                            if row.get('prompt_final'):detail['prompt_hashes'].add(digest(row['prompt_final'].encode('utf-8')))
                            if row.get('alt_propose'):
                                detail['alts'].add(row['alt_propose'])
                                scene_alts.setdefault(key,set()).add(row['alt_propose'])
                            if slots[(actual,slot)]['declaration']=='plan_proprietaire_seulement' and not slots[(actual,slot)]['alt']:
                                slots[(actual,slot)]['alt']=row.get('alt_propose','')
                except (OSError,UnicodeError,csv.Error) as exc:
                    warnings.append({'source':label,'path':file.relative_to(state).as_posix(),'reason':type(exc).__name__})
            elif file.suffix=='.sha256':
                parts=owner_layout(file.relative_to(state).parts)
                if parts and parts[-1]=='validations':
                    origin,variant,th,disc,cid,fn,prefix,lane=parts
                    actual=course_ids.get(cid.casefold())
                    if actual and SLOT.fullmatch(file.stem):
                        key=(actual,file.stem,th)
                        markers.setdefault(key,set()).add((label,file.relative_to(state).as_posix(),'validation_image'))

            elif file.suffix=='.prompt-sha256':
                parts=owner_layout(file.relative_to(state).parts)
                if parts and parts[-1] in ('lots','-lots'):
                    origin,variant,th,disc,cid,fn,prefix,lane=parts
                    actual=course_ids.get(cid.casefold())
                    if actual and SLOT.fullmatch(file.stem):
                        key=(actual,file.stem,th)
                        markers.setdefault(key,set()).add((label,file.relative_to(state).as_posix(),'version_prompt'))

    def add(path,root,key,source,origin,variant,disc='',validation=None,prompt=None,portal_record=None):
        if not wanted(key):return
        rel=path.relative_to(root).as_posix()
        row={'source':source,'path':rel,'origin':origin,'variant':variant,'discipline':disc,
             'course_id':key[0],'slot':key[1],'theme':key[2]}
        try:
            raw,meta=inspect_raster(path,root)
            row.update(meta)
            row['owner_image_validation']='ABSENT'
            if validation is not None:
                row['owner_image_validation']='SHA256_CONCORDE' if validation==meta['sha256'] else 'SHA256_DIVERGENT'
            row['prompt_version']=prompt or 'NON_ETABLIE'
            row['portal_review']=portal_record or 'NON_ETABLIE'
            row['eligible_private_staging']=bool(meta['decoded'] and validation != 'INVALID' and
                row['owner_image_validation']!='SHA256_DIVERGENT' and prompt!='DIVERGENTE')
            row['candidate_id']=digest(json.dumps([pack_id,key,source,rel,meta['sha256']],ensure_ascii=False,separators=(',',':')).encode())
            candidates.setdefault(key,[]).append(row)
        except (OSError,ValueError) as exc:
            row.update({'state':'RASTER_INVALIDE','reason':str(exc),'eligible_private_staging':False})
            invalid_candidates.append(row)

    # Pack: canonique et variantes à leur chemin propriétaire, sans déduire une validation de la présence.
    for cid,slot in slots:
        if not wanted((cid,slot,'canonique')):continue
        images=pack_root/'kristals'/cid/'experience'/'images'
        for ext in EXTENSIONS:
            p=images/(slot+ext)
            if safe(p,pack_root,True):
                record=None
                try:
                    review_file=visuals.review_path(pack_root,cid)
                    if review_file.exists() and not safe(review_file,pack_root,True):
                        record='INVALID'
                    else:
                        review=visuals.review(pack_root,cid).get('published',{}).get(slot)
                        if review:
                            record=review.get('sha256','INVALID') if review.get('file_name')==p.name else 'INVALID'
                except (OSError,ValueError):record='INVALID'
                add(p,pack_root,(cid,slot,'canonique'),'pack','canonique','default',validation=record,
                    portal_record='REVUE_CANONIQUE_A_VERIFIER' if record else None)
    theme_root=pack_root/'publications'/'visuels-themes'
    if safe(theme_root,pack_root):
        for p in walk_files(theme_root):
            rel=p.relative_to(theme_root).parts
            if len(rel)!=3 or not TOKEN.fullmatch(rel[0]) or p.suffix.lower() not in EXTENSIONS:continue
            th,cid,fn=rel
            if not wanted((cid,p.stem,th)):continue
            if (cid,p.stem) in slots and (slots[(cid,p.stem)]['declaration']=='manifest_pack' or (cid,p.stem,th) in scene_plans):
                # Existing owner placement is not itself a hash-bound review.
                record=None
                ip=theme_root/'atelier-publications.json'
                if pack_id=='ecole-pastorale' and ip.exists():
                    try:
                        for candidate in read_json(ip,pack_root).get('images',{}).values():
                            if candidate.get('course')==cid and candidate.get('theme')==th and candidate.get('slot')==p.stem:
                                record=candidate.get('sha256','INVALID');break
                    except (OSError,ValueError,AttributeError):record='INVALID'
                add(p,pack_root,(cid,p.stem,th),'pack','variante_portail','default',validation=record,
                    portal_record='TRACE_PORTAIL_A_VERIFIER' if record else 'PLACEMENT_PORTAIL_SEULEMENT')
    # Iconik/Atelier: strict layout and owner slot/plan identity.
    for state,files in bank_files.items():
        label=bank_labels[state]
        for p in files:
            if p.suffix.lower() not in EXTENSIONS:continue
            parts=owner_layout(p.relative_to(state).parts)
            if not parts:continue
            origin,variant,th,disc,cid,filename,prefix,lane=parts
            actual=course_ids.get(cid.casefold())
            if lane=='validations' or not actual or (actual,p.stem) not in slots:continue
            key=(actual,p.stem,th)
            if not wanted(key):continue
            # Québec course ID encodes discipline. Pastorale branch is explicit.
            expected=actual.split('-')[2] if pack_id=='primaire-qc' else ('foi' if '-FOI-' in actual else 'message')
            if disc!=expected:
                continue
            if slots[(actual,p.stem)]['declaration']!='manifest_pack' and key not in scene_plans:continue
            mark=state.joinpath(*prefix,'validations',th,disc,cid,p.stem+'.sha256')
            val=read_marker(mark,state)
            pm=read_marker(p.with_suffix('.prompt-sha256'),state)
            detail=plan_details.get((label,(origin,variant),th,disc,cid.casefold(),p.stem),{})
            expected_hashes=detail.get('prompt_hashes',set())
            # Current-grade version uses 16 hex chars of prompt SHA-256 by owner contract.
            if origin=='qualite_versionnee':
                version=prefix[3]
                prompt='CONCORDE_VERSION' if pm and pm!='INVALID' and pm[:16]==version else ('DIVERGENTE' if pm else 'NON_ETABLIE')
            elif pm:
                prompt='CONCORDE_PLAN' if pm in expected_hashes else ('DIVERGENTE' if expected_hashes or pm=='INVALID' else 'NON_ETABLIE')
            else:prompt='NON_ETABLIE'
            add(p,state,key,label,origin,variant,disc,val,prompt)

    invalid_keys={(r['course_id'],r['slot'],r['theme']) for r in invalid_candidates}
    all_keys=set(candidates)|set(scene_plans)|set(markers)|invalid_keys|{(cid,slot,'canonique') for cid,slot in slots if slots[(cid,slot)]['declaration']=='manifest_pack'}
    all_keys={key for key in all_keys if wanted(key)}
    rows=[]
    for key in sorted(all_keys):
        cid,slot,th=key
        if (cid,slot) not in slots:continue
        cs=sorted(candidates.get(key,[]),key=lambda c:(c['source'],c['path']))
        signatures={c['sha256'] for c in cs if c['eligible_private_staging']}
        if cs:
            state=('AMBIGU_SELECTION_EXPLICITE' if len(signatures)>1 else
                   'CANDIDAT_A_REVOIR' if signatures else 'RASTER_NON_QUALIFIE')
        else:
            state=('RASTER_INVALIDE' if key in invalid_keys else
                   'PLAN_OU_TRACE_SANS_RASTER' if scene_plans.get(key) or markers.get(key) else 'ABSENT_CHEMINS_INSPECTES')
        attrs=dict(slots[(cid,slot)])
        if attrs['declaration']=='plan_proprietaire_seulement':
            alts=scene_alts.get(key,set())
            attrs['alt']=next(iter(alts)) if len(alts)==1 else ''
            attrs['alt_review_required']=len(alts)!=1
        rows.append({'course_id':cid,'slot':slot,'theme':th,**attrs,'state':state,
            'plan_count':len(scene_plans.get(key,set())),'marker_count':len(markers.get(key,set())),
            'distinct_staging_hashes':len(signatures),'candidates':cs})
    report={'format':'ekole.media-resolution/2','policy':PRIVATE_POLICY,'pack_id':pack_id,
            'theme_filter':theme,'courses':len(course_ids),'declared_slots':sum(x['declaration']=='manifest_pack' for x in slots.values()),
            'plan_only_slots':sum(x['declaration']!='manifest_pack' for x in slots.values()),
            'banks':len(states),'decoder_available':Image is not None,'publication_authorized':False,
            'summary':dict(Counter(x['state'] for x in rows)),
            'physical_candidates':sum(len(x['candidates']) for x in rows),'invalid_candidates':invalid_candidates,
            'warnings':warnings,'rows':rows,
            'selection_template':{'format':'ekole.media-private-selection/2','pack_id':pack_id,
                                  'theme_filter':theme,'decision':PRIVATE_POLICY,'choices':[]}}
    return report,sources


def output_guard(path,roots):
    """Aucun écrit dans moteur, pack, banques, ni leur arborescence publique."""
    p=Path(path).absolute()
    # resolve existing parents and reject symlinks (including junctions on newer Python).
    for node in (p,*p.parents):
        if node.is_symlink() or (hasattr(node,'is_junction') and node.is_junction()):
            raise ValueError('Sortie via lien symbolique interdite')
    for root in roots:
        if p.resolve().is_relative_to(Path(root).resolve()):
            raise ValueError('La revue doit être hors des sources et portails.')
    if any(part.casefold() in {'publications','site','enseignant-app','dist','public','web'} for part in p.parts):
        raise ValueError('Sortie publique ou de déploiement interdite')
    return p


def save_json(path,obj):
    with Path(path).open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')


def stage(pack_root,bank_roots,selection,output_dir):
    if (not isinstance(selection,dict) or selection.get('format')!='ekole.media-private-selection/2'
        or selection.get('decision')!=PRIVATE_POLICY):
        raise ValueError('Sélection privée explicite requise')
    choices=selection.get('choices')
    if not isinstance(choices,list) or not choices or len(choices)>2048:
        raise ValueError('Entre 1 et 2048 choix explicites requis')
    scene_keys=set()
    for choice in choices:
        if not isinstance(choice,dict):raise ValueError('Choix invalide')
        cid,slot,theme=(choice.get(k) for k in ('course_id','slot','theme'))
        if not (all(isinstance(v,str) for v in (cid,slot,theme)) and TOKEN.fullmatch(cid.casefold())
                and SLOT.fullmatch(slot) and TOKEN.fullmatch(theme)):
            raise ValueError('Identité de scène invalide')
        if selection.get('theme_filter') is not None and selection['theme_filter']!=theme:
            raise ValueError('Sélection hors thème')
        key=(cid,slot,theme)
        if key in scene_keys:raise ValueError('Choix multiples pour une même scène')
        scene_keys.add(key)
    if Image is None:raise ValueError('Décodage complet requis : Pillow non disponible')
    report,sources=_inventory(Path(pack_root),bank_roots,selection.get('theme_filter'),scene_keys)
    if report['pack_id']!=selection.get('pack_id'):raise ValueError('Sélection d’un autre pack')
    indexed={c['candidate_id']:(r,c) for r in report['rows'] for c in r['candidates']}
    prepared=[]
    scenes=set()
    for choice in choices:
        if not isinstance(choice,dict):raise ValueError('Choix invalide')
        if not isinstance(choice.get('candidate_id'),str) or choice['candidate_id'] not in indexed:
            raise ValueError('Candidat absent ou modifié depuis inventaire')
        row,c=indexed[choice['candidate_id']]
        key=(c['course_id'],c['slot'],c['theme'])
        if key in scenes:raise ValueError('Choix multiples pour une même scène')
        scenes.add(key)
        if (choice.get('sha256')!=c['sha256'] or choice.get('course_id')!=key[0]
            or choice.get('slot')!=key[1] or choice.get('theme')!=key[2]):
            raise ValueError('Identité ou SHA-256 de sélection divergents')
        if not c['eligible_private_staging']:raise ValueError('Candidat non qualifié pour revue privée')
        root=sources[c['source']]
        p=root/c['path']
        raw,meta=inspect_raster(p,root)
        if meta['sha256']!=c['sha256'] or not meta['decoded']:
            raise ValueError('Image modifiée pendant la sélection')
        # Keep only paths privately in memory; copy and reverify each file below.
        # Avoid loading a whole batch of large rasters into RAM.
        prepared.append((row,c,root,p))
    output_dir=output_guard(output_dir,[Path(__file__).resolve().parents[1],pack_root,*bank_roots,*sources.values()])
    if output_dir.exists():raise FileExistsError('Dossier de revue existe déjà')
    output_dir.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix='.ekole-private-',dir=output_dir.parent))
    records=[]
    try:
        (tmp/'images').mkdir()
        for i,(row,c,root,p) in enumerate(prepared,1):
            raw,meta=inspect_raster(p,root)
            if meta['sha256']!=c['sha256'] or not meta['decoded']:
                raise ValueError('Image modifiée pendant la copie')
            name=f'images/{i:04d}-{c["sha256"][:16]}.{visuals.EXTS[c["format"]]}'
            (tmp/name).write_bytes(raw)
            records.append({**c,'staged_file':name,'placement':row['placement'],'alt':row['alt'],
                            'declaration':row['declaration'],'status':'COPIE_PRIVEE_A_REVOIR','published':False})
        manifest={'format':'ekole.media-private-stage/2','policy':PRIVATE_POLICY,'pack_id':report['pack_id'],
                  'publication_authorized':False,'items':records}
        save_json(tmp/'manifest.json',manifest)
        esc=lambda v:html.escape(str(v),quote=True)
        cards=[]
        for c in records:
            cards.append(f'<article><img src="{esc(c["staged_file"])}" alt="{esc(c["alt"])}" loading="lazy">'
                         f'<div><h2>{esc(c["course_id"])} — {esc(c["slot"])}</h2><p>{esc(c["theme"])} · {esc(c["variant"])}'
                         f' · {esc(c["placement"])}</p><p>{esc(c["alt"])}</p><small>SHA-256 : {esc(c["sha256"])}</small>'
                         f'<p>À revoir : illustration, exactitude et placement. Non publiée.</p></div></article>')
        (tmp/'index.html').write_text('<!doctype html><html lang="fr"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\' file:; style-src \'unsafe-inline\'">'
            '<title>Ekole — revue privée des illustrations</title><style>body{font:16px system-ui;margin:2rem;max-width:72rem}'
            'article{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1.5rem;padding:1rem 0;border-bottom:1px solid #bbb}'
            'img{width:100%;height:auto;object-fit:contain;max-height:26rem}small{overflow-wrap:anywhere}'
            '@media(max-width:650px){article{grid-template-columns:1fr}}</style>'
            '<h1>Revue privée Ekole</h1><p>Copies locales, non publiées. La revue pédagogique et les droits éditoriaux restent à valider.</p>'
            +''.join(cards)+'</html>',encoding='utf-8')
        # Publish the private staging directory as one completed unit; refuse existing output.
        if output_dir.exists():raise FileExistsError('Dossier de revue existe déjà')
        os.rename(tmp,output_dir)
    except BaseException:
        shutil.rmtree(tmp,ignore_errors=True)
        raise
    return manifest


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('inventory','stage'))
    p.add_argument('--pack-root',type=Path,required=True)
    p.add_argument('--bank',type=Path,action='append',default=[])
    p.add_argument('--theme')
    p.add_argument('--output',type=Path)
    p.add_argument('--selection',type=Path)
    p.add_argument('--output-dir',type=Path)
    a=p.parse_args(argv)
    try:
        if a.action=='inventory':
            if a.output is None: raise ValueError('--output requis')
            report=inventory(a.pack_root,a.bank,a.theme)
            out=output_guard(a.output,[Path(__file__).resolve().parents[1],a.pack_root,*a.bank])
            out.parent.mkdir(parents=True,exist_ok=True)
            save_json(out,report)
            print(json.dumps({k:report[k] for k in ('pack_id','courses','declared_slots','plan_only_slots','banks','physical_candidates','summary','decoder_available')},ensure_ascii=False,indent=2))
        else:
            if a.selection is None or a.output_dir is None:raise ValueError('--selection et --output-dir requis')
            if a.selection.stat().st_size>MAX_PLAN:raise ValueError('Sélection trop grande')
            selection=json.loads(a.selection.read_text(encoding='utf-8-sig'))
            if a.theme is not None and selection.get('theme_filter')!=a.theme:
                raise ValueError('Thème différent de la sélection')
            manifest=stage(a.pack_root,a.bank,selection,a.output_dir)
            print(f'{len(manifest["items"])} illustration(s) copiée(s) en revue privée. Aucune publication.')
        return 0
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print('REFUS : '+str(exc),file=sys.stderr)
        return 2


if __name__=='__main__':
    raise SystemExit(main())
