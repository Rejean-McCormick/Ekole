#!/usr/bin/env python3
"""Build a private, offline V3 teacher review dashboard from explicit V2/V3 JSON reports.

Only the given JSON files are read. No media, databases, owners, servers, or
network are opened. The HTML is a new private file, not a publication. Explicit
browser choices export the existing V2 private selection contract; V2 must still
re-inventory and verify the actual bytes before making a review gallery.
"""
from __future__ import annotations

import argparse
import base64
import collections
import hashlib
import html
import json
import os
from pathlib import Path
import re
import sys

MAX_REPORT = 64 * 1024 * 1024
PRIVATE_POLICY = "PRIVATE_REVIEW_NEVER_PUBLISH"
HEX64 = re.compile(r"[a-f0-9]{64}\Z")
PACKS = {"quebec": "primaire-qc", "pastorale": "ecole-pastorale"}


def load_json(path: Path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("Rapport régulier requis : " + path.name)
    if path.stat().st_size > MAX_REPORT:
        raise ValueError("Rapport trop volumineux : " + path.name)
    obj = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(obj, dict):
        raise ValueError("Objet JSON requis : " + path.name)
    return obj


def require(obj, fmt):
    if not isinstance(obj, dict) or obj.get("format") != fmt:
        raise ValueError("Format de rapport inconnu : " + fmt)
    return obj


def boolean_false(obj, key):
    if obj.get(key) is not False:
        raise ValueError("Rapport non privé ou statut inconnu : " + key)


def nonempty_text(v, name):
    if not isinstance(v, str) or not v.strip():
        raise ValueError("Champ manquant : " + name)
    return v


def bounded_text(v, limit=12000):
    return str(v)[:limit] if v is not None else ""


def text_fields(obj, *names):
    return {n: bounded_text(obj.get(n)) for n in names}


def dictionary_list(value, name):
    if not isinstance(value, list) or any(not isinstance(x, dict) for x in value):
        raise ValueError("Liste invalide : " + name)
    return value


def candidate_summary(candidate, key, eligible):
    if not isinstance(candidate, dict):
        raise ValueError("Métadonnées de candidat invalides.")
    cand_id = candidate.get("candidate_id")
    image_hash = candidate.get("sha256")
    if not isinstance(cand_id, str) or not HEX64.fullmatch(cand_id):
        raise ValueError("Identifiant de candidat absent ou invalide.")
    if not isinstance(image_hash, str) or not HEX64.fullmatch(image_hash):
        raise ValueError("Empreinte SHA-256 absente ou invalide.")
    if tuple(candidate.get(k) for k in ("course_id", "slot", "theme")) != key:
        raise ValueError("Candidat de scène divergente.")
    if eligible and (candidate.get("decoded") is not True or candidate.get("eligible_private_staging") is not True):
        raise ValueError("Candidat non admissible déclaré dans un groupe.")
    path = bounded_text(candidate.get("path"))
    # Never store a file URL/path in the DOM as a navigable target; only show
    # source labels and the relative path verbatim as text.
    return {
        **text_fields(candidate, "source", "path", "origin", "variant", "owner_image_validation", "prompt_version", "portal_review", "format"),
        "path": path,
        "candidate_id": cand_id,
        "sha256": image_hash,
        "course_id": key[0], "slot": key[1], "theme": key[2],
        "dimensions": candidate.get("dimensions"),
        "size": candidate.get("size"),
        "decoded": candidate.get("decoded") is True,
        "eligible": eligible,
    }


def media_summary(plan, tag):
    require(plan, "ekole.media-recommendations/3")
    boolean_false(plan, "publication_authorized")
    boolean_false(plan, "automatic_selection")
    if plan.get("policy") != PRIVATE_POLICY:
        raise ValueError("Politique de revue non privée.")
    if plan.get("pack_id") != PACKS[tag]:
        raise ValueError("Plan de média d'un autre pack : " + tag)
    result_rows, seen_scenes, seen_ids = [], set(), set()
    for row in dictionary_list(plan.get("rows"), "rows"):
        key = tuple(nonempty_text(row.get(k), k) for k in ("course_id", "slot", "theme"))
        if key in seen_scenes:
            raise ValueError("Scène en double.")
        seen_scenes.add(key)
        groups = []
        for group in dictionary_list(row.get("groups", []), "groups"):
            c = candidate_summary(group.get("candidate"), key, True)
            if c["candidate_id"] != group.get("candidate_id") or c["sha256"] != group.get("sha256"):
                raise ValueError("Groupe de média incohérent.")
            if c["candidate_id"] in seen_ids:
                raise ValueError("Identifiant de candidat en double.")
            seen_ids.add(c["candidate_id"])
            groups.append({**c, "copy_count": int(group.get("copy_count", 1)),
                           "evidence": group.get("evidence", {}),
                           "copies": group.get("copies", []),
                           "excluded_same_hash_count": group.get("excluded_same_hash_count", 0)})
        rec = row.get("recommendation")
        if rec is not None and rec not in {x["candidate_id"] for x in groups}:
            raise ValueError("Recommandation non admissible dans sa scène.")
        # Rejected rows are not eligible for staging. Keep their stated
        # validation evidence as text, never their (possibly absent) URLs.
        rejected = []
        for item in row.get("rejected_candidates", row.get("rejected", [])):
            if not isinstance(item, dict):
                continue
            c = item.get("candidate") if isinstance(item.get("candidate"), dict) else item
            rejected.append({**text_fields(c, "source", "path", "variant", "owner_image_validation",
                                             "prompt_version", "portal_review", "sha256"),
                             "reason": item.get("reason", item.get("reasons", []))})
        result_rows.append({
            **dict(zip(("course_id", "slot", "theme"), key)),
            **text_fields(row, "state", "original_state", "declaration", "placement", "alt"),
            "groups": groups, "recommendation": rec,
            "alt_review_required": row.get("alt_review_required") is True,
            "rationale": row.get("rationale", []),
            "invalid_rasters": row.get("invalid_rasters", []),
            "alternatives": row.get("alternatives", []),
            "rejected": rejected,
        })
    return {
        "pack_id": plan["pack_id"],
        "theme_filter": plan.get("theme_filter"),
        "summary": dict(collections.Counter(row["state"] for row in result_rows)),
        "metrics": plan.get("metrics", {}),
        "rows": result_rows,
        "publication_authorized": False,
    }


def graph_summary(report, nav_qc, nav_pastorale):
    require(report, "ekole.graph-review/2")
    if report.get("pack_id") != PACKS["quebec"]:
        raise ValueError("Graphe hors pack.")
    boolean_false(report.get("audit", {}), "automatic_publication")
    nodes = report.get("noeuds")
    if not isinstance(nodes, dict):
        raise ValueError("Nœuds du graphe manquants.")
    out = {}
    for cid, row in nodes.items():
        if not isinstance(cid, str) or not isinstance(row, dict):
            raise ValueError("Nœud invalide.")
        out[cid] = {
            **text_fields(row, "titre", "discipline", "etat_publication_eleve"),
            "parcours": row.get("parcours", []),
            "publication_eleve": row.get("publication_eleve") is True,
        }
    edges = []
    for edge in dictionary_list(report.get("relations"), "relations"):
        if edge.get("from") not in nodes or edge.get("to") not in nodes:
            raise ValueError("Relation vers un nœud absent.")
        edges.append(text_fields(edge, "r", "from", "to", "type", "statut_validation", "justification"))
    nav = {}
    for key, d in (("quebec", nav_qc), ("pastorale", nav_pastorale)):
        require(d, "ekole.wormhole-navigation-audit/1")
        if d.get("pack_id") != PACKS[key]:
            raise ValueError("Navigation hors pack.")
        boolean_false(d, "publication_automatique")
        nav[key] = {n: d.get(n) for n in (
            "status", "cours_catalogue", "cours_wormhole", "cours_index", "statut_aligne", "destination_reelle_verifiee",
        )}
        nav[key]["ecarts"] = len(d.get("ecarts", []))
        nav[key]["extras"] = len(d.get("extras", []))
    return {"nodes": out, "edges": edges, "audit": report["audit"], "navigation": nav}


def diagnostic_summary(d):
    require(d, "ekole.finalisation-doctor/1")
    boolean_false(d, "publication_automatique")
    return {
        "repositories": {name: {"state": obj.get("state"), "scripts_complete": obj.get("scripts_complete")}
                         for name, obj in d.get("repositories", {}).items()},
        "brand_assets": d.get("brand_assets", {}),
        "runtime_admitted": d.get("runtime_scolaire_admis") is True,
        "catalogue": d.get("catalogue_cumulatif"),
    }


def mission_fallback(coverage):
    require(coverage, "ekole.teacher-coverage/1")
    boolean_false(coverage, "automatic_curriculum_approval")
    if coverage.get("private_teacher_only") is not True:
        raise ValueError("Couverture non privée.")
    rows = []
    for m in dictionary_list(coverage.get("missions"), "missions"):
        for s in dictionary_list(m.get("steps"), "steps"):
            rows.append({
                "mission_id": m.get("mission_id"), "source_version": m.get("source_version"),
                "step_id": s.get("step_id"), "state": s.get("state"),
                "declared_ids": s.get("declared_ids", []), "proposed_ids": s.get("proposed_ids", []),
                "cards": m.get("cards", {}),
            })
    return {"totals": coverage.get("totals", {}), "rows": rows, "plan": None}


def mission_summary(coverage, plan=None, template=None):
    """Retain V2 source facts; only V3 plan options enter decision editing."""
    result = mission_fallback(coverage)
    if plan is None:
        if template is not None:
            raise ValueError("Modèle de décisions sans plan V3.")
        return result
    require(plan, "ekole.mission-review/3")
    for key in ("automatic_curriculum_approval", "official_curriculum_alignment", "runtime_admitted", "publication_authorized"):
        boolean_false(plan, key)
    if plan.get("private_teacher_only") is not True:
        raise ValueError("Plan de mission non privé.")
    base = {(r["mission_id"], r["step_id"]): r for r in result["rows"]}
    seen, expected = set(), set()
    for row in dictionary_list(plan.get("rows"), "étapes de la revue V3"):
        key = (row.get("mission_id"), row.get("step_id"))
        if key in seen or key not in base:
            raise ValueError("Étape du plan hors couverture ou en double.")
        seen.add(key)
        for field in ("declared_ids", "source_version", "state"):
            if row.get(field) != base[key][field]:
                raise ValueError("Couverture et plan de mission divergents.")
        choices = dictionary_list(row.get("choices"), "propositions de mission")
        if len({c.get("course_id") for c in choices}) != len(choices):
            raise ValueError("Cours proposé en double.")
        if choices:
            expected.add(key)
    if seen != set(base):
        raise ValueError("Plan de mission incomplet.")
    if template is None:
        template = {"format": "ekole.mission-review-decisions/3", "review_id": plan.get("review_id"),
                    "reviewer_ref": None, "attestation_humaine": False,
                    "decisions": [{"mission_id": row["mission_id"], "step_id": row["step_id"],
                                   "decision": "a_revoir", "course_ids": [], "criteres": {}, "commentaire": ""}
                                  for row in plan["rows"] if row["choices"]]}
    require(template, "ekole.mission-review-decisions/3")
    if (template.get("review_id") != plan.get("review_id") or template.get("reviewer_ref") is not None
            or template.get("attestation_humaine") is not False):
        raise ValueError("Modèle de décisions vierge et de la revue courante requis.")
    actual = set()
    for row in dictionary_list(template.get("decisions"), "décisions"):
        key = (row.get("mission_id"), row.get("step_id"))
        if key in actual or row != {"mission_id": key[0], "step_id": key[1], "decision": "a_revoir",
                                    "course_ids": [], "criteres": {}, "commentaire": ""}:
            raise ValueError("Modèle de décisions invalide ou non vierge.")
        actual.add(key)
    if actual != expected:
        raise ValueError("Décisions du modèle incomplètes.")
    result["plan"] = plan
    result["template"] = template
    return result


def canonical_json_sha(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def compose_data(reports, media_qc, media_pastorale, mission_plan=None, mission_decisions=None):
    reports = Path(reports)
    coverage_path = reports / "couverture-privee.json"
    graph_path = reports / "graphe-prive.json"
    coverage = load_json(coverage_path)
    graph = load_json(graph_path)
    plan_mission = load_json(mission_plan) if mission_plan else None
    if plan_mission is not None:
        hashes = plan_mission.get("source_sha256", {})
        if (hashes.get("coverage_report") != hashlib.sha256(coverage_path.read_bytes()).hexdigest()
                or hashes.get("graph_report") != hashlib.sha256(graph_path.read_bytes()).hexdigest()):
            raise ValueError("Plan de mission et empreintes des rapports divergents.")
    plans = {}
    for tag, path in (("quebec", media_qc), ("pastorale", media_pastorale)):
        planned = load_json(path)
        source = load_json(reports / ("medias-" + tag + ".json"))
        require(source, "ekole.media-resolution/2")
        boolean_false(source, "publication_authorized")
        if planned.get("source_report_sha256") != canonical_json_sha(source):
            raise ValueError("Plan média et empreinte du rapport divergents : " + tag)
        plans[tag] = media_summary(planned, tag)
    return {
        "format": "ekole.private-review-dashboard/3",
        "publication_authorized": False,
        "diagnostic": diagnostic_summary(load_json(reports / "diagnostic.json")),
        "graph": graph_summary(graph, load_json(reports / "navigation-privee.json"),
                               load_json(reports / "navigation-pastorale-privee.json")),
        "mission": mission_summary(coverage, plan_mission,
                                   load_json(mission_decisions) if mission_decisions else None),
        "media": plans,
    }


def make_selection(pack, ids):
    """Server-side mirror of the HTML export; rejects stale/unknown/duplicate scenes."""
    if not isinstance(ids, (list, tuple)) or not 1 <= len(ids) <= 2048 or len(set(ids)) != len(ids):
        raise ValueError("Entre 1 et 2048 choix explicites uniques requis.")
    lookup = {c["candidate_id"]: (row, c) for row in pack["rows"] for c in row["groups"]}
    selected, scenes = [], set()
    for cid in ids:
        if cid not in lookup:
            raise ValueError("Candidat inconnu dans le plan.")
        row, c = lookup[cid]
        scene = tuple(row[n] for n in ("course_id", "slot", "theme"))
        if scene in scenes:
            raise ValueError("Plusieurs choix dans une scène.")
        scenes.add(scene)
        selected.append({k: c[k] for k in ("candidate_id", "sha256", "course_id", "slot", "theme")})
    return {"format": "ekole.media-private-selection/2", "pack_id": pack["pack_id"],
            "theme_filter": pack.get("theme_filter"), "decision": PRIVATE_POLICY, "choices": selected}


STYLE = r"""
:root{color-scheme:light;--paper:#f3f5f8;--panel:#fff;--ink:#162639;--muted:#526577;--line:#d9e2ea;--brand:#126c65;--dark:#153d44;--amber:#855319;font:16px/1.45 system-ui,'Segoe UI',sans-serif}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink)}header{padding:24px clamp(16px,4vw,48px);background:var(--dark);color:#fff}h1{margin:0;font-size:1.7rem;letter-spacing:-.025em}header p{margin:.4rem 0 0;color:#e2eeeb}main{max-width:1400px;margin:0 auto;padding:20px clamp(12px,3vw,30px) 44px}nav{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:20px}button,input,select,textarea{font:inherit}.notes-label{display:grid;gap:4px;font-size:.87rem;font-weight:650;color:var(--muted);margin-top:8px}.notes-label textarea{width:100%;resize:vertical;padding:8px;border:1px solid #9aaebd;border-radius:7px}.attestation{display:flex!important;align-items:center;gap:8px;flex:1}.attestation input{width:auto!important}.candidate-fields{border:none}button,select,input{border:1px solid #9aaebd;border-radius:7px;padding:8px 12px;background:#fff;color:var(--ink)}
button{cursor:pointer;font-weight:650}button:hover{background:#eef6f5}button[aria-pressed=true],button.primary{background:var(--brand);color:#fff;border-color:var(--brand)}button:disabled{cursor:not-allowed;opacity:.45}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid #e5a737;outline-offset:2px}a{color:#125f70}h2{margin:0 0 8px;font-size:1.4rem}h3{margin:.1rem 0 .55rem;font-size:1.05rem}h4{margin:0;font-size:.96rem}p{margin:.4rem 0}.muted,small{color:var(--muted)}.panel,.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:16px}.panel{margin:0 0 16px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,200px),1fr));gap:10px;margin:12px 0}.grid .card{padding:12px}.value{font-size:1.6rem;font-weight:760;color:var(--brand);display:block}.notice{background:#fff7e9;border:1px solid #e8d4ab;border-left:4px solid #9d671e;border-radius:7px;padding:12px;margin:12px 0;color:#4d350f}.notice strong{color:#65410e}.controls{display:flex;flex-wrap:wrap;align-items:end;gap:10px;margin:.5rem 0 1rem}.controls label{display:grid;gap:4px;min-width:160px;max-width:100%;font-size:.87rem;font-weight:650;color:var(--muted)}.controls input{width:100%}.search{flex:1;min-width:min(250px,100%)}.actions{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0}.summary{font-weight:650;color:var(--brand)}.rowhead{display:flex;justify-content:space-between;gap:10px;align-items:baseline;flex-wrap:wrap}.state{color:#415a6c;font-size:.83rem;font-weight:650}.itemlist{display:grid;gap:10px}.candidate{border:1px solid var(--line);border-radius:7px;padding:10px;margin:8px 0;display:grid;gap:4px}.candidate-fields{border:0;margin:0;padding:0}.candidate.chosen{border-color:var(--brand);box-shadow:inset 3px 0 var(--brand)}.candidate label{display:flex;gap:8px;align-items:baseline;font-weight:650}.candidate input{accent-color:var(--brand)}code{font-family:ui-monospace,Consolas,monospace;font-size:.83rem;overflow-wrap:anywhere;word-break:break-word}details{margin:8px 0}summary{cursor:pointer;font-weight:650;color:var(--brand)}.provenance{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:4px 12px;font-size:.82rem;color:var(--muted)}.meta{font-size:.85rem;color:var(--muted)}.path{font-size:.8rem;overflow-wrap:anywhere}.bad{color:var(--amber)}.tablewrap{overflow:auto;max-height:70vh}table{border-collapse:collapse;width:100%;font-size:.89rem}th,td{padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top;text-align:left}th{background:#f2f6f6;position:sticky;top:0;color:var(--dark)}.pagination{display:flex;justify-content:flex-end;align-items:center;gap:8px;margin:12px 0}.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0,0,0,0)}[hidden]{display:none!important}@media(max-width:600px){main{padding:12px}.panel,.card{padding:12px}.controls label{min-width:100%;width:100%}.controls input,.controls select{width:100%}.actions button{flex:1 1 130px}.candidate{font-size:.91rem}}
"""

SCRIPT = r"""
'use strict';
const D=JSON.parse(document.getElementById('report-data').textContent);
const $=id=>document.getElementById(id);
const el=(tag,txt,cls)=>{const n=document.createElement(tag);if(txt!==undefined)n.textContent=txt;if(cls)n.className=cls;return n;};
const app=$('content');
const views={}; const choices={quebec:new Map(),pastorale:new Map()};
let mediaState={pack:'quebec',query:'',theme:'all',state:'all',page:0};
let missionState={query:'',state:'all',page:0};
const missionDraft=D.mission.template?JSON.parse(JSON.stringify(D.mission.template)):null;
let graphState={query:'',page:0};
const format=n=>typeof n==='number'?n.toLocaleString('fr-CA'):String(n??'');
const label=s=>({UNIQUE_A_REVOIR:'Candidat unique à revoir',PRESELECTION_ETAYEE_A_REVOIR:'Présélection documentaire',ARBITRAGE_HUMAIN:'Arbitrage humain',CANONIQUE_ABSENTE_AVEC_VARIANTES:'Canonique absente — variantes disponibles',CANONIQUE_ABSENTE_SANS_VARIANTE:'Canonique absente — aucune variante admissible',RASTER_NON_QUALIFIE:'Raster non qualifié',SANS_IMAGE_QUALIFIEE:'Aucune image qualifiée',declared:'Référence déclarée',proposed_only:'Proposition à décider',unlinked:'Étape sans lien',shared:'Proposition commune',kontexte_only:'Kontexte seulement',quebec_only:'Québec seulement',unmapped:'Aucune proposition propriétaire',disagreement:'Sources en désaccord'}[s]||String(s??'Non renseigné').replace(/_/g,' '));
const status=(message)=>{$('status').textContent=message;};
const searchText=s=>String(s??'').toLocaleLowerCase('fr-CA').normalize('NFD').replace(/[\u0300-\u036f]/g,'');
const stringify=x=>{if(x===null||x===undefined)return '';if(typeof x==='string')return x;if(Array.isArray(x))return x.map(stringify).join(' · ');if(typeof x==='object')return Object.entries(x).map(([k,v])=>k+' : '+stringify(v)).join(' · ');return String(x);};
const append=(p,...nodes)=>{p.append(...nodes.filter(Boolean));return p;};
const panel=(title)=>{const p=el('section',undefined,'panel');p.append(el('h2',title));return p;};
const button=(label,fn,cls)=>{const b=el('button',label,cls);b.type='button';b.addEventListener('click',fn);return b;};
const detail=(title,value)=>{const d=el('details');append(d,el('summary',title),el('p',stringify(value),'meta'));return d;};
const card=(name,value,sub)=>append(el('div',undefined,'card'),el('span',format(value),'value'),el('strong',name),sub?el('p',sub,'muted'):null);
const notice=(message)=>el('p',message,'notice');
const rowsTable=(headers,rows)=>{const table=el('table');const h=el('tr');headers.forEach(x=>h.append(el('th',x)));append(table,append(el('thead'),h));
 const body=el('tbody');rows.forEach(r=>{const tr=el('tr');r.forEach(c=>tr.append(append(el('td'),c instanceof Node?c:el('span',format(c)))));body.append(tr);});table.append(body);return append(el('div',undefined,'tablewrap'),table);};
function createSelect(labelText,options,value,change){const l=el('label',labelText);const s=el('select');for(const [v,txt] of options){const o=el('option',txt);o.value=v;s.append(o);}s.value=value;s.addEventListener('change',()=>change(s.value));l.append(s);return l;}
function createSearch(labelText,value,change){const l=el('label',labelText,'search');const s=el('input'); s.type='search';s.value=value;s.placeholder='Cours, titre, variante…';s.addEventListener('input',()=>change(s.value));return append(l,s);}
function pager(parent,page,total,size,change){const wrap=el('div',undefined,'pagination');const max=Math.max(1,Math.ceil(total/size));const prev=button('Précédente',()=>change(page-1));prev.disabled=page===0;const next=button('Suivante',()=>change(page+1));next.disabled=page+1>=max;append(wrap,prev,el('span',`${page+1} / ${max}`),next);parent.append(wrap);}
function download(name,obj){const b=new Blob([JSON.stringify(obj,null,2)+'\n'],{type:'application/json'});const u=URL.createObjectURL(b);const a=el('a');a.href=u;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000);}
function show(name){for(const b of document.querySelectorAll('nav button'))b.setAttribute('aria-pressed',String(b.dataset.view===name));app.replaceChildren();views[name]();status('');}
function overview(){
 const diag=D.diagnostic, g=D.graph, media=D.media, m=D.mission.totals;
 const p=panel('État des raccordements');const gr=el('div',undefined,'grid');
 append(gr,card('Dépôts présents',Object.values(diag.repositories).filter(x=>x.state==='PRESENT').length+'/'+Object.keys(diag.repositories).length), card('Actifs de marque présents',Object.values(diag.brand_assets).filter(x=>x==='PRESENT').length+'/'+Object.keys(diag.brand_assets).length), card('Relations de référence',g.audit.canonical_relations,'Graphe privé'), card('Missions',m.missions,'Pas d’admission automatique'), card('Emplacements Québec',media.quebec.rows.length),card('Emplacements Pastorale',media.pastorale.rows.length));p.append(gr);
 p.append(notice('Le tableau de bord affiche uniquement les métadonnées des rapports privés. La présence d’un fichier, l’empreinte concordante ou un lien de démonstration ne valident pas son usage pédagogique ou éditorial.'));
 p.append(rowsTable(['Composant','État'],Object.entries(diag.repositories).map(([k,v])=>[k,v.state+(v.scripts_complete===true?' · scripts présents':'')])));
 app.append(p);
 const h=panel('Séquence de revue');h.append(el('ol'));['Examiner la présélection documentaire et les arbitrages médias.','Exporter une sélection explicite par pack (2 048 images maximum par export).','Exécuter media-stage dans le pack de finalisation : inventaire local à nouveau et vérification de chaque empreinte, puis galerie privée des images.','Valider les décisions de missions via la revue V3 et les propriétaires ; aucune admission Orgo n’est déclenchée.','Utiliser les ateliers existants pour la qualification et les droits de publication.'].forEach(x=>h.lastChild.append(el('li',x)));
 append(h,button('Ouvrir la revue médias',()=>show('media'),'primary'),el('p','Aucune image de l’archive fournie n’est affichée : seuls les rapports ont été transmis. La galerie de revue sera produite sur le poste à partir des fichiers revalidés.','muted'));
 app.append(h);
}
function keyOf(r){return JSON.stringify([r.course_id,r.slot,r.theme]);}
function selectedChoice(row){return choices[mediaState.pack].get(keyOf(row));}
function exportMedia(){
 const tag=mediaState.pack,pack=D.media[tag], list=[...choices[tag].values()];
 if(list.length<1||list.length>2048){status('Choisir de 1 à 2 048 emplacements admissibles pour cet export.');return;}
 const valid=new Map();pack.rows.forEach(r=>r.groups.forEach(g=>valid.set(g.candidate_id,{r,g})));
 const scenes=new Set(), result=[];
 for(const id of list){const x=valid.get(id);if(!x||scenes.has(keyOf(x.r))){status('Sélection invalide.');return;}scenes.add(keyOf(x.r)); const c=x.g; result.push({candidate_id:c.candidate_id,sha256:c.sha256,course_id:c.course_id,slot:c.slot,theme:c.theme});}
 download('selection-'+tag+'-v3.json',{format:'ekole.media-private-selection/2',pack_id:pack.pack_id,theme_filter:pack.theme_filter,decision:'PRIVATE_REVIEW_NEVER_PUBLISH',choices:result});
 status('Sélection privée exportée ('+list.length+' choix). Exécuter media-stage pour revalider les octets sur le poste.');
}
function media(){
 const p=panel('Revue des emplacements visuels');
 p.append(el('p','Une recommandation repose sur les preuves documentaires disponibles, jamais sur un jugement visuel automatique. Les positions doivent être revues avec les images réelles.','muted'));
 const packs=el('div',undefined,'actions');for(const [tag,name] of [['quebec','Québec'],['pastorale','Pastorale']]){const b=button(name,()=>{mediaState={pack:tag,query:'',theme:'all',state:'all',page:0};show('media');}); b.setAttribute('aria-pressed',String(tag===mediaState.pack));packs.append(b);}p.append(packs);
 const pack=D.media[mediaState.pack], ctr=el('div',undefined,'controls'), results=el('div'), stateCounts=pack.summary;
 const states=[['all','Tous les états'],...Object.entries(stateCounts).map(([s,n])=>[s,label(s)+' ('+n+')'])];
 const themes=[['all','Tous les thèmes'],...[...new Set(pack.rows.map(r=>r.theme))].sort().map(t=>[t,t])];
 const pageSize=30;
 const render=()=>{
  const q=searchText(mediaState.query);
  const all=pack.rows.filter(r=>(mediaState.state==='all'||r.state===mediaState.state)&&(mediaState.theme==='all'||r.theme===mediaState.theme)&&(!q||searchText([r.course_id,r.slot,r.theme,r.alt,D.graph.nodes[r.course_id]?.titre,D.graph.nodes[r.course_id]?.discipline,...r.groups.map(g=>g.variant)].join(' ')).includes(q)));
  const max=Math.max(1,Math.ceil(all.length/pageSize));mediaState.page=Math.min(Math.max(0,mediaState.page),max-1);
  const page=all.slice(mediaState.page*pageSize,(mediaState.page+1)*pageSize);results.replaceChildren();
  const actions=el('div',undefined,'actions');
  const stat=el('span',`${all.length} emplacements · ${choices[mediaState.pack].size} choix privés`,'summary');
  const recCount=page.filter(r=>r.recommendation&&!selectedChoice(r)).length;
  const add=button('Ajouter les présélections de cette page ('+recCount+')',()=>{for(const r of page)if(r.recommendation&&!selectedChoice(r))choices[mediaState.pack].set(keyOf(r),r.recommendation);render();});
  add.disabled=recCount===0;
  const clear=button('Effacer les choix de cette page',()=>{for(const r of page)choices[mediaState.pack].delete(keyOf(r));render();});
  clear.disabled=!page.some(selectedChoice);
  const exp=button('Exporter la sélection V2',exportMedia,'primary');exp.disabled=choices[mediaState.pack].size===0||choices[mediaState.pack].size>2048;
  append(actions,add,clear,exp);append(results,stat,actions);
  if(choices[mediaState.pack].size>2048)results.append(notice('Réduire la sélection à 2 048 scènes ou moins avant export (limite V2).'));
  if(!page.length){results.append(el('p','Aucun emplacement correspondant.','muted'));return;}
  pager(results,mediaState.page,all.length,pageSize,n=>{mediaState.page=n;render();});
  const list=el('div',undefined,'itemlist');
  for(const r of page){
   const c=el('article',undefined,'card'), head=el('div',undefined,'rowhead');
   append(head,el('h3',r.course_id+' · '+r.slot+' · '+r.theme),el('span',label(r.state),'state'));c.append(head);
   const n=D.graph.nodes[r.course_id];if(n)c.append(el('p',n.titre+' · '+n.discipline,'meta'));
   c.append(el('p',r.alt||'Description alternative à confirmer.','muted'));
   if(r.original_state)c.append(el('small','Inventaire V2 : '+label(r.original_state)+' · '+r.declaration));
   if(r.alt_review_required)c.append(el('p','Description alternative à confirmer : divergences ou absence dans les plans.','bad'));
   if(r.rationale?.length)c.append(detail('Raison documentaire du classement (non éditoriale)',r.rationale));
   if(r.alternatives&&((Array.isArray(r.alternatives)&&r.alternatives.length)||(!Array.isArray(r.alternatives)&&Object.keys(r.alternatives).length))){
    const alt=el('details');alt.append(el('summary','Variantes apparentées existantes — aucune substitution automatique'));
    for(const a of Array.isArray(r.alternatives)?r.alternatives:[]){const bar=el('div',undefined,'actions');append(bar,el('span',a.theme+' · '+label(a.status)+' · '+a.distinct_groups+' version(s) distincte(s)'),button('Revoir ce thème',()=>{mediaState={...mediaState,query:r.course_id+' '+r.slot,theme:a.theme,state:'all',page:0};show('media');}));alt.append(bar);}
    c.append(alt);
   }
   if(!r.groups.length)c.append(el('p','Aucun candidat admissible au transfert privé pour cet emplacement.','bad'));
   else{
    const name='g-'+mediaState.pack+'-'+pack.rows.indexOf(r);
    const fs=el('fieldset',undefined,'candidate-fields');fs.append(el('legend','Choix explicite de candidat','meta'));
    for(const g of r.groups){
     const wrap=el('div',undefined,'candidate'+(selectedChoice(r)===g.candidate_id?' chosen':''));
     const lab=el('label');const radio=el('input');radio.type='radio';radio.name=name;radio.value=g.candidate_id;radio.checked=selectedChoice(r)===g.candidate_id;
     radio.addEventListener('change',()=>{choices[mediaState.pack].set(keyOf(r),g.candidate_id);render();});
     append(lab,radio,el('span',g.variant+(g.candidate_id===r.recommendation?' · recommandation documentaire':'')+' · '+g.copy_count+' copie(s) identiques'));wrap.append(lab);
     const prov=el('div',undefined,'provenance');
     for(const [k,v] of [['Origine',g.origin],['Validation propriétaire',g.owner_image_validation],['Version du prompt',g.prompt_version],['Revue portail',g.portal_review],['Dimensions',Array.isArray(g.dimensions)?g.dimensions.join(' × '):'Non renseignées'],['Taille',typeof g.size==='number'?format(g.size)+' octets':'Non renseignée']])prov.append(el('span',k+' : '+(v||'Non renseigné')));
     append(wrap,prov,el('p',g.source+' / '+g.path,'path'),detail('Identité et éléments documentaires',{sha256:g.sha256,candidate_id:g.candidate_id,evidence:g.evidence}),detail('Provenance des copies identiques',{copies:g.copies,excluded_same_hash_count:g.excluded_same_hash_count}));
     fs.append(wrap);
    }
    const deselect=button('Retirer le choix de cet emplacement',()=>{choices[mediaState.pack].delete(keyOf(r));render();});deselect.disabled=!selectedChoice(r);append(fs,deselect);c.append(fs);
   }
   if(r.rejected.length)c.append(detail('Candidats non admissibles ('+r.rejected.length+')',r.rejected));
   if(r.invalid_rasters?.length)c.append(detail('Rasters invalides ('+r.invalid_rasters.length+')',r.invalid_rasters));
   list.append(c);
  }
  results.append(list);pager(results,mediaState.page,all.length,pageSize,n=>{mediaState.page=n;render();});
 };
 append(ctr,createSearch('Rechercher',mediaState.query,s=>{mediaState.query=s;mediaState.page=0;render();}),createSelect('Thème',themes,mediaState.theme,s=>{mediaState.theme=s;mediaState.page=0;render();}),createSelect('État V3',states,mediaState.state,s=>{mediaState.state=s;mediaState.page=0;render();}));
 append(p,ctr,results);app.append(p);render();
}
function missions(){
 const p=panel('Revue pédagogique des missions');const t=D.mission.totals,grid=el('div',undefined,'grid');
 append(grid,card('Étapes recensées',t.steps),card('Déclarées',t.declared),card('Propositions V2',t.proposed_only),card('Étapes sans lien V2',t.unlinked),card('Missions avec cartes',t.missions_with_cards+'/'+t.missions,'Projection propriétaire seulement'));
 append(p,grid,notice('Une recommandation de revue ne devient pas une association officielle. Les cartes disponibles ne constituent pas une admission Orgo.'));
 const plan=D.mission.plan;
 if(plan){
   const sm=plan.summary; const gg=el('div',undefined,'grid');
   append(gg,card('Étapes candidates V3',sm.candidate_steps),card('Étapes sans proposition propriétaire',sm.unmapped_steps),card('Missions avec contrôles en attente',sm.blocked_missions),card('Liens approuvés',sm.approved_links,'Aucune création automatique'));
   p.append(gg);if(plan.safety_queue?.length)p.append(detail('Contrôles structurés à faire — missions bloquées',plan.safety_queue));
   const att=el('div',undefined,'controls'), reviewerLabel=el('label','Pseudonyme enseignant'), reviewer=el('input');
   reviewer.type='text';reviewer.placeholder='prof-abc';reviewer.maxLength=85;reviewer.value=missionDraft.reviewer_ref||'';
   reviewer.addEventListener('input',()=>{missionDraft.reviewer_ref=reviewer.value.trim()||null;});
   const attLabel=el('label',undefined,'attestation'), ck=el('input');ck.type='checkbox';ck.checked=missionDraft.attestation_humaine===true;
   ck.addEventListener('change',()=>{missionDraft.attestation_humaine=ck.checked;});
   append(attLabel,ck,el('span','J’atteste avoir effectué personnellement la revue des recommandations / écarts renseignés.'));
   append(att,append(reviewerLabel,reviewer),attLabel);p.append(att);
   const save=button('Exporter les décisions V3',()=>{
     // A draft can remain entirely 'a_revoir'. Non-default decisions require
     // explicit human attestation plus a pseudonym and observable criteria.
     const decided=missionDraft.decisions.filter(x=>x.decision!=='a_revoir');
     if(decided.length&&(!missionDraft.attestation_humaine||!/^prof-[a-z0-9][a-z0-9-]{2,79}$/.test(missionDraft.reviewer_ref||''))){
       status('Attestation explicite et pseudonyme prof-… valides requis pour les décisions renseignées.');return;
     }
     for(const d of decided){
       if(!d.commentaire.trim()||(d.decision==='recommander'&&(!d.course_ids.length||d.course_ids.some(cid=>!(d.criteres[cid]||'').trim())))){
         status('Commentaire et critères observables requis : '+d.mission_id+' / '+d.step_id+'.');return;
       }
     }
     download('mission-decisions-v3.json',missionDraft);status('Décisions privées exportées. Valider ensuite la revue V3 sur les sources locales inchangées. Aucune admission ni autorisation créée.');
   },'primary');
   append(p,save,el('p','Cette attestation est locale, non authentifiée et ne vaut ni approbation curriculaire, ni droit de diffusion. Le validateur V3 contrôlera la revue et les empreintes sources à nouveau.','meta'));
 }
 const ctr=el('div',undefined,'controls'),results=el('div');const size=20;
 const rows=plan?plan.rows:D.mission.rows;const index=missionDraft?new Map(missionDraft.decisions.map(d=>[JSON.stringify([d.mission_id,d.step_id]),d])):new Map();
 const render=()=>{
  const q=searchText(missionState.query);
  const filtered=rows.filter(r=>(missionState.state==='all'||(plan?r.candidate_state:r.state)===missionState.state)&&(!q||searchText([r.mission_id,r.step_id,r.instruction,r.role,...(r.declared_ids||[]),...(r.proposed_ids||[]),...(r.choices||[]).map(c=>[c.course_id,c.titre].join(' '))].join(' ')).includes(q)));
  missionState.page=Math.min(Math.max(0,missionState.page),Math.max(0,Math.ceil(filtered.length/size)-1));results.replaceChildren();results.append(el('p',filtered.length+' étapes correspondantes.','summary'));
  const refList=ids=>{const n=el('div');for(const id of ids){const node=D.graph.nodes[id];append(n,el('p',id+(node?' — '+node.titre:'')));}return n;};
  const page=filtered.slice(missionState.page*size,(missionState.page+1)*size);
  if(!plan){
   results.append(rowsTable(['Mission / étape','État','Références déclarées','Propositions à examiner','Cartes'],page.map(r=>[
    r.mission_id+' · '+r.step_id+' · '+r.source_version,label(r.state),refList(r.declared_ids),refList(r.proposed_ids),r.cards?.available?'Disponibles':r.cards?.reason||'Non disponibles'
   ])));
  }else{
   const list=el('div',undefined,'itemlist');
   for(const r of page){
    const c=el('article',undefined,'card');
    append(c,el('h3',r.mission_id+' / '+r.step_id+' · '+label(r.candidate_state)),el('p',r.instruction),el('p','Rôle : '+r.role+' · version source : '+r.source_version+' · cartes : '+(r.cards_available?'disponibles':'bloquées'),'meta'));
    if(r.declared_ids.length){append(c,el('h4','Références propriétaires déjà déclarées'),refList(r.declared_ids));}
    const d=index.get(JSON.stringify([r.mission_id,r.step_id]));
    if(d){
     const select=createSelect('Décision de revue',[['a_revoir','À revoir / aucune décision'],['recommander','Recommander pour examen propriétaire'],['ecarter','Écarter les propositions']],d.decision,s=>{d.decision=s;if(s!=='recommander'){d.course_ids=[];d.criteres={};}render();});
     c.append(append(el('div',undefined,'controls'),select));
     for(const choice of r.choices){
      const box=el('div',undefined,'candidate');append(box,el('h4',choice.course_id+' — '+choice.titre),el('p',choice.discipline,'meta'),el('p','Objectif : '+stringify(choice.objectif)),el('p','Preuve : '+stringify(choice.preuve)),detail('Sources propriétaires et motifs',choice.sources));
      if(d.decision==='recommander'){
       const lab=el('label'), ck=el('input');ck.type='checkbox';ck.checked=d.course_ids.includes(choice.course_id);
       ck.addEventListener('change',()=>{const id=choice.course_id;if(ck.checked)d.course_ids.push(id);else{d.course_ids=d.course_ids.filter(x=>x!==id);delete d.criteres[id];}render();});
       append(lab,ck,el('span','Recommander cette proposition pour examen propriétaire'));box.append(lab);
       if(ck.checked){
         const crit=el('label','Critère observable de justification','notes-label'), ta=el('textarea');ta.rows=2;ta.maxLength=2000;ta.value=d.criteres[choice.course_id]||'';
         ta.addEventListener('input',()=>{d.criteres[choice.course_id]=ta.value;});append(box,append(crit,ta));
       }
      }
      c.append(box);
     }
     const cm=el('label','Commentaire de revue','notes-label'),ta=el('textarea');ta.rows=2;ta.maxLength=2000;ta.value=d.commentaire;
     ta.addEventListener('input',()=>{d.commentaire=ta.value;});append(c,append(cm,ta));
    }else if(r.candidate_state==='unmapped')c.append(el('p','Aucune proposition attestée dans les registres propriétaires consultés. Ne pas inventer de lien ; examen par le propriétaire nécessaire.','bad'));
    list.append(c);
   }
   results.append(list);
  }
  pager(results,missionState.page,filtered.length,size,n=>{missionState.page=n;render();});
 };
 const states=plan?[['all','Toutes les étapes'],['declared','Déjà déclarées'],['shared','Proposition commune'],['kontexte_only','Kontexte seulement'],['quebec_only','Québec seulement'],['disagreement','Sources en désaccord'],['unmapped','Aucune proposition propriétaire']]:[['all','Toutes les étapes'],['declared','Déclarées'],['proposed_only','Proposées'],['unlinked','Sans lien']];
 append(ctr,createSearch('Mission, étape ou identifiant de cours',missionState.query,s=>{missionState.query=s;missionState.page=0;render();}),createSelect('État',states,missionState.state,s=>{missionState.state=s;missionState.page=0;render();}));
 append(p,ctr,results);app.append(p);render();
}
function graph(){
 const p=panel('Graphe et navigation');const g=D.graph,a=g.audit,gr=el('div',undefined,'grid');
 append(gr,card('Relations canoniques privées',a.canonical_relations),card('Prérequis',a.canonical_requires),card('Relations projetées navigation',a.public_relations),card('États élève non vérifiés',Object.values(g.nodes).filter(n=>n.etat_publication_eleve==='non_verifie').length));append(p,gr,notice('Les adresses Wormhole sont de démonstration et leurs destinations réelles ne sont pas vérifiées. Le tableau ne lance pas un portail ni ne débloque une leçon.'));
 p.append(rowsTable(['Pack','Cours catalogue / index','Alignement','Écarts','Extras','Destination réelle'],Object.entries(g.navigation).map(([k,n])=>[k,n.cours_catalogue+' / '+n.cours_index,n.statut_aligne?'Concordant':'Non concordant',n.ecarts,n.extras,n.destination_reelle_verifiee?'Vérifiée':'Non vérifiée'])));
 const ctr=el('div',undefined,'controls'), results=el('div');const size=30;
 const render=()=>{
   const q=searchText(graphState.query);
   const rows=Object.entries(g.nodes).filter(([id,n])=>!q||searchText([id,n.titre,n.discipline,n.parcours.join(' ')].join(' ')).includes(q));
   graphState.page=Math.min(Math.max(0,graphState.page),Math.max(0,Math.ceil(rows.length/size)-1));results.replaceChildren();
   results.append(el('p',rows.length+' cours correspondants.','summary'));
   for(const [id,n] of rows.slice(graphState.page*size,(graphState.page+1)*size)){
     const c=el('article',undefined,'card');append(c,el('h3',n.titre+' · '+id),el('p',n.discipline+' · '+n.parcours.join(', ')+' · statut élève : '+n.etat_publication_eleve,'meta'));
     const edges=g.edges.filter(e=>e.from===id||e.to===id).map(e=>e.from+' → '+e.to+' · '+e.type+' · '+e.statut_validation);
     if(edges.length)c.append(detail('Relations ('+edges.length+')',edges));results.append(c);
   }pager(results,graphState.page,rows.length,size,n=>{graphState.page=n;render();});
 };
 append(ctr,createSearch('Rechercher un cours',graphState.query,s=>{graphState.query=s;graphState.page=0;render();}));
 append(p,ctr,results);app.append(p);render();
}
Object.assign(views,{overview,media,missions,graph});
for(const [id,label] of [['overview','Vue d’ensemble'],['media','Médias'],['missions','Missions'],['graph','Graphe et navigation']]){
 const b=button(label,()=>show(id));b.dataset.view=id;$('tabs').append(b);
}
show('overview');
"""


def script_json(obj):
    """JSON in script-data raw text: script end tags and HTML are impossible."""
    s = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return (s.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))


def csp_hash(value):
    return base64.b64encode(hashlib.sha256(value.encode("utf-8")).digest()).decode("ascii")


def render_html(data):
    csp = ("default-src 'none'; "
           f"script-src 'sha256-{csp_hash(SCRIPT)}'; style-src 'sha256-{csp_hash(STYLE)}'; "
           "connect-src 'none'; img-src 'none'; object-src 'none'; frame-src 'none'; "
           "base-uri 'none'; form-action 'none'")
    return ("<!doctype html>\n<html lang=\"fr-CA\"><head><meta charset=\"UTF-8\">"
            "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
            f'<meta http-equiv="Content-Security-Policy" content="{html.escape(csp, quote=True)}">'
            '<meta name="referrer" content="no-referrer">'
            "<title>Ékole V3 — pilotage de revue privée</title><style>" + STYLE + "</style></head>"
            '<body><header><h1>Ékole — pilotage de revue V3</h1>'
            '<p>Revue locale enseignant · métadonnées et choix privés · aucune publication</p></header>'
            '<main><nav id="tabs" aria-label="Navigation revue privée"></nav>'
            '<div id="status" role="status" aria-live="polite"></div><div id="content"></div>'
            '<noscript>Cette revue interactive exige JavaScript local. Les rapports JSON restent utilisables hors ligne.</noscript></main>'
            '<script id="report-data" type="application/json">' + script_json(data) + "</script>"
            '<script>' + SCRIPT + '</script></body></html>\n')


def check_output(path, forbidden=()):
    p = Path(path).absolute()
    protected = set(part.casefold() for part in ("publications", "site", "enseignant-app", "dist", "public", "web"))
    if any(part.casefold() in protected for part in p.parts):
        raise ValueError("Sortie publique ou servie interdite.")
    for parent in (p, *p.parents):
        if parent.is_symlink() or (hasattr(parent, "is_junction") and parent.is_junction()):
            raise ValueError("Sortie via lien symbolique ou jonction interdite.")
        dotgit = parent / ".git"
        if dotgit.is_file() or (dotgit / "HEAD").is_file():
            raise ValueError("Sortie privée hors dépôt Git requise.")
    target = p.resolve()
    roots = [Path(__file__).resolve().parents[1], *map(Path, forbidden)]
    if any(target.is_relative_to(r.resolve()) for r in roots):
        raise ValueError("Sortie privée hors des dépôts requise.")
    if target.exists():
        raise ValueError("Sortie existe déjà.")
    if target.suffix.casefold() not in {".htm", ".html"}:
        raise ValueError("Sortie HTML requise.")
    return p


def write_dashboard(data, output, forbidden=()):
    output = check_output(output, forbidden)
    content = render_html(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation; no clobber, no executable external resources.
    fd = os.open(output, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
    except BaseException:
        output.unlink(missing_ok=True)
        raise
    return output


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--reports", type=Path, required=True)
    a.add_argument("--media-quebec", type=Path, required=True)
    a.add_argument("--media-pastorale", type=Path, required=True)
    a.add_argument("--mission-plan", type=Path)
    a.add_argument("--mission-decisions", type=Path)
    a.add_argument("--output", type=Path, required=True)
    a.add_argument("--forbid-root", type=Path, action="append", default=[])
    args = a.parse_args(argv)
    try:
        data = compose_data(args.reports, args.media_quebec, args.media_pastorale, args.mission_plan, args.mission_decisions)
        path = write_dashboard(data, args.output, args.forbid_root)
        print(json.dumps({"status": "PASS", "format": data["format"], "dashboard": path.name,
                          "publication_authorized": False,
                          "rows": {tag: len(x["rows"]) for tag, x in data["media"].items()}},
                         ensure_ascii=False))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as e:
        print("REFUS : " + str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
