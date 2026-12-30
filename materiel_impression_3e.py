"""Rendu imprimable des préparations et des fiches de rôle de 3e année."""

from html import escape


STYLES = """<style>
@page{size:letter;margin:14mm}
.fiche-materiel{max-width:52rem;margin:1.5rem auto;padding:0 1rem;color:#23352c;
font:1rem/1.45 system-ui,sans-serif}
.fiche-materiel li{margin-block:.25rem}.fiche-materiel small{display:block}
.fiche-materiel-role{break-inside:avoid-page;border-top:1px solid #647368;padding-top:.6rem}
@media print{.fiche-materiel{margin:0;padding:0;color:#111}.fiche-materiel-annexe{break-before:page}}
</style>"""


def _text(value):
    return escape(str(value))


def _items(items):
    names = []
    for item in items:
        if isinstance(item, str):
            names.append(item)
            continue
        title = item.get('titre') or item.get('texte') or item.get('article')
        if title:
            amount = item.get('quantite')
            names.append(f'{amount} × {title}' if amount is not None else str(title))
    return ' · '.join(names)


def _needs(needs, *, teacher):
    if not needs:
        return '<p>Aucun matériel particulier documenté.</p>'
    rows = []
    for need in needs:
        text = need.get('texte') or need.get('titre')
        if not text:
            continue
        level = {'requis': 'Requis', 'optionnel': 'Facultatif', 'a_preciser': 'À préciser'}.get(need.get('niveau'))
        header = _text(f'{level} · {text}' if level else text)
        selected = _items(need.get('choix') or [])
        details = [_text(selected)] if selected else []
        if teacher:
            if need.get('motif'):
                details.append(_text(need['motif']))
            alternatives = [_items(option) for option in need.get('options', [])]
            if len(alternatives) > 1:
                details.append('Équivalences prévues · ' + _text(' ou '.join(alternatives)))
        elif need.get('statut') in ('a_preciser', 'a_confirmer', 'manquant'):
            details.append('À confirmer avec ton enseignant.')
        note = '<small>' + ' · '.join(details) + '</small>' if details else ''
        rows.append(f'<li>{header}{note}</li>')
    return '<ul>' + ''.join(rows) + '</ul>'


def _groups(plan, *, teacher, role_titles):
    parts = []
    if 'besoins' in plan:
        parts.append(_needs(plan['besoins'], teacher=teacher))
    for role_id, role in plan.get('roles', {}).items():
        title = _text(role.get('titre') or role_titles.get(role_id, role_id))
        parts.append(f'<section class="fiche-materiel-role"><h2>{title}</h2>')
        for number, (step_id, step) in enumerate(role.get('etapes', {}).items(), 1):
            heading = _text(step.get('titre') or f'Étape du rôle {number} · {step_id}')
            parts.append(f'<h3>{heading}</h3>')
            for key, label in (('contribution', 'Contribution'), ('transmission', 'Transmission')):
                if step.get(key):
                    parts.append(f'<p>{label} · {_text(step[key])}</p>')
            parts.append(_needs(step.get('besoins'), teacher=teacher))
        parts.append('</section>')
    return ''.join(parts)


def fiche_materiel(plan):
    title = _text(plan.get('titre') or 'Matériel de 3e année')
    status = ('Préparation retenue.' if plan.get('retenu') and not plan.get('a_retenir')
              else 'Préparation à relire avant la séance.')
    parts = [f'<h1>{title}</h1><p>Fiche de matériel · {status}</p>']
    summary = plan.get('preparation') or plan
    for key, label in (('approvisionnement', 'À réunir ou à acheter'), ('a_confirmer', 'À confirmer'),
                       ('reports', 'À revoir ou à différer'), ('optionnels', 'Matériel facultatif')):
        lines = []
        for item in summary.get(key, []):
            line = _items([item])
            if line:
                if isinstance(item, dict) and item.get('contexte'):
                    line += ' · ' + item['contexte']
                lines.append(f'<li>{_text(line)}</li>')
        if lines:
            parts.append(f'<h2>{label}</h2><ul>{"".join(lines)}</ul>')
    parts.append(_groups(plan, teacher=True, role_titles={}))
    return ('<!doctype html><html lang="fr-CA"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>{STYLES}'
            '</head><body><main class="fiche-materiel">' + ''.join(parts) + '</main></body></html>')


def ajouter_annexe(html, projection, title, role_titles):
    groups = _groups(projection or {}, teacher=False, role_titles=role_titles)
    if not groups:
        return html
    status = 'Préparation retenue.' if projection.get('retenu') else 'Proposition à confirmer avant la séance.'
    appendix = (f'<section class="fiche-materiel fiche-materiel-annexe"><h1>Matériel par rôle</h1>'
                f'<p>{_text(title)} · {status}</p>{groups}</section>')
    return html.replace('</head>', STYLES + '</head>', 1).replace('</body>', appendix + '</body>', 1)
