'use strict';

(() => {
  const rounds = [
    {
      words: ['Ce matin,', 'Mila prépare', 'trois sacs de graines.'],
      pause: 0,
      instruction: 'Place une pause après les mots qui disent quand l’action se passe.',
      hint: 'Les mots « Ce matin » indiquent quand se passe l’action.'
    },
    {
      words: ['Maya range', 'les cartes,', 'puis elle ferme', 'la boîte.'],
      pause: 1,
      instruction: 'Place une pause entre les deux actions de Maya.',
      hint: 'La première action est de ranger les cartes.'
    },
    {
      words: ['Dans la cour,', 'Léo demande :', '« On répète', 'tous ensemble? »'],
      pause: 1,
      instruction: 'Place une pause juste avant les paroles de Léo.',
      hint: 'Léo dit « On répète tous ensemble? ».'
    }
  ];
  const element = id => document.getElementById(id);
  const title = element('phrase-title');
  const feedback = element('feedback');
  const guide = element('lecture');
  const advance = element('avancer');
  const segments = Array.from({length: 3}, () => document.createElement('span'));
  element('segments').append(...segments);

  let roundIndex = 0;
  let stage = 0;
  let spokenGroups = [];

  function presentStage() {
    segments.forEach((segment, i) => segment.classList.toggle('khorus-active', i === stage));
    element('repere').textContent = spokenGroups[stage];
    const lastRound = roundIndex === rounds.length - 1;
    advance.textContent = ['Faire la pause', 'Lire la suite', lastRound ? 'Terminer' : 'Phrase suivante'][stage];
  }

  function choosePause(after) {
    const round = rounds[roundIndex];
    if (after !== round.pause) {
      feedback.textContent = round.hint;
      feedback.classList.add('khorus-erreur');
      return;
    }
    spokenGroups = [round.words.slice(0, after + 1).join(' '), 'Pause', round.words.slice(after + 1).join(' ')];
    stage = 0;
    element('decoupage').hidden = true;
    guide.hidden = false;
    title.textContent = 'Lis à ton rythme';
    presentStage();
    title.focus();
  }

  function showRound({focus = true} = {}) {
    const round = rounds[roundIndex];
    const phrase = element('phrase');
    phrase.replaceChildren();
    for (const [i, words] of round.words.entries()) {
      const chunk = document.createElement('span');
      chunk.className = 'khorus-space';
      const label = document.createElement('span');
      label.textContent = words;
      chunk.append(label);
      if (i < round.words.length - 1) {
        const pause = document.createElement('button');
        pause.type = 'button';
        pause.textContent = '|';
        pause.setAttribute('aria-label', `Faire une pause après ${words.replace(/[,:]$/, '')}`);
        pause.addEventListener('click', () => choosePause(i));
        chunk.append(pause);
      }
      phrase.append(chunk);
    }
    title.textContent = 'Place ta pause';
    element('progression').textContent = `Phrase ${roundIndex + 1} sur ${rounds.length}`;
    element('consigne').textContent = round.instruction;
    feedback.textContent = 'Choisis un trait dans la phrase.';
    feedback.classList.remove('khorus-erreur');
    guide.hidden = true;
    element('fin').hidden = true;
    element('decoupage').hidden = false;
    if (focus) title.focus();
  }

  advance.addEventListener('click', () => {
    if (stage < 2) {
      stage++;
      presentStage();
    } else if (++roundIndex < rounds.length) {
      showRound();
    } else {
      guide.hidden = true;
      element('fin').hidden = false;
      title.textContent = 'Mon prochain essai';
      element('progression').textContent = 'Les trois phrases sont terminées';
      title.focus();
    }
  });

  element('reprendre').addEventListener('click', () => {
    stage = 0;
    presentStage();
    advance.focus();
  });

  const reflections = [...element('reflection').querySelectorAll('button')];
  reflections.forEach(choice => choice.addEventListener('click', () => {
    reflections.forEach(button => button.setAttribute('aria-pressed', String(button === choice)));
    element('conseil').textContent = choice.dataset.tip;
  }));
  element('rejouer').addEventListener('click', () => {
    roundIndex = 0;
    reflections.forEach(button => button.setAttribute('aria-pressed', 'false'));
    element('conseil').textContent = '';
    showRound();
  });

  showRound({focus: false});
})();
