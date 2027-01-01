'use strict';

window.EkoleNotions = (() => {
 const labels = {
  'ccq-005': 'Les messages et les médias',
  'ccq-006': 'Vivre ensemble',
  'us-007': 'Le Nunavik et les communautés inuites',
  'us-008': 'Le territoire et son histoire',
  'als-005': 'Poser des questions en anglais',
  'als-006': 'Raconter en anglais',
  'ap-004': 'Créer avec des matières et des formes',
  'ap-005': 'Imaginer et observer des images',
  'da-004': 'Composer une danse',
  'da-005': 'Inventer des mouvements',
  'eps-005': 'Bouger et jouer en équipe',
  'fls-005': 'Échanger en français',
  'fls-006': 'Lire et écrire des messages',
  'fr-006': 'Comprendre les histoires',
  'fr-009': 'Lire pour s’informer',
  'fr-014': 'Construire des phrases',
  'fr-016': 'Accorder les mots',
  'fr-021': 'Écrire et raconter',
  'ilss-005': 'Lire en français',
  'mu-004': 'Explorer les sons',
  'mu-005': 'Jouer avec sa voix',
  'ad-004': 'Inventer une scène',
  'ad-005': 'Préparer le spectacle',
  'ale-006': 'Comprendre et raconter en anglais',
  'ale-007': 'Découvrir des livres en anglais'
 };

 function theme(course, session) {
  const repere = session.repere || '';
  const math = /^M(\d{2})\b/.exec(repere);
  if (math) {
   const number = Number(math[1]);
   if (number <= 5) return 'Les nombres et les calculs';
   if (number <= 7) return 'Les fractions et les décimaux';
   if (number <= 12) return 'Les formes, les plans et les mesures';
   if (number <= 14) return 'Les données et le hasard';
  }
  if (repere.includes('Univers vivant')) return 'Le vivant';
  if (repere.includes('Univers matériel')) return 'La matière, les forces et l’énergie';
  if (repere.includes('Terre et espace')) return 'La Terre et l’espace';
  return labels[course.id.replace(/^qc-pri-/, '')] || course.titre;
 }

 function groupes(seances, cours) {
  const groups = new Map();
  for (const course of cours) {
   for (const session of seances[course.id] || []) {
    const label = theme(course, session);
    const key = course.discipline + '\n' + label;
    if (!groups.has(key)) groups.set(key, {discipline:course.discipline, theme:label, items:[]});
    groups.get(key).items.push({cours:course.id, seance:session});
   }
  }
  const list = Array.from(groups.values());
  for (const group of list) group.items.sort((a, b) => a.seance.semaine - b.seance.semaine);
  return list.sort((a, b) => a.discipline.localeCompare(b.discipline, 'fr-CA') ||
   a.items[0].seance.semaine - b.items[0].seance.semaine);
 }
 return {groupes};
})();
