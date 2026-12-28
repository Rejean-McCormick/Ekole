#!/usr/bin/env python3
"""Planification de revue des médias Ekole, exclusivement privée.

Relit le contrat d'inventaire V2, regroupe les octets identiques dans une scène,
conserve toutes les alternatives et n'établit jamais une autorisation de
publication. Une recommandation documentaire n'est pas un choix artistique.
Seules les décisions nominatives de l'opérateur deviennent une sélection V2
revalidable par media_v2.stage (fichier/empreinte/décodage au moment de la copie).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

PRIVATE_POLICY = "PRIVATE_REVIEW_NEVER_PUBLISH"
REPORT_FORMAT = "ekole.media-resolution/2"
PLAN_FORMAT = "ekole.media-recommendations/3"
SELECTION_FORMAT = "ekole.media-private-selection/2"
PACKS = {"primaire-qc", "ecole-pastorale"}
SHA = re.compile(r"[0-9a-f]{64}\Z")
TOKEN = re.compile(r"[a-z0-9][a-z0-9-]{0,79}\Z")
SLOT = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{0,39}\Z")
SOURCE = re.compile(r"(?:pack|bank-[1-9][0-9]*)\Z")
VALIDATION = {"ABSENT", "SHA256_CONCORDE", "SHA256_DIVERGENT"}
PROMPT = {"NON_ETABLIE", "CONCORDE_PLAN", "CONCORDE_VERSION", "DIVERGENTE"}
PROMPT_MATCH = {"CONCORDE_PLAN", "CONCORDE_VERSION"}
REVIEW = {"NON_ETABLIE", "REVUE_CANONIQUE_A_VERIFIER", "TRACE_PORTAIL_A_VERIFIER",
          "PLACEMENT_PORTAIL_SEULEMENT"}
ORIGINS = {"canonique", "variante_portail", "collection", "comparaison",
           "production_historique", "qualite_versionnee"}
MAX_JSON = 256 * 1024 * 1024  # le plan détaillé peut dépasser les 8 Mo du rapport
MAX_SCENES = 100_000
MAX_CHOICES = 2048  # contrat media_v2.stage


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _json_sha(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode("utf-8")).hexdigest()


def _candidate_id(pack_id, key, candidate):
    # V2 n'utilise PAS sort_keys pour ce tableau fermé.
    data = [pack_id, key, candidate["source"], candidate["path"], candidate["sha256"]]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _scene(row):
    try:
        cid, slot, theme = row["course_id"], row["slot"], row["theme"]
        valid = (isinstance(cid, str) and TOKEN.fullmatch(cid.casefold()) and
                 isinstance(slot, str) and SLOT.fullmatch(slot) and
                 isinstance(theme, str) and TOKEN.fullmatch(theme))
    except (KeyError, TypeError) as exc:
        raise ValueError("Identité de scène absente") from exc
    _require(valid, "Identité de scène invalide")
    return cid, slot, theme


def _safe_rel(value):
    if not isinstance(value, str) or not value or "\\" in value or ":" in value or "\0" in value:
        return False
    path = PurePosixPath(value)
    return (not path.is_absolute() and all(p not in {"", ".", ".."} for p in path.parts)
            and path.as_posix() == value)


def _validate_candidate(pack_id, key, c):
    _require(isinstance(c, dict), "Candidat invalide")
    _require(_scene(c) == key, "Candidat hors de sa scène")
    _require(isinstance(c.get("source"), str) and SOURCE.fullmatch(c["source"]),
             "Source de candidat inconnue")
    _require(_safe_rel(c.get("path")), "Chemin relatif de candidat invalide")
    _require(isinstance(c.get("sha256"), str) and SHA.fullmatch(c["sha256"]),
             "Empreinte SHA-256 de candidat invalide")
    _require(c.get("candidate_id") == _candidate_id(pack_id, key, c),
             "Identifiant de candidat désynchronisé")
    _require(c.get("owner_image_validation") in VALIDATION and c.get("prompt_version") in PROMPT
             and c.get("portal_review") in REVIEW and c.get("origin") in ORIGINS,
             "Statut de candidat hors contrat V2")
    # Prévenir les claims uniquement déduits d'un libellé fourni par le rapport.
    if c["origin"] in {"canonique", "variante_portail"}:
        _require(c["source"] == "pack", "Origine portail incohérente")
    if c["portal_review"] == "PLACEMENT_PORTAIL_SEULEMENT":
        _require(c["source"] == "pack" and c["origin"] == "variante_portail",
                 "Trace de placement incohérente")
    _require(type(c.get("decoded")) is bool and type(c.get("eligible_private_staging")) is bool,
             "Éligibilité ou décodage non booléens")
    eligible = (c["decoded"] and c["owner_image_validation"] != "SHA256_DIVERGENT"
                and c["prompt_version"] != "DIVERGENTE")
    _require(eligible == c["eligible_private_staging"], "Éligibilité V2 incohérente")
    _require(isinstance(c.get("size"), int) and not isinstance(c["size"], bool) and c["size"] > 0,
             "Taille de candidat invalide")
    dims = c.get("dimensions")
    _require(isinstance(dims, list) and len(dims) == 2 and
             all(type(n) is int and n > 0 for n in dims), "Dimensions de candidat invalides")
    return eligible


def _reasons(c):
    out = []
    if not c["decoded"]:
        out.append("DECODEUR_COMPLET_NON_ETABLI")
    if c["owner_image_validation"] == "SHA256_DIVERGENT":
        out.append("EMPREINTE_PROPRIETAIRE_DIVERGENTE")
    if c["prompt_version"] == "DIVERGENTE":
        out.append("VERSION_PROMPT_DIVERGENTE")
    return out


def _evidence(candidates):
    # Le SHA+prompt doit venir du MÊME candidat (pas de fusion abusive de
    # validations différentes); la copie de portail est corroboration de
    # placement existant, pas preuve d'autorisation de publier.
    matched = [c for c in candidates if c["owner_image_validation"] == "SHA256_CONCORDE"
               and c["prompt_version"] in PROMPT_MATCH]
    portal = [c for c in candidates if c["source"] == "pack" and c["origin"] == "variante_portail"]
    canonical = [c for c in candidates if c["source"] == "pack" and c["origin"] == "canonique"]
    return {
        "owner_sha_concordant": any(c["owner_image_validation"] == "SHA256_CONCORDE" for c in candidates),
        "prompt_concordant": any(c["prompt_version"] in PROMPT_MATCH for c in candidates),
        "owner_sha_and_prompt_same_source": bool(matched),
        "existing_portal_copy": bool(portal),
        "existing_canonical_copy": bool(canonical),
        "source_count": len({c["source"] for c in candidates}),
        "rights_approved": False,
    }


def _representative(copies):
    # Les copies ont exactement le même SHA-256. On choisit le meilleur
    # TÉMOIN documentaire pour la copie privée, jamais un visuel distinct.
    def rank(c):
        both = c["owner_image_validation"] == "SHA256_CONCORDE" and c["prompt_version"] in PROMPT_MATCH
        return (-int(both), -int(c["owner_image_validation"] == "SHA256_CONCORDE"),
                -int(c["prompt_version"] in PROMPT_MATCH),
                -int(c["source"] == "pack"), c["source"], c["path"], c["candidate_id"])
    return min(copies, key=rank)


def _group(copies, excluded_copies=()):
    copies = sorted(copies, key=lambda c: (c["source"], c["path"], c["candidate_id"]))
    rep = _representative(copies)
    return {
        "sha256": rep["sha256"],
        "candidate_id": rep["candidate_id"],
        "candidate": dict(rep),
        "evidence": _evidence(copies),
        "copy_count": len(copies),
        "copies": [{k: c[k] for k in ("candidate_id", "source", "path", "origin", "variant",
                                      "owner_image_validation", "prompt_version", "portal_review")}
                   for c in copies],
        "excluded_same_hash_count": len(excluded_copies),
    }


def _strong_recommendation(groups):
    strong = [g for g in groups if g["evidence"]["owner_sha_and_prompt_same_source"]
              and g["evidence"]["existing_portal_copy"]]
    if len(strong) != 1:
        return None
    g = strong[0]
    competing = [h for h in groups if h is not g and
                 (h["evidence"]["owner_sha_concordant"] or h["evidence"]["existing_portal_copy"]
                  or h["evidence"]["existing_canonical_copy"])]
    return None if competing else g


def plan(report):
    """Fonction pure et déterministe. Pas d'accès aux fichiers médias."""
    _require(isinstance(report, dict) and report.get("format") == REPORT_FORMAT
             and report.get("policy") == PRIVATE_POLICY
             and report.get("publication_authorized") is False, "Inventaire privé V2 requis")
    pack_id = report.get("pack_id")
    _require(pack_id in PACKS, "Pack inconnu")
    theme_filter = report.get("theme_filter")
    _require(theme_filter is None or isinstance(theme_filter, str) and TOKEN.fullmatch(theme_filter),
             "Filtre de thème invalide")
    raw_rows = report.get("rows")
    _require(isinstance(raw_rows, list) and len(raw_rows) <= MAX_SCENES, "Inventaire de scènes invalide ou trop grand")
    raw_invalid = report.get("invalid_candidates", [])
    _require(isinstance(raw_invalid, list), "Inventaire de rasters invalides absent ou incorrect")
    invalid_by_scene = defaultdict(list)
    for invalid in raw_invalid:
        invalid_by_scene[_scene(invalid)].append(dict(invalid))

    rows = []
    seen = set()
    seen_ids = set()
    physical_hashes = set()
    metrics = Counter()
    exclusion_reasons = Counter()
    by_theme = defaultdict(Counter)
    original_states = Counter()
    for raw in sorted(raw_rows, key=_scene):
        key = _scene(raw)
        _require(key not in seen, "Scène dupliquée dans l'inventaire")
        seen.add(key)
        _require(theme_filter is None or key[2] == theme_filter, "Scène hors du filtre de thème")
        _require(raw.get("declaration") in {"manifest_pack", "plan_proprietaire_seulement"},
                 "Déclaration de scène hors contrat")
        candidates = raw.get("candidates")
        _require(isinstance(candidates, list), "Liste de candidats invalide")
        eligible = defaultdict(list)
        excluded_by_hash = defaultdict(list)
        rejected = []
        for c in candidates:
            ok = _validate_candidate(pack_id, key, c)
            _require(c["candidate_id"] not in seen_ids, "Candidat dupliqué dans l'inventaire")
            seen_ids.add(c["candidate_id"])
            physical_hashes.add(c["sha256"])
            metrics["physical_candidates"] += 1
            if ok:
                metrics["eligible_references"] += 1
                eligible[c["sha256"]].append(c)
            else:
                rejected.append({"candidate": dict(c), "reasons": _reasons(c)})
                excluded_by_hash[c["sha256"]].append(c)
                metrics["excluded_references"] += 1
                exclusion_reasons.update(_reasons(c))

        groups = [_group(copies, excluded_by_hash[sha]) for sha, copies in sorted(eligible.items())]
        metrics["eligible_distinct_groups"] += len(groups)
        metrics["eligible_duplicates_within_scene"] += sum(len(xs)-1 for xs in eligible.values())
        _require(raw.get("distinct_staging_hashes") == len(groups), "Décompte d'empreintes V2 incohérent")
        if candidates:
            expected_state = "AMBIGU_SELECTION_EXPLICITE" if len(groups) > 1 else "CANDIDAT_A_REVOIR" if groups else "RASTER_NON_QUALIFIE"
        else:
            expected_state = ("RASTER_INVALIDE" if invalid_by_scene[key] else
                              "PLAN_OU_TRACE_SANS_RASTER" if raw.get("plan_count") or raw.get("marker_count") else
                              "ABSENT_CHEMINS_INSPECTES")
        _require(raw.get("state") == expected_state, "État V2 incohérent")
        original_states[expected_state] += 1

        recommendation = None
        rationale = []
        if len(groups) == 1:
            state = "UNIQUE_A_REVOIR"
            recommendation = groups[0]["candidate_id"]
            rationale = ["SEULE_EMPREINTE_ELIGIBLE", "QUALITE_ET_DROITS_A_REVOIR"]
            metrics["unique_candidate_scenes"] += 1
        elif len(groups) > 1:
            strong = _strong_recommendation(groups)
            metrics["ambiguous_original"] += 1
            if strong:
                state = "PRESELECTION_ETAYEE_A_REVOIR"
                recommendation = strong["candidate_id"]
                rationale = ["EMPREINTE_PROPRIETAIRE_ET_PROMPT_CONCORDANTS_MEME_SOURCE",
                             "COPIE_PORTAIL_IDENTIQUE", "AUTRES_EMPREINTES_CONSERVEES", "CHOIX_HUMAIN_REQUIS"]
                metrics["evidence_preselected_ambiguities"] += 1
            else:
                state = "ARBITRAGE_HUMAIN"
                rationale = ["PLUSIEURS_EMPREINTES_ELIGIBLES", "AUCUNE_PREUVE_DOCUMENTAIRE_DOMINANTE"]
                metrics["unresolved_ambiguities"] += 1
        elif candidates or invalid_by_scene[key]:
            state = "RASTER_NON_QUALIFIE"
            rationale = ["AUCUN_FICHIER_ELIGIBLE", "NE_PAS_CONTOURNER_LE_CONTROLE_V2"]
        else:
            state = "CANONIQUE_ABSENTE_SANS_VARIANTE" if key[2] == "canonique" else "SANS_IMAGE_QUALIFIEE"
            rationale = ["AUCUN_FICHIER_PHYSIQUE_VALIDE_INSPECTE"]

        # Les groupes restent distincts par SHA. L'ordre de revue sert à
        # mettre le candidat étayé en tête, sans éliminer aucun autre visuel.
        groups.sort(key=lambda g: (g["candidate_id"] != recommendation, g["sha256"]))
        rows.append({
            "course_id": key[0], "slot": key[1], "theme": key[2],
            "declaration": raw["declaration"],
            "placement": raw.get("placement", ""), "alt": raw.get("alt", ""),
            "alt_review_required": raw.get("alt_review_required", False),
            "original_state": expected_state, "state": state,
            "groups": groups, "recommendation": recommendation,
            "rationale": rationale, "rejected": sorted(rejected, key=lambda r: r["candidate"]["candidate_id"]),
            "invalid_rasters": sorted(invalid_by_scene[key], key=lambda c: (str(c.get("source")), str(c.get("path")))),
            "alternatives": [],
            "publication_authorized": False,
        })
        metrics["alt_review_required"] += int(raw.get("alt_review_required") is True)

    _require(report.get("physical_candidates") == metrics["physical_candidates"], "Total des candidats V2 incohérent")
    _require(dict(original_states) == report.get("summary"), "Sommaire V2 incohérent")
    _require(set(invalid_by_scene).issubset(seen), "Rasters invalides hors scènes")
    # Pas d'emprunt entre cours, slots, ou packs. Les variantes thématiques
    # alternatives sont informatives : leur identité n'est jamais réétiquetée
    # en canonique ni dans un autre thème pour créer un choix artificiel.
    available = defaultdict(list)
    for row in rows:
        if row["theme"] != "canonique" and row["groups"]:
            available[(row["course_id"], row["slot"])].append(row)
    for row in rows:
        if not row["groups"]:
            row["alternatives"] = [
                {"theme": a["theme"], "status": a["state"], "distinct_groups": len(a["groups"]),
                 "recommendation": a["recommendation"], "candidate_ids": [g["candidate_id"] for g in a["groups"]],
                 "same_course_slot": True, "requires_distinct_editorial_choice": True}
                for a in available[(row["course_id"], row["slot"])] if a["theme"] != row["theme"]
            ]
            if row["theme"] == "canonique" and row["original_state"] == "ABSENT_CHEMINS_INSPECTES":
                metrics["missing_canonical"] += 1
                if row["alternatives"]:
                    metrics["missing_canonical_with_themes"] += 1
                    row["state"] = "CANONIQUE_ABSENTE_AVEC_VARIANTES"
                    row["rationale"].append("VARIANTES_MEME_COURS_SLOT_DISPONIBLES_A_REVOIR")
            elif row["theme"] != "canonique" and row["state"] == "RASTER_NON_QUALIFIE":
                metrics["blocked_themed"] += 1
                metrics["blocked_themed_with_alternatives"] += int(bool(row["alternatives"]))
        by_theme[row["theme"]][row["state"]] += 1
        metrics["recommendations_to_review"] += int(row["recommendation"] is not None)

    metrics["scenes"] = len(rows)
    metrics["distinct_physical_hashes"] = len(physical_hashes)
    metrics["duplicate_physical_references"] = metrics["physical_candidates"] - len(physical_hashes)
    metrics["invalid_rasters"] = len(raw_invalid)
    metrics["inventory_warnings"] = len(report.get("warnings", []))
    for field in ("unique_candidate_scenes", "ambiguous_original", "evidence_preselected_ambiguities",
                  "unresolved_ambiguities", "missing_canonical", "missing_canonical_with_themes",
                  "blocked_themed", "blocked_themed_with_alternatives", "eligible_references",
                  "excluded_references", "eligible_distinct_groups", "eligible_duplicates_within_scene"):
        metrics[field] += 0
    return {
        "format": PLAN_FORMAT, "policy": PRIVATE_POLICY, "pack_id": pack_id, "theme_filter": theme_filter,
        "source_report_sha256": _json_sha(report),
        "publication_authorized": False, "automatic_selection": False,
        "summary": dict(sorted(Counter(r["state"] for r in rows).items())),
        "metrics": dict(sorted(metrics.items())),
        "by_theme": {theme: dict(sorted(counts.items())) for theme, counts in sorted(by_theme.items())},
        "exclusion_reasons": dict(sorted(exclusion_reasons.items())),
        "warnings": list(report.get("warnings", [])),
        "rows": rows,
    }


def empty_selection(pack_id, theme_filter):
    return {"format": SELECTION_FORMAT, "pack_id": pack_id, "theme_filter": theme_filter,
            "decision": PRIVATE_POLICY, "choices": []}


def make_selection(review_plan, candidate_ids, *, max_items=MAX_CHOICES):
    """Émet UNIQUEMENT les choix explicites de cet opérateur.

    Les recommandations n'entrent jamais automatiquement dans cette liste.
    Un même SHA peut être sélectionné pour deux scènes si et seulement si
    le rapport a réellement deux candidats V2 à ces deux scènes.
    """
    _require(isinstance(review_plan, dict) and review_plan.get("format") == PLAN_FORMAT
             and review_plan.get("policy") == PRIVATE_POLICY and
             review_plan.get("publication_authorized") is False and review_plan.get("automatic_selection") is False,
             "Plan privé V3 requis")
    pack_id = review_plan.get("pack_id")
    _require(pack_id in PACKS, "Pack inconnu")
    _require(type(max_items) is int and 1 <= max_items <= MAX_CHOICES, "Taille de lot hors contrat")
    _require(isinstance(candidate_ids, (list, tuple)) and 1 <= len(candidate_ids) <= max_items,
             f"Entre 1 et {max_items} identifiants explicitement choisis requis")
    _require(all(isinstance(v, str) and SHA.fullmatch(v) for v in candidate_ids)
             and len(set(candidate_ids)) == len(candidate_ids), "Identifiants de choix invalides ou répétés")
    rows = review_plan.get("rows")
    _require(isinstance(rows, list) and len(rows) <= MAX_SCENES, "Scènes de revue invalides")
    indexed = {}
    for row in rows:
        key = _scene(row)
        groups = row.get("groups")
        _require(isinstance(groups, list), "Groupes de revue invalides")
        for group in groups:
            c = group.get("candidate")
            _require(_validate_candidate(pack_id, key, c), "Candidat non éligible dans le plan")
            _require(c["candidate_id"] == group.get("candidate_id") and c["sha256"] == group.get("sha256"),
                     "Identité de groupe désynchronisée")
            _require(c["candidate_id"] not in indexed, "Identifiant de choix dupliqué dans le plan")
            indexed[c["candidate_id"]] = c
    selection = empty_selection(pack_id, review_plan.get("theme_filter"))
    scenes = set()
    for cid in candidate_ids:
        _require(cid in indexed, "Identifiant de choix absent ou non qualifié")
        c = indexed[cid]
        key = _scene(c)
        _require(key not in scenes, "Plusieurs choix pour la même scène")
        scenes.add(key)
        selection["choices"].append({k: c[k] for k in ("candidate_id", "sha256", "course_id", "slot", "theme")})
    return selection


def _safe_output(path, protected_roots=()):
    # Même séparation que V2, sans dépendre de Pillow pour établir un plan.
    p = Path(path).absolute()
    for node in (p, *p.parents):
        if node.is_symlink() or (hasattr(node, "is_junction") and node.is_junction()):
            raise ValueError("Sortie via lien symbolique interdite")
    for root in (Path(__file__).resolve().parents[1], *protected_roots):
        _require(not p.resolve().is_relative_to(Path(root).resolve()), "Sortie dans un dépôt source interdite")
    _require(not any(part.casefold() in {"publications", "site", "enseignant-app", "dist", "public", "web"}
                     for part in p.parts), "Sortie de publication interdite")
    return p


def _write_json(path, obj):
    with Path(path).open("x", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def _csv_cell(value):
    # Les champs textuels propriétaires peuvent contenir des formules.
    value = str(value)
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r")) else value


def write_plan(report, output_dir, *, protected_roots=()):
    """Dossier d'analyse privé tout-ou-rien, sans copier un seul raster."""
    reviewed = plan(report)
    out = _safe_output(output_dir, protected_roots)
    _require(not out.exists(), "Dossier de plan existe déjà")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".ekole-v3-plan-", dir=out.parent))
    try:
        _write_json(tmp / "plan.json", reviewed)
        _write_json(tmp / "selection-v2-vide.json", empty_selection(reviewed["pack_id"], reviewed["theme_filter"]))
        with (tmp / "recommandations.csv").open("x", encoding="utf-8-sig", newline="") as f:
            fields = ["course_id", "slot", "theme", "state", "recommendation", "candidate_groups",
                      "rejected_files", "alternative_themes", "alt_review_required", "publication_authorized"]
            writer = csv.DictWriter(f, fieldnames=fields, delimiter=";")
            writer.writeheader()
            for row in reviewed["rows"]:
                data = {k: row[k] for k in ("course_id", "slot", "theme", "state", "recommendation",
                                          "alt_review_required", "publication_authorized")}
                data.update(candidate_groups=len(row["groups"]), rejected_files=len(row["rejected"]),
                            alternative_themes=",".join(a["theme"] for a in row["alternatives"]))
                writer.writerow({k: _csv_cell(v) if v is not None else "" for k, v in data.items()})
        _require(not out.exists(), "Dossier de plan existe déjà")
        os.rename(tmp, out)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return reviewed


def _read_json(path):
    path = Path(path)
    _require(path.is_file() and not path.is_symlink() and path.stat().st_size <= MAX_JSON,
             "JSON absent, trop grand ou lien interdit")
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("plan", help="Créer un plan et un CSV sans sélectionner ni copier")
    p.add_argument("--report", type=Path, required=True)
    p.add_argument("--output-dir", type=Path, required=True)
    p.add_argument("--protect", action="append", type=Path, default=[])
    s = sub.add_parser("selection", help="Produire un fichier V2 des seuls identifiants choisis")
    s.add_argument("--plan", type=Path, required=True)
    s.add_argument("--candidate-id", action="append", default=[])
    s.add_argument("--choices-file", type=Path, help="Tableau JSON d'identifiants explicitement choisis")
    s.add_argument("--output", type=Path, required=True)
    s.add_argument("--protect", action="append", type=Path, default=[])
    args = parser.parse_args(argv)
    try:
        if args.action == "plan":
            reviewed = write_plan(_read_json(args.report), args.output_dir, protected_roots=args.protect)
            print(json.dumps({"pack_id": reviewed["pack_id"], "summary": reviewed["summary"],
                              "metrics": reviewed["metrics"], "publication_authorized": False}, ensure_ascii=False, indent=2))
        else:
            ids = args.candidate_id
            if args.choices_file:
                extra = _read_json(args.choices_file)
                _require(isinstance(extra, list), "Fichier de choix : tableau JSON requis")
                ids = ids + extra
            selection = make_selection(_read_json(args.plan), ids)
            output = _safe_output(args.output, args.protect)
            output.parent.mkdir(parents=True, exist_ok=True)
            _write_json(output, selection)
            print(f"{len(selection['choices'])} choix explicites privés. Aucune publication.")
        return 0
    except (ValueError, KeyError, OSError, TypeError) as exc:
        print("REFUS : " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
