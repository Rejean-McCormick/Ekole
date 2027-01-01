'use strict';

// Les propositions sont modifiables et restent dans le carnet de cette troupe.
window.EkoleSpectacle = (() => {
 const stories = [
  {
   title: 'Le renard et la lanterne',
   words: ['renard', 'lanterne', 'forêt'],
   start: 'Un soir, le renard allume sa lanterne à la lisière de la forêt.',
   problem: 'Un coup de vent éteint la flamme. Comment retrouver le chemin du village ?',
   endings: ['Une luciole se pose sur la lanterne. Ensemble, ils éclairent le sentier.',
    'Le renard tend l’oreille. Il reconnaît la cloche du village et la suit.'],
   clues: ['Une mèche en zigzag rappelle le chemin.', 'Une boucle en forme de lune indique la nuit.']
  },
  {
   title: 'Le bateau de papier',
   words: ['bateau', 'rivière', 'message'],
   start: 'Un bateau de papier emporte un message jusqu’à l’autre rive.',
   problem: 'Le courant pousse le bateau dans les roseaux. Le message va se mouiller !',
   endings: ['Une grenouille pousse le bateau du bout du nez et le libère.',
    'Une petite vague soulève le bateau et le dépose sur la rive.'],
   clues: ['Une mèche en vague suit le courant.', 'Deux boucles dessinent les plis du bateau.']
  },
  {
   title: 'La porte des nuages',
   words: ['nuage', 'clé', 'ciel'],
   start: 'Dans le ciel, un petit nuage découvre une porte dorée.',
   problem: 'La porte est fermée et la clé a disparu dans la brume.',
   endings: ['Le soleil traverse la brume. La clé brille au bout d’un rayon.',
    'Le nuage souffle doucement. La brume s’écarte et la clé apparaît.'],
   clues: ['Une mèche en spirale imite la brume.', 'Une frange en pointe dessine une clé.']
  }
 ];

 function illustration(index, page=0, ending=0) {
  const fox = ['lanterne','vent',ending === 1 ? 'cloche' : 'luciole'];
  const name = index === 1 ? 'bateau' : index === 2 ? 'nuages' : fox[page];
  const captions = {
   lanterne:'Le renard tient une lanterne allumée sous la lune.',
   vent:'La lanterne est éteinte. Les feuilles tourbillonnent.',
   luciole:'Une luciole éclaire la lanterne du renard.',
   cloche:'Le renard écoute la cloche du village.',
   bateau:'Un bateau de papier transporte un message sur la rivière.',
   nuages:'Un petit nuage découvre une clé près d’une porte dorée.'
  };
  return {src:'/media/spectacle-'+name+'.webp',alt:captions[name]};
 }

 function add(parent, tag, text, cls) {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (cls) el.className = cls;
  parent.append(el);
  return el;
 }

 function options(parent, title, name, values, selected = 0) {
  const group = add(parent, 'fieldset', '', 'team-options');
  add(group, 'legend', title);
  values.forEach((text, index) => {
   const label = add(group, 'label', '', 'team-option');
   const radio = add(label, 'input');
   radio.type = 'radio';
   radio.name = name;
   radio.value = String(index);
   radio.checked = index === selected;
   add(label, 'span', text);
  });
  return group;
 }

 function field(parent, label, name, value, multiline = false) {
  const input = add(add(parent, 'label', label), multiline ? 'textarea' : 'input');
  input.name = name;
  input.value = value;
  input.maxLength = multiline ? 240 : 40;
  input.required = true;
  if (multiline) input.rows = 2;
  input.oninput = () => input.setCustomValidity('');
  return input;
 }

 const voices = [
  'À deux voix : une personne lit, l’autre reprend les derniers mots.',
  'Avec un partenaire : je lis et mon partenaire montre les mots du doigt.'
 ];
 const sounds = [
  ['Frotter les mains', 'Froisser doucement du papier'],
  ['Tapoter deux doigts sur la table', 'Souffler doucement'],
  ['Frapper doucement dans ses mains', 'Faire bruisser une feuille']
 ];
 function finaleSounds(story,ending) {
  if (story !== 0) return sounds;
  const finale = ending ? ['Imiter la cloche avec la voix', 'Tapoter doucement un verre avec un doigt']
   : ['Chuchoter comme une luciole', 'Faire bruisser une feuille'];
  return [sounds[0], sounds[1], finale];
 }
 function rehearsal({story,ending,done,traces}) {
  const item = stories[story];
  const work = {
   'vote-theme': {index:story},
   'petit-livre': {title:item.title,ending,pages:[item.start,item.problem,item.endings[ending]]},
   distribution: {text:'Les trois ateliers se préparent ensemble.'},
   rehearsal: true
  };
  for (const [id, values] of Object.entries(done)) {
   if (id === 'bande-son') {
    const cues = values.map((value,i) => finaleSounds(story,ending)[i][value]);
    work[id] = {cues,text:cues.join(' → ')};
   } else {
    const options = id === 'lecture-voix' ? voices : item.clues;
    work[id] = {text:options[values[0]]};
   }
   if (traces?.[id]) work[id].trace = traces[id];
  }
  return work;
 }

 function render(host, step, done, submit) {
  const form = add(host, 'form', '', 'team-form');
  const previous = done[step.id];
  const value = name => form.elements.namedItem(name).value.trim();
  const choice = name => Number(value(name));
  const selected = done['vote-theme']?.index;
  const story = stories[selected];
  const book = done['petit-livre'];
  const prompts = {
   idees:'Quel est le but de chaque personnage ? Écris une courte idée par histoire.',
   'mots-cles':'Comment vas-tu faire ressortir les mots importants sur l’affiche ?',
   'vote-theme':'Explique le résultat en donnant le nombre de voix pour chaque histoire.',
   'petit-livre':'Quel détail de la couverture annonce le problème ?',
   distribution:'Qui s’occupe des accessoires ? Comment participer sans parler devant le public ?',
   'station-personnage':'Décris le geste à montrer au public et ce qu’il révèle.',
   'lecture-voix':'Recopie le passage du problème en marquant deux pauses avec le signe /.',
   'bande-son':'Indique où tu feras une pause et comment la troupe reconnaîtra tes trois sons.',
   scene:'Décris le plan de la scène. Où sont le public et les entrées ? Quel geste donne le signal ?',
   representer:'Après le commentaire du public, que changeras-tu à la prochaine répétition ?'
  };
  function finish(label, collect) {
   const trace = step.piste && !done.guided ? field(form,prompts[step.id],'production',previous?.trace || '',true) : null;
   if (trace) {
    trace.maxLength = 500;
    trace.placeholder = 'Écris ici ton idée pour la troupe…';
   }
   const send = add(form, 'button', label, 'team-submit');
   send.type = 'submit';
   form.onsubmit = event => {
    event.preventDefault();
    for (const input of form.querySelectorAll('input[type=text],textarea')) {
     if (!input.value.trim()) {
      input.setCustomValidity('Ajoute quelques mots pour la troupe.');
      input.reportValidity();
      return;
     }
    }
    const result=collect();
    if (trace) result.trace=trace.value.trim();
    submit(result);
   };
  }
  function result(text) {
   return add(form, 'p', text, 'team-result');
  }
  function useChoice(title, values, label) {
   options(form, title, 'option', values, previous?.index);
   finish(label, () => ({index: choice('option'), text: values[choice('option')]}));
  }
  switch (step.id) {
  case 'idees': {
   add(form, 'p', 'Trois histoires attendent leurs mots magiques. Change un mot ou garde les idées de la troupe.');
   stories.forEach((item, i) => {
    const card = add(form, 'fieldset', '', 'team-options');
    add(card, 'legend', item.title);
    const cover = add(card, 'img', '', 'story-cover');
    Object.assign(cover,illustration(i));
    item.words.forEach((word, j) => field(card, 'Mot ' + (j + 1), 'mot-' + i + '-' + j,
     previous?.words[i][j] ?? word));
   });
   finish('Envoyer les idées à la rédaction', () => ({
    words: stories.map((item, i) => item.words.map((_, j) => value('mot-' + i + '-' + j))),
    text: stories.map((item,i) => item.title + ' : ' + item.words.map((_,j) => value('mot-' + i + '-' + j)).join(', ')).join(' · ')
   }));
   break;
  }
  case 'mots-cles': {
   const words = done.idees.words;
   add(form, 'p', 'Quel mot devrait apparaître en grand sur chaque affiche ?');
   stories.forEach((item, i) => options(form, item.title, 'mot-' + i, words[i], previous?.indices[i]));
   const poster=add(form,'div','','team-poster');
   function displayPoster() {
    poster.replaceChildren();
    stories.forEach((item,i) => {
     const card=add(poster,'section');
     add(card,'small',item.title);
     const index=choice('mot-'+i);
     add(card,'strong',words[i][index]);
     add(card,'p',words[i].filter((_,j)=>j!==index).join(' · '));
    });
   }
   form.onchange=displayPoster;
   displayPoster();
   finish('Afficher les trois thèmes', () => {
    const indices = stories.map((_, i) => choice('mot-' + i));
    const posters = words.map((list, i) => ({
     key: list[indices[i]], details: list.filter((_, j) => j !== indices[i])
    }));
    return {indices, posters, text: posters.map((item,i) => stories[i].title + ' : ' + item.key + ' (' + item.details.join(', ') + ')').join(' · ')};
   });
   break;
  }
  case 'vote-theme': {
   const posters = done['mots-cles'].posters;
   const titles = stories.map(item => item.title);
   const ballot = titles.map((title, i) => title + ' — ' + posters[i].key);
   add(form, 'p', 'Chaque membre de la troupe choisit une histoire. En cas d’égalité, on tire un titre au sort.');
   ['Lou', 'Sam', 'Noa'].forEach((name, i) =>
    options(form, 'Le vote de ' + name, 'vote-' + (i + 1), ballot, previous?.votes[i] ?? [0, 0, 1][i]));
   const summary = result('');
   summary.setAttribute('role', 'status');
   function count() {
    const votes = [1, 2, 3].map(i => choice('vote-' + i));
    const totals = titles.map((_, i) => votes.filter(v => v === i).length);
    const leaders = totals.map((n, i) => n === Math.max(...totals) ? i : -1).filter(i => i >= 0);
    summary.textContent = titles.map((title, i) => title + ' · ' + totals[i]).join(' / ');
    return {votes, leaders};
   }
   form.onchange = count;
   count();
   finish('Choisir l’histoire de la troupe', () => {
    const {votes, leaders} = count();
    const index = leaders[Math.floor(Math.random() * leaders.length)];
    const title = titles[index];
    return {index, title, votes, text: title + (leaders.length > 1 ? ' · tirage au sort' : ' · choix de la troupe') + ' — ' + summary.textContent};
   });
   break;
  }
  case 'petit-livre': {
   const name = field(form, 'Titre de la couverture', 'titre', previous?.title ?? story.title);
   const keyword = done['mots-cles'].posters[selected].key;
   add(form, 'p', 'Le mot choisi pour l’affiche est « ' + keyword + ' ». Où pourrais-tu le glisser ?');
   field(form, 'Début', 'debut', previous?.pages[0] ?? story.start, true);
   field(form, 'Problème', 'probleme', previous?.pages[1] ?? story.problem, true);
   const ending = options(form, 'Comment se termine l’aventure ?', 'fin', story.endings, previous?.ending);
   const last = field(form, 'Dernière page', 'derniere-page', previous?.pages[2] ?? story.endings[0], true);
   ending.onchange = () => {
    last.value = story.endings[choice('fin')];
    last.setCustomValidity('');
   };
   finish('Fermer le livre et le transmettre', () => ({
    title: name.value.trim(), ending: choice('fin'),
    pages: [value('debut'), value('probleme'), value('derniere-page')], text: value('titre') + ' · 3 pages'
   }));
   break;
  }
  case 'distribution':
   result(book.title);
   result(book.pages.join('\n\n'));
   useChoice('Qui raconte et qui joue ?', [
    'Lou raconte le début. Sam joue le personnage. Noa montre le décor et raconte la fin.',
    'Sam raconte le début. Noa joue le personnage. Lou montre le décor et raconte la fin.'
   ], 'Réunir les trois ateliers');
   break;
  case 'station-personnage':
   result(book.title + ' · ' + done.distribution.text);
   useChoice('Mime une coiffure avec tes doigts. Quel indice donnes-tu au public ?', story.clues,
    'Envoyer l’indice au régisseur');
   break;
  case 'lecture-voix':
   result(book.pages[1]);
   useChoice('Essaie de lire le passage. Comment veux-tu partager ta voix ?', voices,
    'Transmettre la façon de lire');
   break;
  case 'bande-son': {
   result(book.title);
   const choices = finaleSounds(selected,book.ending);
   const names = ['debut', 'tension', 'finale'];
   ['Au début', 'Quand le problème arrive', 'À la fin'].forEach((label, i) =>
    options(form, label, names[i], choices[i], previous?.indices[i]));
   finish('Envoyer les trois sons au régisseur', () => {
    const indices = names.map(choice);
    const cues = choices.map((set, i) => set[indices[i]]);
    return {indices, cues, text: cues.join(' → ')};
   });
   break;
  }
  case 'scene': {
   for (const [id,title] of [['station-personnage','Personnage'],['lecture-voix','Lecture'],['bande-son','Sons']]) {
    const item=done[id];
    result(title + ' · ' + item.text + (item.trace ? ' — ' + item.trace : ''));
   }
   const group = add(form, 'fieldset', '', 'team-options');
   add(group, 'legend', 'Vérifie les quatre points avec la troupe.');
   for (const item of ['Le passage est libre.', 'Les accessoires sont sécuritaires.',
    'Chacun connaît son tour.', 'Tout le monde peut participer à sa façon.']) {
    const label = add(group, 'label', '', 'team-option');
    const check = add(label, 'input');
    check.type = 'checkbox';
    check.required = true;
    check.checked = Boolean(previous);
    add(label, 'span', item);
   }
   finish('Lever le rideau', () => ({text: 'La scène est prête. Les trois ateliers sont réunis.'}));
   break;
  }
  case 'representer': {
   add(form, 'h3', book.title);
   result(done.distribution.text);
   result('Indice · ' + done['station-personnage'].text);
   result('Lecture · ' + done['lecture-voix'].text);
   for (const id of ['station-personnage','lecture-voix','bande-son','scene']) {
    if (done[id]?.trace) result(done[id].trace);
   }
   const moments = ['Début', 'Problème', 'Fin'];
   const stage = add(form, 'section', '', 'team-stage');
   stage.dataset.story = selected;
   const art = add(stage,'img');
   art.alt = '';
   const caption = add(stage, 'div', '', 'team-caption');
   caption.setAttribute('aria-live', 'polite');
   const controls = add(form, 'div', '', 'team-actions');
   const pages = moments.map((name, i) => {
    const button = add(controls, 'button', name, 'team-back');
    button.type = 'button';
    button.onclick = () => present(i);
    return button;
   });
   const review = submit && field(form, 'Que dit le public de l’histoire ?', 'retour',
    previous?.text ?? 'J’ai aimé la surprise à la fin !', true);
   function present(index) {
    stage.dataset.page = index;
    Object.assign(art, illustration(selected,index,book.ending));
    caption.replaceChildren();
    add(caption, 'strong', moments[index] + ' · ' + done['bande-son'].cues[index]);
    add(caption, 'p', book.pages[index]);
    pages.forEach((button, i) => button.setAttribute('aria-pressed', String(i === index)));
    if (review) {
     review.parentElement.hidden = index !== 2;
     form.querySelector('.team-submit').hidden = index !== 2;
     const trace = form.elements.namedItem('production');
     if (trace) trace.parentElement.hidden = index !== 2;
    }
   }
   if (submit) finish('Partager le mot du public', () => ({text: value('retour')}));
   present(0);
   break;
  }
  }
 }
 return {render,illustration,rehearsal,stories};
})();
