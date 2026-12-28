'use strict';
// A read-only view of existing private teacher APIs. No new publication,
// permission, role assignment, external requests or independent data store.
window.EkolePilotage = async (root, {make, button, json, cfg, pack, navigate, selectCourse, isCurrent}) => {
  make(root, 'h2', '', 'Pilotage de l’école');
  make(root, 'p', 'b3-intro', (pack.nom || 'Ékole') + ' · ' + pack.cours.length + ' cours · ' +
    (cfg.edition ? 'Atelier local en édition' : 'Atelier en lecture seule'));
  const note = make(root, 'p', 'b3-notice', 'Les ressources compilées, la relecture et la diffusion locale sont des états distincts. Aucun contenu n’est publié ici.');
  const cards = make(root, 'div');
  const call = async (active, url) => {
    if (!active) return {state:'inactive'};
    try { return {state:'ok', data:await json(url)}; }
    catch (_) { return {state:'error'}; }
  };
  const [lessons, banks, univers, coverage, scenarios, graph] = await Promise.all([
    call(cfg.lecons_locales, '/api/lecons-locales.json'),
    call(cfg.banques_questions, '/api/banques-locales.json'),
    call(cfg.univers, '/api/univers.json'),
    call(cfg.banque_scenarios, '/api/activites-locales/couverture.json'),
    call(cfg.banque_scenarios, '/api/activites-locales/scenarios.json'),
    call(pack.id==='primaire-qc', '/api/integrations/graphe-prive.json'),
  ]);
  if (!isCurrent()) return;
  const card = (title, source, detail, section, label, unavailable) => {
    const node = make(cards, 'section', 'b3-child-card');
    make(node, 'h3', '', title);
    if (source.state === 'ok') {
      try {
        make(node, 'p', '', detail(source.data));
        if (section) button(node, label, () => navigate(section), 'b3-secondary');
      } catch (_) { make(node, 'p', 'b3-error', 'Réponse inattendue : vérifier le catalogue actif.'); }
    } else {
      make(node, 'p', source.state === 'error' ? 'b3-error' : 'b3-note',
        source.state === 'error' ? 'Lecture impossible : réessayer ou vérifier le catalogue.' : unavailable);
    }
    return node;
  };
  card('Leçons structurées', lessons, paths => {
    const rows = paths.flatMap(path => path.courses);
    const n = key => rows.filter(x => x[key] === true).length;
    return n('seeded')+' / '+rows.length+' préremplies · '+n('draft')+' brouillons de travail · '+
      n('reviewed')+' revues enregistrées · '+rows.filter(x=>x.publication_state==='publie_local_b2').length+' diffusions B2 actives · '+rows.filter(x=>x.publication_state==='retire_local_b2').length+' retraits. Les pilotes historiques ne sont pas comptés.';
  }, 'lessons', 'Préparer et relire les leçons',
    'Profil minimal ou corpus sans catalogue B2. Québec : lancer le profil Préparation, puis Enseignant.');
  card('Couverture visible dans l’espace élève', coverage, rows =>
    rows.filter(x => x.lecon_eleve).length+' / '+rows.length+' leçons accessibles localement (dont '+rows.filter(x=>x.etat_publication_eleve==='pilote_legacy').length+' anciens pilotes non validés) · '+
    rows.reduce((n,x)=>n+x.activites.length,0)+' activités de base · '+
    rows.reduce((n,x)=>n+x.variantes.length,0)+' variantes · '+
    rows.reduce((n,x)=>n+x.micro_mondes.length,0)+' micro-mondes. Accessibilité locale ≠ homologation.',
    'coverage', 'Voir la couverture', 'Catalogue cumulatif non chargé pour ce pack.');
  card('Univers de la classe', univers, data =>
    data.choices.length+' / '+data.themes.length+' univers ouverts. Les autres restent réservés à la préparation.',
    'univers', 'Configurer les univers', 'Univers non activés pour ce profil.');
  card('Banques de questions', banks, rows =>
    rows.length+' banques · '+rows.reduce((n,x)=>n+x.reviewed,0)+' / '+
    rows.reduce((n,x)=>n+x.items,0)+' questions revues pour essai local.',
    'banks', 'Ouvrir les banques', 'Catalogue de banques non chargé.');
  card('Situations et activités', scenarios, rows => rows.length+' trames disponibles pour préparation.',
    'scenarios', 'Explorer les scénarios', 'Trames non chargées dans ce profil.');
  if (pack.id==='primaire-qc') {
    const node=card('Graphe pédagogique de référence',graph,data=>{
      const a=data.audit;
      return a.canonical_relations+' relations canoniques · '+a.canonical_requires+' prérequis · '+
        a.public_relations+' relations projetées pour la navigation élève. Les liens ne débloquent pas automatiquement une leçon.';
    },null,'','Graphe réservé au corpus propriétaire Québec.');
    if (graph.state==='ok' && graph.data?.format==='ekole.graph-review/2') {
      const data=graph.data;
      const details=make(node,'details'); make(details,'summary','','Explorer les liens par cours');
      const lab=make(details,'label','','Cours de référence');
      const select=make(lab,'select');
      const none=make(select,'option','','Choisir un cours');none.value='';
      for(const course of [...pack.cours].sort((a,b)=>a.titre.localeCompare(b.titre,'fr'))){
        const o=make(select,'option','',course.titre);o.value=course.id;
      }
      const results=make(details,'div');
      select.addEventListener('change',()=>{
        results.replaceChildren();
        const cid=select.value;if(!cid)return;
        const edges=data.relations.filter(r=>r.from===cid||r.to===cid);
        make(results,'p','',edges.length+' relation(s) dans le graphe propriétaire.');
        for(const r of edges){
          const other=r.from===cid?r.to:r.from;
          const meta=data.noeuds[other]||{};
          const row=make(results,'div');
          make(row,'p','',r.type+' · '+(meta.titre||other)+' · '+(meta.etat_publication_eleve||'état non renseigné'));
          if(selectCourse && pack.cours.some(c=>c.id===other))button(row,'Ouvrir ce cours',()=>selectCourse(other,'text'),'b3-secondary');
        }
      });
      const a=make(node,'a','b3-open-child','Consulter le JSON privé de revue'); a.href='/api/integrations/graphe-prive.json';a.target='_blank';a.rel='noopener noreferrer';
    }
  }
  const mission = make(cards,'section','b3-child-card');
  make(mission,'h3','','Séances collaboratives');
  make(mission,'p','','La préparation et l’admission Orgo sont distinctes. La connexion et les droits restent vérifiés par Orgo.');
  make(mission,'p','b3-note','Utiliser le dossier privé de mission produit par V2 pour préparer le plan. Après revue et admission dans Orgo, exporter les preuves pour rapprochement individuel explicite.');
  const a = make(mission,'a','b3-open-child','Ouvrir le portail de classe ↗');
  a.href='/education-session'; a.target='_blank'; a.rel='noopener noreferrer';
  const media = make(cards,'section','b3-child-card');
  make(media,'h3','','Illustrations et personnages');
  make(media,'p','','Examiner les médias de l’album. Le résolveur V2 vérifie les plans Iconik, les fichiers physiques et leur empreinte ; la sélection et la diffusion restent des étapes distinctes.');
  button(media,'Ouvrir l’album',()=>navigate('album'),'b3-secondary');
  button(root,'Actualiser le pilotage',()=>navigate('pilotage'),'b3-secondary');
};
