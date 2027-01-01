'use strict';

// Une répétition locale. Les dépendances viennent du plan Akor de la mission.
window.EkoleEquipe = (() => {
 const titles = {
  idees:'Les idées', 'mots-cles':'L’affiche', 'vote-theme':'Le vote',
  'petit-livre':'Le petit livre', distribution:'La distribution',
  'station-personnage':'Le personnage', 'lecture-voix':'La voix',
  'bande-son':'Les sons', scene:'La régie', representer:'Le spectacle'
 };
 const add = (parent, tag, text, cls) => {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (cls) el.className = cls;
  parent.append(el);
  return el;
 };
 const button = (parent, text, click, cls) => {
  const el = add(parent, 'button', text, cls);
  el.type = 'button';
  el.onclick = click;
  return el;
 };

 async function open(preview) {
  const {mission, roles, etapes: steps} = preview;
  const guided = new URLSearchParams(location.search).get('visite') === '1';
  const requested = new URLSearchParams(location.search).get('etape');
  const key = 'ekole-troupe:' + mission.id + ':' + preview.version_plan + (guided ? ':guidee' : '');
  let done = {};
  try { done = JSON.parse(sessionStorage.getItem(key)) || {}; } catch {}
  const available = step => step.precedents.every(id => done[id]);
  const find = id => steps.find(step => step.id === id);
  const root = document.querySelector('#mission');
  root.classList.add('team');
  const portraits = await fetch('/api/personnages/catalogue.json').then(r => r.json()).catch(() => null);
  window.EkolePersonnages.configure(portraits);
  const portrait = (host, role) => window.EkolePersonnages.role(host, role, roles[role], true);
  const save = () => {
   try { sessionStorage.setItem(key, JSON.stringify(done)); } catch {}
  };
  const jump = el => {
   el.focus({preventScroll:true});
   el.scrollIntoView({block:'start', behavior:'instant'});
  };
  const header = () => {
   const head = add(root, 'header', '', 'team-header');
   const words = add(head, 'div');
   add(words, 'p', '3e année · ' + Object.keys(roles).length + ' rôles · ' + steps.length + ' étapes', 'mission-tag');
   add(words, 'h1', mission.titre);
   const intro = add(words, 'p', 'Le village attend notre spectacle. Qui écrira l’histoire ? Qui lui donnera une voix ?');
   intro.className = 'team-intro';
   const art = add(head, 'img');
   const theme = done['vote-theme']?.index;
   Object.assign(art, window.EkoleSpectacle.illustration(theme));
  };
  const show = (id, move = true, previous = null) => {
   root.replaceChildren();
   header();
   const step = find(id);
   const finished = steps.filter(s => done[s.id]).length;
   const bar = add(root, 'div', '', 'team-bar');
   const progress = add(bar, 'progress');
   progress.max = steps.length;
   progress.value = finished;
   progress.setAttribute('aria-label','Avancement de la troupe');
   add(bar, 'strong', finished + ' sur ' + steps.length + ' étapes');
   if (step) button(bar, 'Voir la troupe', () => show(null), 'team-back');
   const map = add(root, 'nav', '', 'team-map');
   map.setAttribute('aria-label','Étapes de la troupe');
   for (const [i, item] of steps.entries()) {
    const locked = !available(item);
    const tile = button(map, '', () => show(item.id), 'team-tile');
    tile.dataset.step = item.id;
    tile.disabled = locked;
    if (item === step) tile.setAttribute('aria-current','step');
    add(tile, 'span', done[item.id] ? '✓' : String(i + 1), 'team-number');
    portrait(tile, item.role);
    add(tile, 'strong', titles[item.id] || roles[item.role]);
    add(tile, 'small', roles[item.role]);
    const needed = item.precedents.filter(dep => !done[dep]).map(dep => titles[dep]);
    if (locked) add(tile, 'small', 'Avant : ' + needed.join(' · '), 'team-wait');
   }
   if (!step) {
    const intro = add(root, 'div', '', 'team-welcome');
    const next = steps.find(item => !done[item.id] && available(item));
    add(intro,'h2',next ? 'À qui le tour ?' : 'La troupe a terminé !');
    add(intro,'p', next ? 'Chaque rôle transmet son travail au suivant. Choisis une étape ouverte. Tes idées restent dans cet onglet.' :
     'Retrouve le livre, la mise en scène et les impressions du public.');
    button(intro, next ? (finished ? 'Continuer la mission' : 'Commencer avec l’écrivain') : 'Revoir le spectacle',
     () => show(next?.id || 'representer'), 'team-submit');
    if (finished) button(intro, 'Recommencer', () => {
     if (confirm('Effacer les idées de cette troupe et recommencer ?')) {
      done = {};
      save();
      show(null);
     }
    }, 'team-back');
    if (move) jump(bar);
    return;
   }
   const desk = add(root, 'article', '', 'team-desk');
   desk.dataset.current = step.id;
   desk.tabIndex = -1;
   const top = add(desk,'header','','team-role');
   portrait(top,step.role);
   const words = add(top,'div');
   add(words,'small',roles[step.role] + ' · Étape ' + (steps.indexOf(step) + 1));
   add(words,'h2',titles[step.id]);
   add(words,'p',step.consigne);
   if (step.piste) {
    const task = add(desk,'section','','team-task');
    add(task,'strong','À transmettre');
    add(task,'p',step.piste.consigne);
    const link = add(task,'a','Voir la séance · ' + step.piste.titre);
    link.href = step.piste.url + '&equipe=1';
    link.target='_blank';
    link.rel='noopener noreferrer';
    link.textContent+=' ↗';
   }
   const incoming = step.precedents.filter(dep => done[dep]);
   if (incoming.length) {
    const handoff = add(desk,'div','','team-handoff');
    for (const dep of incoming) {
     const source = find(dep);
     const card = add(handoff,'section');
     add(card,'strong', roles[source.role] + ' → ' + roles[step.role]);
     add(card,'p', done[dep].text);
     if (done[dep].trace) add(card,'p',done[dep].trace);
    }
   }
   if (done[id] && id === 'representer') {
    const finale = add(desk,'section','','team-saved');
    window.EkoleSpectacle.render(finale, step, done, null);
    add(finale,'h3','Le mot du public');
    add(finale,'p',done[id].text);
    if (done[id].trace) add(finale,'p',done[id].trace);
    button(finale,'Voir le carnet de la troupe', () => show(null), 'team-submit');
   } else if (done[id]) {
    const result = add(desk,'section','','team-saved');
    add(result,'h3','Ta contribution');
    add(result,'p',done[id].text);
    if (done[id].trace) add(result,'p',done[id].trace);
    const following = steps.filter(s => !done[s.id] && available(s));
    if (following.length > 1) add(result,'h3','Les ateliers ouverts');
    const actions = add(result,'div','','team-actions');
    for (const next of following) {
     button(actions, titles[next.id] + ' →', () => show(next.id), 'team-submit').dataset.next = next.id;
    }
    if (!following.length) button(actions,'Voir le carnet de la troupe', () => show(null),'team-submit');
    button(actions,'Modifier ma contribution', () => {
     const remove = new Set([id]);
     for (const item of steps) {
      if (item.precedents.some(dep => remove.has(dep))) remove.add(item.id);
     }
     if ([...remove].some(dep => dep !== id && done[dep]) &&
       !confirm('Les étapes qui dépendent de ta contribution seront à refaire. Continuer ?')) return;
     const previous = done[id];
     for (const dep of remove) delete done[dep];
     save();
     show(id, true, previous);
    },'team-back');
   } else {
    const values = {...done, guided};
    if (previous) values[id]=previous;
    window.EkoleSpectacle.render(desk, step, values, result => {
     done[id] = result;
     save();
     show(id);
    });
   }
   if (move) jump(desk);
  };
  document.title = mission.titre + ' · Ékole';
  const initial = find(requested);
  show(initial && available(initial) ? initial.id : null, Boolean(initial));
 }
 return {open};
})();
