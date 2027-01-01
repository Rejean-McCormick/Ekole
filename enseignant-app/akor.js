'use strict';

window.EkoleAkorEnseignant = async (root, {make, button, json, request, pack, cfg, courseId, isCurrent}) => {
 const base = '/api/akor/';
 const compilationEnabled = cfg?.compilation_akor_kamel === true;
 const akorPreview = (host, label, id, step) => {
  const url = new URL('/mission-apercu/', location.href);
  url.port = String(cfg.port_public);
  url.searchParams.set('mission', id);
  if (step) url.searchParams.set('etape', step);
  const link = make(host, 'a', '', label);
  link.href = url.href;
  link.target = '_blank';
  link.rel = 'noopener';
 };
 make(root, 'h2', '', 'Préparation Akor');
 make(root, 'p', 'b3-intro', 'Choisis une mission Kontexte et vérifie les consignes, les dépendances et la charge de chaque rôle avant la séance.');
 const missions = await json(base + 'missions.json');
 if (!isCurrent()) return;

 const report = compilationEnabled ? make(root, 'details', 'b3-child-card akor-compilation') : null;
 const form = make(root, 'form', 'b3-toolbar');
 const select = (id, title) => {
  const field = make(form, 'div');
  make(field, 'label', '', title + ' ').htmlFor = id;
  const menu = make(field, 'select');
  menu.id = id;
  return menu;
 };
 const mission = select('akor-mission', 'Mission');
 for (const row of missions) make(mission, 'option', '', row.titre).value = row.id;
 const course = select('akor-cours', 'Cours associé');
 make(course, 'option', '', 'Aucun cours sélectionné').value = '';
 const courses = [...pack.cours].sort((a, b) => a.discipline.localeCompare(b.discipline, 'fr') || a.titre.localeCompare(b.titre, 'fr'));
 for (const row of courses) make(course, 'option', '', row.discipline + ' · ' + row.titre).value = row.id;
 course.value = courseId || '';
 const submit = make(form, 'button', 'b3-primary', 'Préparer la mission');
 submit.type = 'submit';
 const status = make(root, 'p', 'b3-note');
 status.setAttribute('role', 'status');
 status.hidden = true;
 const result = make(root, 'section');
  let printColor = 'noir-blanc';

 function paperStatus(paper) {
  return paper.statut === 'pour_revue'
   ? `${paper.nombre_cartes} cartes Kamel pour revue`
   : 'Planche Kamel indisponible';
 }

 const issueNames = {
  activite_locale_indisponible: 'Exercices Inkuisite absents ou divergents',
  cours_hors_pack: 'Références de cours hors de la 3e année',
  kamel_projection_bloquee: 'Planches Kamel à débloquer',
  kristal_ambigu: 'Associations Kristal ambiguës',
  kristal_invalide: 'Sources Kristal invalides',
  kristal_non_documente: 'Étapes sans Kristal d’activité vérifié',
  prf22_absent: 'Missions sans dossier PRF-22 vérifié',
  prf22_invalide: 'Dossiers PRF-22 invalides',
  prf22_references_non_resolues: 'Dossiers PRF-22 avec références à relire',
 };

 async function showReport() {
  const summary = make(report, 'summary', '', 'Rapport de compilation Akor et Kamel');
  const loading = make(report, 'p', 'b3-note', 'Lecture du rapport…');
  loading.setAttribute('role', 'status');
  try {
   const batch = await json(base + 'compilation.json');
   if (!isCurrent()) return;
   if (batch.format !== 'ekole.compilation-missions/1') throw Error('Rapport incompatible');
   const counts = batch.totaux;
   const linked = counts.etapes_avec_kristal;
   summary.textContent = `Rapport Akor et Kamel · ${counts.missions} missions`;
   loading.textContent = `${counts.etapes} étapes · ${counts.kamel_pour_revue} planches à relire · ${counts.kamel_bloque} planches bloquées · ${linked} ${linked === 1 ? 'étape liée' : 'étapes liées'} à un Kristal d’activité`;
   const categories = Object.entries(batch.ecarts_par_type || {});
   if (categories.length) {
    make(report, 'h3', '', 'Écarts par catégorie');
    const list = make(report, 'ul');
    for (const [code, total] of categories) make(list, 'li', '', `${issueNames[code] || code} · ${total}`);
   }
   const list = make(report, 'ul', 'akor-compilation-list');
   for (const row of batch.missions) {
    const item = make(list, 'li');
    const action = make(item, 'button', 'b3-secondary', row.mission.titre);
    action.type = 'button';
    action.addEventListener('click', () => {
     mission.value = row.mission.id;
     report.open = false;
     submit.focus();
     form.requestSubmit();
    });
    const issues = row.ecarts.length;
    make(item, 'span', '', `${paperStatus(row.canaux.kamel)} · ${issues} ${issues === 1 ? 'écart' : 'écarts'}`);
   }
  } catch {
   if (isCurrent()) loading.textContent = 'Le rapport de compilation est indisponible.';
  }
 }

 function showCompilation(compilation) {
  const channel = make(result, 'section', 'b3-child-card akor-compilation');
   make(channel, 'h4', '', 'Aperçu élève et documents imprimables');
  const actions = make(channel, 'div', 'akor-compilation-actions');
  const id = compilation.mission.id;
  const paper = compilation.canaux.kamel;
  for (const design of compilation.prf22 || []) {
   const pending = design.references_non_resolues;
   make(channel, 'p', '', `Dossier de conception PRF-22 · ${pending} ${pending === 1 ? 'référence à relire' : 'références à relire'}`);
  }
  if (compilation.canaux.akor.statut === 'pour_revue') {
   akorPreview(actions, 'Ouvrir l’aperçu élève Akor', id);
  } else {
   make(channel, 'p', 'b3-note', compilation.canaux.akor.motif || 'Aperçu élève indisponible.');
  }
  if (paper.statut === 'pour_revue') {
    const colorId = 'akor-print-color';
    const field = make(actions, 'div');
    make(field, 'label', '', 'Mode d’impression ').htmlFor = colorId;
    const color = make(field, 'select');
    color.id = colorId;
    make(color, 'option', '', 'Noir et blanc').value = 'noir-blanc';
    make(color, 'option', '', 'Couleur').value = 'couleur';
    color.value = printColor;
    const printLinks = [
     [null, 'Ouvrir les cartes à imprimer avec Kamel'],
     ['scenario', 'Imprimer la fiche scénario'],
     ['roles', 'Imprimer les fiches de rôle'],
    ].map(([view, label]) => [view, make(actions, 'a', '', label)]);
    const setPrintLinks = () => {
     for (const [view, link] of printLinks) {
      const query = new URLSearchParams({mission: id, couleur: color.value});
      if (view) query.set('vue', view);
      link.href = base + 'cartes.html?' + query;
     }
    };
    color.addEventListener('change', () => {
     printColor = color.value;
     setPrintLinks();
    });
    setPrintLinks();
   const manifest = make(actions, 'a', '', 'Télécharger la correspondance des cartes (JSON)');
    manifest.href = base + 'cartes-manifeste.json?' + new URLSearchParams({mission: id});
   manifest.download = id + '-cartes-sources.json';
   make(channel, 'p', '', paperStatus(paper) + ' au format Lettre.');
  } else {
   make(channel, 'p', 'b3-note', paperStatus(paper) + '. ' + (paper.motif || 'Consulte les écarts de compilation.'));
  }
  if (compilation.ecarts.length) {
   const details = make(channel, 'details');
   make(details, 'summary', '', 'Écarts de compilation');
   const issues = make(details, 'ul');
   for (const issue of compilation.ecarts) make(issues, 'li', '', issue.message);
  }
 }

 function show(draft) {
  const steps = new Map(draft.etapes.map((step, index) => [step.id, index + 1]));
  const proposals = new Map(draft.ressources_proposees.map(item => [item.resource.step_id, item.resource]));
  make(result, 'h3', '', draft.mission.titre);
  make(result, 'p', 'b3-intro', draft.mission.mise_en_situation);
  if (draft.cours) make(result, 'p', '', 'Cours choisi pour la revue · ' + draft.cours);
  if (draft.compilation) showCompilation(draft.compilation);
  if (cfg.materiel_3e) {
   const material = make(result,'section','b3-child-card materiel-panel');
   make(material,'p','b3-note','Chargement du matériel par rôle…');
   window.EkoleMaterielEnseignant.mission(material,{make,button,json,request,cfg,isCurrent},draft).catch(() => {
    if (!material.isConnected) return;
    material.replaceChildren();
    make(material,'p','b3-note','La préparation du matériel est indisponible.');
   });
  }

  const review = make(result, 'section', 'b3-child-card');
  make(review, 'h4', '', 'Points à relire avec Akor');
  const warnings = make(review, 'ul');
  for (const warning of draft.revue.warnings) {
   const separator = warning.indexOf(':');
   const role = separator < 0 ? '' : warning.slice(0, separator);
   make(warnings, 'li', '', Object.hasOwn(draft.roles, role) ? draft.roles[role] + ' · ' + warning.slice(separator + 1).trim() : warning);
  }
  make(review, 'p', '', 'Revue enseignante requise · ' + draft.revue.required_review.join(' · '));

  make(result, 'h4', '', 'Enchaînement des rôles');
  for (const step of draft.etapes) {
   const card = make(result, 'article', 'b3-child-card');
   make(card, 'h5', '', 'Étape ' + steps.get(step.id) + ' · ' + draft.roles[step.role]);
   make(card, 'p', '', step.consigne);
   if (step.precedents.length) make(card, 'p', '', 'À réaliser après · ' + step.precedents.map(id => 'Étape ' + steps.get(id)).join(', '));
   if (step.piste) {
    const p = step.piste;
    const task = make(card, 'section', 'b3-child-card');
    make(task, 'h5', '', 'Séance proposée · Semaine ' + p.semaine + ' · ' + p.titre);
    make(task, 'p', '', p.consigne);
    make(task, 'p', '', 'À observer · ' + p.critere);
    const link = make(task, 'a', '', 'Voir la séance de l’élève');
    const url = new URL(p.url, location.href);
    url.port = String(cfg.port_public);
    link.href = url.href;
    link.target = '_blank';
    link.rel = 'noopener';
   }
   for (const linked of step.cours) {
    make(card, 'p', '', linked.titre ? 'Cours référencé · ' + linked.titre : 'Référence du scénario hors du paquet · ' + linked.id);
   }
   if (step.kristal) {
    const source = make(card, 'p', 'akor-compilation-source', `Kristal d’activité · ${step.kristal.activite_id} · révision ${step.kristal.revision}`);
    make(source, 'code', '', step.kristal.artifact_id);
   }
   if (draft.compilation?.canaux.akor.statut === 'pour_revue') {
    akorPreview(card, `Voir l’étape ${steps.get(step.id)} dans Akor`, draft.mission.id, step.id);
   }
   const resource = proposals.get(step.id);
   if (resource) make(card, 'p', '', 'Piste à examiner · ' + (draft.roles[resource.role] || resource.title) + ' · ' + resource.text);
  }
 }

 form.addEventListener('submit', async event => {
  event.preventDefault();
  const query = new URLSearchParams({mission: mission.value});
  if (course.value) query.set('cours', course.value);
  result.replaceChildren();
  submit.disabled = mission.disabled = course.disabled = true;
  status.hidden = false;
  status.textContent = 'Préparation de la mission…';
  try {
   const draft = await json(base + 'revue.json?' + query);
   if (!isCurrent()) return;
   show(draft);
   status.textContent = 'Préparation disponible pour la revue enseignante.';
  } catch (error) {
   if (isCurrent()) status.textContent = 'Préparation indisponible. ' + error.message;
  } finally {
   submit.disabled = mission.disabled = course.disabled = false;
  }
 });

 if (report) await showReport();
};
