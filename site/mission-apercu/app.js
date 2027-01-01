'use strict';

(() => {
 const page = new URL(location.href);
 const missionId = page.searchParams.get('mission');
 const requestedStep = page.searchParams.get('etape');
 const get = id => document.getElementById(id);
 const idPattern = /^[a-z0-9][a-z0-9_-]{0,79}$/;

 function stepUrl(id) {
  return '/mission-apercu/?' + new URLSearchParams({mission:missionId,etape:id});
 }

 function listItem(list, text, href) {
  const item = document.createElement('li');
  if (href) {
   const link = document.createElement('a');
   link.href = href;
   link.textContent = text;
   item.append(link);
  } else {
   item.textContent = text;
  }
  list.append(item);
 }

 function exerciseUrl(activity) {
  if (!activity?.url) return null;
  const url = new URL(activity.url, location.origin);
  return url.origin === location.origin && url.pathname === '/eleve/' ? url.href : null;
 }

 function showExercise(step) {
  const exercise = step.pratique;
  const link = exerciseUrl(step.activite);
  if (!exercise && !link) return;
  get('practice-title').textContent = exercise?.titre || step.activite.titre;
  if (exercise) {
   get('practice-context').textContent = exercise.contexte;
   for (const instruction of exercise.consignes) listItem(get('practice-instructions'), instruction);
   for (const question of exercise.questions) listItem(get('practice-questions'), question);
  }
  if (link) {
   const button = get('activity-link');
   button.href = link;
   button.hidden = false;
  }
  get('practice').hidden = false;
 }

 function showMaterials(preview, step) {
  const material=preview.materiel?.roles?.[step.role]?.etapes?.[step.id];
  if (!material) return;
  const list=get('step-material-items');
  for (const need of material.besoins||[]) {
   const optional=need.niveau==='optionnel'||need.niveau==='facultatif';
   const selected=need.choix?.map(item => item.quantite>1?`${item.quantite} × ${item.titre}`:item.titre);
   const text=selected?.length?selected.join(', '):need.texte;
   if (!text) continue;
   const pending=need.niveau==='a_preciser'||['a_confirmer','manquant','a_preciser'].includes(need.statut);
   listItem(list,text+(optional?' (facultatif)':pending?' (à confirmer avec ton enseignant)':''));
  }
  for (const [key,id,title] of [['contribution','step-contribution','Ta contribution'],['transmission','step-transmission','Pour partager ton travail']]) {
   if (!material[key]||typeof material[key]!=='string') continue;
   const item=get(id);
   const label=document.createElement('strong');
   label.textContent=title+' · ';
   item.replaceChildren(label,material[key]);
   item.hidden=false;
  }
  list.hidden=!list.childElementCount;
  get('step-material-title').textContent=list.hidden?'Ta contribution':'Matériel pour ton rôle';
  get('step-material').hidden=!(list.childElementCount||material.contribution||material.transmission);
 }

 function stepLink(label, step) {
  if (!step) return;
  const link = document.createElement('a');
  link.href = stepUrl(step.id);
  link.textContent = label;
  get('step-navigation').append(link);
 }

 function show(preview) {
  const {mission, roles, etapes} = preview;
  const index = requestedStep ? etapes.findIndex(step => step.id === requestedStep) : 0;
  if (index === -1) {
   get('feedback').textContent = 'Cette étape n’est pas disponible dans la version actuelle de la mission.';
   const link = document.createElement('a');
   link.href = '/mission-apercu/?' + new URLSearchParams({mission:missionId});
   link.textContent = 'Revenir à la première étape';
   get('feedback').append(' ', link);
   return;
  }
  const step = etapes[index];
  get('mission-title').textContent = mission.titre;
  document.title = mission.titre + ' · Aperçu Akor';
  if (mission.mise_en_situation) {
   get('mission-story').textContent = mission.mise_en_situation;
   get('mission-story').hidden = false;
  }
  get('feedback').textContent = 'Explore les rôles et les consignes dans cette démonstration locale.';
  get('role-label').textContent = roles[step.role] || step.role;
  const portrait = document.createElement('img');
  portrait.className = 'step-portrait';
  portrait.src = '/api/personnages/image/libre-' + encodeURIComponent(step.role) + '-neutre';
  portrait.alt = '';
  portrait.addEventListener('error', () => portrait.remove(), {once:true});
  get('role-label').parentElement.prepend(portrait);
  get('step-title').textContent = `Étape ${index + 1} sur ${etapes.length}`;
  get('instruction').textContent = step.consigne;

  const picker = get('step-picker');
  const stepNumbers = new Map();
  etapes.forEach((item, i) => {
   const option = document.createElement('option');
   option.value = item.id;
   option.textContent = `Étape ${i + 1} · ${roles[item.role] || item.role}`;
   picker.append(option);
   stepNumbers.set(item.id, i + 1);
  });
  picker.value = step.id;
  picker.addEventListener('change', () => location.assign(stepUrl(picker.value)));
  for (const predecessor of step.precedents) {
   const number = stepNumbers.get(predecessor);
   if (number) {
    const role = etapes[number - 1].role;
    listItem(get('dependency-list'), 'Étape ' + number + ' · ' + (roles[role] || role), stepUrl(predecessor));
   }
  }
  get('dependencies').hidden = !get('dependency-list').childElementCount;
  showMaterials(preview, step);
  if (step.piste) {
   const card = document.createElement('section');
   card.className = 'mission-practice';
   const prompt = document.createElement('h3');
   prompt.textContent = 'À transmettre à la troupe';
   const action = document.createElement('p');
   action.textContent = step.piste.consigne;
   const link = document.createElement('a');
   link.href = step.piste.url;
   link.textContent = 'Semaine ' + step.piste.semaine + ' · ' + step.piste.titre;
   card.append(prompt, action, link);
   get('instruction').after(card);
  }
  showExercise(step);
  stepLink('Étape précédente', etapes[index - 1]);
  stepLink('Étape suivante', etapes[index + 1]);
  get('mission-content').hidden = false;
 }

 async function openMission() {
  if (!idPattern.test(missionId || '')) {
   get('feedback').textContent = 'Choisis une mission dans la liste des missions Ékole.';
   return;
  }
  try {
   const query = new URLSearchParams({mission:missionId});
   const response = await fetch('/api/akor/apercu-eleve.json?' + query, {cache:'no-store'});
   if (!response.ok) throw Error('Aperçu indisponible');
   const preview = await response.json();
   if (preview.format !== 'ekole.akor-apercu-eleve/1' || preview.mode !== 'fiction_local_only' ||
       preview.mission?.id !== missionId || !preview.etapes?.length) throw Error('Aperçu incompatible');
   if (page.searchParams.get('equipe') === '1' && missionId === 'spectacle-des-histoires') {
    await window.EkoleEquipe.open(preview);
   } else {
    show(preview);
   }
  } catch {
   get('feedback').textContent = 'L’aperçu de cette mission est indisponible. Reviens à la liste des missions.';
  }
 }

 openMission();
})();
