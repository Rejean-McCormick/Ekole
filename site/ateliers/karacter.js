'use strict';

const portraits = [
  ['jardinier', 'Jardinage'],
  ['cuisinier', 'Cuisine'],
  ['explorateur', 'Exploration'],
  ['peintre', 'Peinture'],
];

const intentions = [
  'Aider une personne qui en a besoin',
  'Comprendre comment les choses fonctionnent',
  'Essayer une idée nouvelle',
];

const scenes = [
  {
    title: 'Un message mouillé',
    opening: 'Une enveloppe tombe dans une flaque. Le message est encore lisible par endroits, mais le papier se déchire au moindre mouvement.',
    choices: [
      ['Cherche un morceau de carton pour soulever le message.', 'Le carton garde le papier à plat. Une fois l’enveloppe sèche, quelques mots réapparaissent.'],
      ['Demande à deux personnes de chercher la personne qui a écrit le message.', 'Une des personnes se rappelle avoir vu l’enveloppe près de l’entrée. Le groupe va s’y renseigner.'],
      ['Recopie les mots visibles sans toucher au papier.', 'Les mots « quatre pots » donnent une piste. Il faut maintenant trouver de quels pots il s’agit.'],
    ],
  },
  {
    title: 'Une fête sous la pluie',
    opening: 'Une averse commence juste avant la fête. La grande table est prête dehors et tout le monde attend le signal pour venir.',
    choices: [
      ['Invite les gens à déplacer la table sous l’abri.', 'Le groupe s’organise et réussit à mettre la table au sec avant le début de la fête.'],
      ['Repère les trois choses les plus fragiles et les met à l’abri.', 'Les cartes et les dessins restent secs. Quelqu’un apporte ensuite des serviettes pour essuyer la table.'],
      ['Transforme l’accueil en jeu de pistes à l’intérieur.', 'Des flèches conduisent les invités jusqu’au nouveau lieu de la fête.'],
    ],
  },
  {
    title: 'Le plan a disparu',
    opening: 'Il manque le plan de l’exposition. Une classe arrive dans quelques minutes et les objets ne sont pas encore à leur place.',
    choices: [
      ['Demande à chaque personne de dire ce dont elle se souvient.', 'En assemblant les souvenirs, le groupe retrouve les trois grandes parties du plan.'],
      ['Observe les étiquettes et essaie de retrouver l’ordre.', 'Les dates forment un premier parcours. Il reste à trouver une place pour les objets sans date.'],
      ['Invente un nouveau parcours en trois arrêts.', 'La classe arrive juste à temps pour essayer le nouveau parcours et proposer un quatrième arrêt.'],
    ],
  },
];

const profile = document.querySelector('#personnage');
const scenePanel = document.querySelector('#scene');
const storyPanel = document.querySelector('#fin');
const nameField = document.querySelector('#nom');
const portraitField = document.querySelector('#portrait');
const intentionField = document.querySelector('#but');
const sceneField = document.querySelector('#situation');
const avatar = document.querySelector('#image-personnage');
const namePreview = document.querySelector('#nom-apercu');
const intentionPreview = document.querySelector('#but-apercu');
const reactions = document.querySelector('#reactions');
const story = document.querySelector('#recit-fin');
let activeScene;
let storyText;

for (const [key, label] of portraits) portraitField.add(new Option(label, key));
intentions.forEach((text, index) => intentionField.add(new Option(text, index)));
scenes.forEach((scene, index) => sceneField.add(new Option(scene.title, index)));

function updatePreview() {
  const name = nameField.value.trim();
  const role = portraitField.selectedOptions[0].text;
  const src = `/api/personnages/image/libre-${portraitField.value}-neutre`;
  namePreview.textContent = name || 'Ton personnage';
  intentionPreview.textContent = intentionField.selectedOptions[0].text;
  avatar.alt = `Personnage · ${role}`;
  if (avatar.getAttribute('src') !== src) avatar.src = src;
}

function showPanel(panel, focus) {
  profile.hidden = panel !== profile;
  scenePanel.hidden = panel !== scenePanel;
  storyPanel.hidden = panel !== storyPanel;
  focus.focus();
}

function finishStory(action, consequence) {
  storyText = [
    activeScene.title,
    `${nameField.value.trim()} veut ${intentionField.selectedOptions[0].text.toLocaleLowerCase('fr-CA')}.`,
    activeScene.opening,
    `${nameField.value.trim()} ${action[0].toLocaleLowerCase('fr-CA')}${action.slice(1)}`,
    consequence,
  ];
  story.replaceChildren();
  for (const line of storyText.slice(1)) {
    const paragraph = document.createElement('p');
    paragraph.textContent = line;
    story.append(paragraph);
  }
  showPanel(storyPanel, document.querySelector('#titre-fin'));
}

profile.addEventListener('submit', event => {
  event.preventDefault();
  if (!nameField.value.trim()) {
    nameField.setCustomValidity('Écris un prénom inventé.');
    nameField.reportValidity();
    return;
  }
  activeScene = scenes[Number(sceneField.value)];
  const title = document.querySelector('#titre-scene');
  title.textContent = activeScene.title;
  document.querySelector('#recit-scene').textContent = activeScene.opening;
  reactions.replaceChildren();
  for (const [action, consequence] of activeScene.choices) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = action;
    button.addEventListener('click', () => finishStory(action, consequence));
    reactions.append(button);
  }
  showPanel(scenePanel, title);
});

nameField.addEventListener('input', () => nameField.setCustomValidity(''));
profile.addEventListener('input', updatePreview);
document.querySelector('#modifier').addEventListener('click', () => showPanel(profile, nameField));
document.querySelector('#rejouer').addEventListener('click', () => showPanel(scenePanel, document.querySelector('#titre-scene')));
document.querySelector('#telecharger-recit').addEventListener('click', () => {
  const href = URL.createObjectURL(new Blob([storyText.join('\r\n\r\n')], {type: 'text/plain;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = href;
  link.download = 'mon-recit-karacter.txt';
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 1000);
});

updatePreview();
