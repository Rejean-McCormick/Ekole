'use strict';

(() => {
 const {render, illustration, rehearsal, stories} = window.EkoleSpectacle;
 const desk = document.querySelector('#desk');
 const status = document.querySelector('#status');
 const network = document.querySelector('#network');
 const token = location.hash.slice(1);
 const labels = {'station-personnage':'Le personnage','lecture-voix':'La voix','bande-son':'Les sons'};
 const hints = {
  'station-personnage':'Regarde l’illustration. Quel détail pourrais-tu imiter avec tes doigts ?',
  'lecture-voix':'Lis la question en faisant une pause. Invite une autre personne à reprendre les derniers mots.',
  'bande-son':'Essaie un son très doux pour commencer. Quel son choisirais-tu pour annoncer la surprise ?'
 };
 const safety = ['Le passage est libre.','Les accessoires sont sécuritaires.',
  'Chacun connaît son tour.','Tout le monde peut participer à sa façon.'];
 let state, pending = false, queued, terminated = false, timer;
 const checks = new Set();
 const add = (host, tag, text, cls) => {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (cls) el.className = cls;
  host.append(el);
  return el;
 };
 const button = (parent, text, action, cls='team-back') => {
  const b = add(parent,'button',text,cls);
  b.type = 'button';
  b.onclick = action;
  return b;
 };
 const portrait = (parent, id) => {
  const img = add(parent,'img','','class-portrait');
  img.src = '/portrait/' + state.steps[id].role + '.png';
  img.alt = '';
 };
 const progress = () => Object.keys(state.done).length;
 const updates = () => {
  const row = desk.querySelector('.class-progress');
  if (!row) return;
  row.replaceChildren();
  for (const id of state.seats) {
   const ready = Boolean(state.done[id]);
   const item = add(row,'span',labels[id] + (ready ? ' · Reçu' : ' · En attente'));
   item.classList.toggle('received',ready);
  }
 };
 const header = () => {
  const head = add(desk,'header','','team-header');
  const words = add(head,'div');
  add(words,'p',state.links ? 'Régie · Répétition à trois postes' : 'Ta troupe · Poste ' + (state.seat + 1),'mission-tag');
  add(words,'h1',stories[state.story].title);
  add(words,'p',state.opened ? 'Le rideau est levé !' : 'La troupe prépare le spectacle.','team-intro');
  Object.assign(add(head,'img'),illustration(state.story));
  const bar = add(desk,'div','','team-bar');
  const meter = add(bar,'progress');
  meter.max = 3;
  meter.value = progress();
  meter.setAttribute('aria-label','Contributions reçues');
  add(bar,'strong',progress() + ' sur 3 contributions');
  if (!state.links && !state.opened) {
   const row = add(desk,'div','','class-progress');
   row.setAttribute('aria-label','Les autres ateliers');
   updates();
  }
 };
 const showStage = () => {
  const scene = add(desk,'section','','team-desk');
  add(scene,'h2','En scène !');
  render(scene,{id:'representer'},rehearsal(state),null);
 };
 const teacherReview = (card,id) => {
  const criterion=state.criteria[id];
  if (criterion) add(card,'p','À observer · '+criterion,'class-criterion');
  const form=add(card,'form','','class-review');
  const field=add(add(form,'label','Retour à l’élève'),'textarea');
  field.rows=3;
  field.maxLength=500;
  field.required=true;
  field.value=state.reviews[id]||'';
  const sendButton=add(form,'button','Envoyer le retour','team-submit');
  sendButton.type='submit';
  sendButton.dataset.feedback=id;
  form.onsubmit=event=>{
   event.preventDefault();
   send({action:'retour',role:id,comment:field.value});
  };
  if(!state.opened)button(form,'Demander une reprise',()=>{
   if(form.reportValidity())send({action:'reprendre',role:id,comment:field.value});
  }).dataset.revise=id;
 };
 const teacher = () => {
  const work = rehearsal(state);
  if (!state.opened && !progress()) {
   const settings = add(desk,'div','','class-settings');
   const label = add(settings,'label','Histoire et fin');
   const select = add(label,'select');
   stories.forEach((story,i) => story.endings.forEach((ending,j) => {
    const item = add(select,'option',story.title + ' · ' + ending);
    item.value = i * 2 + j;
   }));
   select.value = state.story * 2 + state.ending;
   select.onchange = () => send({action:'histoire',story:Math.floor(select.value/2),ending:Number(select.value)%2});
  }
  add(desk,'h2','Les trois ateliers');
  if (!state.opened) add(desk,'p','Copie un lien par poste. Les élèves peuvent travailler en même temps.');
  const groups = add(desk,'div','','class-grid');
  state.seats.forEach((id,i) => {
   const card = add(groups,'article','','class-card');
   portrait(card,id);
   add(card,'small','Poste ' + (i+1) + ' · ' + (state.done[id] ? 'Reçu' : state.present.includes(i) ? 'En préparation' : 'En attente'));
   add(card,'h3',labels[id]);
   if (state.done[id]) {
    add(card,'p',work[id].text);
    if (state.traces[id]) add(card,'p',state.traces[id],'team-result');
    teacherReview(card,id);
    return;
   }
   if (state.revisions[id]) add(card,'p','Reprise demandée · '+state.reviews[id],'class-hint');
   const link = add(card,'a','Ouvrir le poste ' + (i+1));
   link.href = state.links[i];
   link.target = '_blank';
   link.rel = 'noopener noreferrer';
   link.dataset.invite = id;
   button(card,'Copier le lien',async () => {
    try {
     await navigator.clipboard.writeText(link.href);
     status.textContent = 'Lien du poste ' + (i+1) + ' copié.';
    } catch {
     const field = add(card,'input');
     field.readOnly = true;
     field.value = link.href;
     field.select();
     status.textContent = 'Copie le lien sélectionné.';
    }
   });
   const hint = button(card,state.hints[id] ? 'Indice envoyé' : 'Envoyer un indice',() => send({action:'indice',role:id}));
   hint.dataset.hint = id;
   hint.disabled = !!state.hints[id];
   const other = state.seats.findIndex((key,j) => j > i && !state.done[key]);
   if (other >= 0) button(card,'Échanger avec le poste ' + (other+1),() => send({action:'echanger',first:i,second:other}));
  });
  if (state.opened) showStage();
  else {
   const control = add(desk,'section','','team-desk');
   add(control,'h2','Avant de lever le rideau');
   const verify = add(control,'div','','class-safety');
   const open = button(control,'Lever le rideau',() => send({action:'ouvrir',checks:safety.map((_,i)=>checks.has(i))}),'team-submit');
   open.dataset.action = 'ouvrir';
   const update = () => {open.disabled = progress() !== 3 || checks.size !== 4;};
   safety.forEach((text,i) => {
    const label = add(verify,'label','','team-option');
    const check = add(label,'input');
    check.type = 'checkbox';
    check.dataset.check = i;
    check.checked = checks.has(i);
    check.onchange = () => {
     if (check.checked) checks.add(i);
     else checks.delete(i);
     update();
    };
    add(label,'span',text);
   });
   update();
  }
  button(desk,'Terminer la répétition',() => {
   if (confirm('Fermer les trois postes et terminer cette répétition ?')) send({action:'fermer'});
  });
 };
 const student = () => {
  const id = state.seats[state.seat];
  if(state.reviews[id]){
   const feedback=add(desk,'section','','class-feedback');
   add(feedback,'strong',state.done[id]?'Retour de ton enseignant':'À reprendre');
   add(feedback,'p',state.reviews[id]);
  }
  if (state.opened) return showStage();
  const box = add(desk,'article','','team-desk');
  const title = add(box,'header','','team-role');
  portrait(title,id);
  const text = add(title,'div');
  add(text,'small',state.roles[state.steps[id].role]);
  add(text,'h2',labels[id]);
  add(text,'p',state.steps[id].consigne);
  const task=state.steps[id].piste;
  if(task){
   const note=add(box,'section','','team-task');
   add(note,'strong',task.titre+' · Semaine '+task.semaine);
   add(note,'p',task.consigne);
  }
  if (state.hints[id]) add(box,'p',hints[id],'class-hint');
  const work = rehearsal(state);
  if (state.done[id]) {
   add(box,'h3','Ton travail est dans le carnet de la troupe.');
   add(box,'p',work[id].text,'team-result');
   if(state.traces[id])add(box,'p',state.traces[id]);
   add(box,'p','Le rideau s’ouvrira ici dès que la régie aura donné le signal.');
   return;
  }
  add(box,'p',work['petit-livre'].pages[2],'team-result');
  if(state.revisions[id]){
   const previous=state.revisions[id];
   work[id]=id==='bande-son'?{indices:previous.values,trace:previous.trace}:{index:previous.values[0],trace:previous.trace};
  }
  render(box,state.steps[id],work,result => send({
   action:'envoyer',role:id,story:state.story,ending:state.ending,
   values:id === 'bande-son' ? result.indices : [result.index],trace:result.trace
  }));
 };
 const redraw = next => {
  const current = state;
  state = next;
  if (state.closed) {
   terminated = true;
   desk.replaceChildren();
   add(desk,'h1','La répétition est terminée.');
   return;
  }
  if (current && !state.links && !state.opened && !current.opened &&
      current.reviews[state.seats[state.seat]] === state.reviews[state.seats[state.seat]] &&
      current.story === state.story && current.ending === state.ending &&
      current.seats[state.seat] === state.seats[state.seat]) {
   const id = state.seats[state.seat];
   if (Boolean(state.done[id]) === Boolean(current.done[id])) {
    desk.querySelector('progress').value = progress();
    desk.querySelector('.team-bar strong').textContent = progress() + ' sur 3 contributions';
    if (state.revision !== current.revision) updates();
    if (state.hints[id] && !current.hints[id]) {
     const hint = add(desk.querySelector('.team-desk'),'p',hints[id],'class-hint');
     desk.querySelector('.team-role').after(hint);
    }
    return;
   }
  }
  if (current && state.links && current.revision === state.revision &&
      current.present.length === state.present.length) return;
  if (current && state.opened && current.opened && !state.links) {
   const review=desk.querySelector('.class-feedback');
   const text=state.reviews[state.seats[state.seat]];
   if (text) {
    const card=review||add(desk,'section','','class-feedback');
    card.replaceChildren();
    add(card,'strong','Retour de ton enseignant');
    add(card,'p',text);
    desk.querySelector('.team-bar').after(card);
   }
   return;
  }
  const drafts = new Map();
  for(const field of desk.querySelectorAll('.class-review textarea')){
   const id=field.form.querySelector('[data-feedback]').dataset.feedback;
   if(field.value!==(current?.reviews[id]||''))drafts.set(id,field.value);
  }
  desk.replaceChildren();
  header();
  if (state.links) teacher();
  else student();
  for(const [id,value] of drafts){
   const field=desk.querySelector('[data-feedback="'+id+'"]')?.form.querySelector('textarea');
   if(field)field.value=value;
  }
 };
 async function send(data) {
  if (terminated) return;
  if (pending) {
   if (data) queued = data;
   return;
  }
  clearTimeout(timer);
  pending = true;
  try {
   const response = await fetch('/etat', {
    method:data ? 'POST' : 'GET',headers:{Authorization:'Bearer ' + token,'Content-Type':'application/json'},
    body:data ? JSON.stringify(data) : undefined,signal:AbortSignal.timeout(7000)
   });
   if (response.status === 401) {
    terminated = true;
    network.textContent = 'Lien invalide';
    status.textContent = 'Demande à ton enseignant le lien de ton atelier.';
    return;
   }
   const result = await response.json();
   if (!response.ok) {
    status.textContent = result.error || 'Impossible de transmettre le travail.';
    return;
   }
   network.textContent = 'En ligne';
   if (data) status.textContent = '';
   redraw(result);
  } catch {
   network.textContent = 'Connexion interrompue · Nouvelle tentative…';
   if (data) status.textContent = 'Vérifie si ta contribution est arrivée avant de la renvoyer.';
  } finally {
   pending = false;
   if (queued && !terminated) {
    const action = queued;
    queued = null;
    send(action);
   } else if (!terminated) timer = setTimeout(send,1100);
  }
 }
 send();
})();
