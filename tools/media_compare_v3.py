#!/usr/bin/env python3
"""Galerie privée de comparaison, sur rasters réellement revalidés par media_v2.

Aucune sélection n'est imposée: le navigateur génère une sélection V2 explicite
à partir des boutons radio choisis par l'opérateur. Aucun fichier source modifié.
"""
from __future__ import annotations
import argparse, hashlib, html, json, os, shutil, sys, tempfile
from pathlib import Path
from collections import defaultdict

try:
    from . import media_v2 as m
except ImportError:
    import media_v2 as m


def key(row):
    return tuple(row[k] for k in ('course_id','slot','theme'))


def eligible_hashes(row):
    return {c['sha256'] for c in row['candidates'] if c.get('eligible_private_staging') is True}


def _ordered_candidates(row):
    by_hash=defaultdict(list)
    for c in row['candidates']:
        if c.get('eligible_private_staging') is True:
            by_hash[c['sha256']].append(c)
    # Representatives are copies of IDENTICAL bytes, not a judgement of art.
    def order(c):
        return (c.get('owner_image_validation')!='SHA256_CONCORDE',
                c.get('prompt_version') not in ('CONCORDE_PLAN','CONCORDE_VERSION'),
                c.get('source')!='pack',c['candidate_id'])
    return [min(by_hash[h],key=order) for h in sorted(by_hash)]


def compare(pack_root,bank_roots,report,output_dir,*,theme=None,course=None,offset=0,limit=24,mode='ambiguities'):
    if not isinstance(report,dict) or report.get('format')!='ekole.media-resolution/2' or report.get('policy')!=m.PRIVATE_POLICY or report.get('publication_authorized') is not False:
        raise ValueError('Inventaire privé V2 attendu')
    if (type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=100):
        raise ValueError('Limit 1..100 et offset >= 0 requis')
    if mode not in ('ambiguities','eligible'):raise ValueError('Mode inconnu')
    if m.Image is None:raise ValueError('Pillow requis pour revalider les rasters')
    rows={}
    for row in report['rows']:
        k=key(row)
        if k in rows:raise ValueError('Scène dupliquée')
        rows[k]=row
    wanted=sorted(k for k,r in rows.items()
        if (theme is None or k[2]==theme) and (course is None or k[0]==course)
        and len(eligible_hashes(r)) >= (2 if mode=='ambiguities' else 1))
    selected=wanted[offset:offset+limit]
    if not selected:raise ValueError('Aucune scène à comparer dans ce lot')
    if sum(len(eligible_hashes(rows[k])) for k in selected)>512:
        raise ValueError('Lot trop volumineux: réduire --limit')
    pack_root=Path(pack_root)
    bank_roots=tuple(map(Path,bank_roots))
    out=m.output_guard(output_dir,[Path(__file__).resolve().parents[1],pack_root,*bank_roots])
    if out.exists():raise FileExistsError('Sortie de comparaison existe déjà')
    # Recheck all scene candidates in current physical sources. No report-only trust.
    fresh,sources=m._inventory(pack_root,bank_roots,report.get('theme_filter'),selected)
    if fresh['pack_id']!=report['pack_id']:raise ValueError('Inventaire d’un autre pack')
    index={key(row):row for row in fresh['rows']}
    prepared=[]
    for k in selected:
        old=rows[k]
        new=index.get(k)
        # Refuse changed candidate set, changed paths/IDs, or changed eligible status.
        ident=lambda r:sorted((c['candidate_id'],c['sha256'],c['eligible_private_staging']) for c in r['candidates'])
        if not new or ident(new)!=ident(old):
            raise ValueError('Sources modifiées depuis inventaire; refaire media : '+ '/'.join(k))
        prepared.append((new,_ordered_candidates(new)))
    out=m.output_guard(out,[*sources.values()])
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix='.ekole-compare-',dir=out.parent))
    records=[]
    esc=lambda v:html.escape(str(v),quote=True)
    blocks=[]
    copied={}
    try:
        (tmp/'images').mkdir()
        for row,candidates in prepared:
            k=key(row)
            cards=[]
            for c in candidates:
                root=sources[c['source']]; p=root/c['path']
                raw,meta=m.inspect_raster(p,root)
                if meta['sha256']!=c['sha256'] or not meta['decoded']:
                    raise ValueError('Raster changé avant copie')
                # Deduplicate copied files across scenes by exact bytes only.
                name=copied.get(c['sha256'])
                if name is None:
                    name=f'images/{c["sha256"]}.{m.visuals.EXTS[c["format"]]}'
                    (tmp/name).write_bytes(raw);copied[c['sha256']]=name
                choice={f:c[f] for f in ('course_id','slot','theme','candidate_id','sha256')}
                records.append({**c,'staged_file':name,'published':False})
                desc=f'{c["source"]} · {c["variant"]} · {c["owner_image_validation"]} · {c["prompt_version"]}'
                alt=row.get('alt') or 'Illustration à vérifier'
                cards.append(f'<label class="choice"><img src="{esc(name)}" alt="{esc(alt)}" loading="lazy">'
                    f'<span><input type="radio" name="{esc("/".join(k))}" data-choice="{esc(json.dumps(choice,ensure_ascii=False))}"> '
                    f'{esc(desc)}</span><small>SHA-256 : {esc(c["sha256"])}</small></label>')
            blocks.append(f'<fieldset><legend>{esc(k[0])} · {esc(k[1])} · {esc(k[2])}</legend>'
                f'<p>{esc(row.get("alt") or "Texte alternatif à revoir")}</p><div class="choices">'
                +''.join(cards)+'</div><label><input type="radio" name="'+esc('/'.join(k))+'" checked> Aucune décision pour cette scène</label></fieldset>')
        metadata=dict(format='ekole.media-private-comparison/3',policy=m.PRIVATE_POLICY,
             pack_id=fresh['pack_id'],publication_authorized=False,theme_filter=report.get('theme_filter'),
             total_filtered_scenes=len(wanted),offset=offset,scenes=len(selected),
             next_offset=offset+len(selected) if offset+len(selected)<len(wanted) else None,
             physical_copies=len(copied),items=records)
        m.save_json(tmp/'manifest.json',metadata)
        selection={'format':'ekole.media-private-selection/2','pack_id':fresh['pack_id'],'theme_filter':report.get('theme_filter'),
                   'decision':m.PRIVATE_POLICY,'choices':[]}
        selection_json=json.dumps(selection,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
        script='''const template=JSON.parse(document.getElementById('template').textContent);
const selected=()=>Array.from(document.querySelectorAll('input[data-choice]:checked')).map(e=>JSON.parse(e.dataset.choice));
const stat=()=>{document.getElementById('count').textContent=selected().length+' choix explicites';document.getElementById('export').disabled=!selected().length;};
document.addEventListener('change',stat);stat();
document.getElementById('export').addEventListener('click',()=>{const obj={...template,choices:selected()};if(!obj.choices.length)return;const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='selection-'+template.pack_id+'-comparaison.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});'''
        (tmp/'index.html').write_text('''<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>Ékole — comparaison privée</title><style>body{font:16px system-ui;max-width:100rem;margin:0 auto;padding:1.2rem;color:#18212c;background:#f7f8fa}
header{position:sticky;top:0;background:#f7f8faef;padding:1rem 0;z-index:2}button{font:inherit;padding:.7rem 1rem;border:0;border-radius:.45rem;color:white;background:#165e44}button:disabled{opacity:.4}
fieldset{border:1px solid #cfd8df;border-radius:.65rem;padding:1rem;margin:1rem 0;background:white}legend{font-weight:700}.choices{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,18rem),1fr));gap:1rem}.choice{display:flex;flex-direction:column;gap:.6rem;border:1px solid #d0d8df;padding:.7rem;border-radius:.4rem}.choice img{width:100%;height:15rem;object-fit:contain;background:#f0f2f4}.choice:has(input:checked){outline:3px solid #165e44}.choice small{overflow-wrap:anywhere;color:#55636f}</style>
<header><h1>Comparaison privée — Ékole</h1><p>Choisir uniquement après examen visuel et pédagogique; aucune publication.</p><button id="export" disabled>Exporter les choix privés</button> <span id="count">0 choix</span></header>'''+
            ''.join(blocks)+f'<script type="application/json" id="template">{selection_json}</script><script>{script}</script></html>',encoding='utf-8')
        if out.exists():raise FileExistsError('Dossier de comparaison déjà présent')
        os.rename(tmp,out)
    except BaseException:
        shutil.rmtree(tmp,ignore_errors=True);raise
    return {k:v for k,v in metadata.items() if k!='items'}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pack-root',type=Path,required=True);p.add_argument('--bank',type=Path,action='append',default=[])
    p.add_argument('--report',type=Path,required=True);p.add_argument('--output-dir',type=Path,required=True)
    p.add_argument('--theme');p.add_argument('--course');p.add_argument('--limit',type=int,default=24);p.add_argument('--offset',type=int,default=0)
    p.add_argument('--mode',choices=['ambiguities','eligible'],default='ambiguities')
    a=p.parse_args(argv)
    try:
        if a.report.stat().st_size>m.MAX_PLAN:raise ValueError('Rapport trop volumineux')
        r=json.loads(a.report.read_text(encoding='utf-8-sig'))
        print(json.dumps(compare(a.pack_root,a.bank,r,a.output_dir,theme=a.theme,course=a.course,offset=a.offset,limit=a.limit,mode=a.mode),ensure_ascii=False,indent=2));return 0
    except (OSError,ValueError,TypeError,KeyError) as e:
        print('REFUS : '+str(e),file=sys.stderr);return 2


if __name__=='__main__':raise SystemExit(main())
