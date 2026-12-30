'use strict';

window.EkoleMaterielEnseignant = (() => {
 const base = '/api/materiel/';
 const locations = ['classe','domicile','hopital'];
 const locationNames = {classe:'En classe',domicile:'À domicile',hopital:'À l’hôpital'};
 const channelNames = {ecrit:'écrit',oral:'oral'};
 const fictionalStocks = {
  classe:{papier:30,crayon:15,jeton:18},
  domicile:{papier:3,crayon:1},
  hopital:{papier:1,crayon:1}
 };
 const fictionalChannels = {classe:['ecrit','oral'],domicile:['ecrit'],hopital:[]};
 const labels = {
  pret:'Prêt', a_confirmer:'À confirmer', manquant:'Manquant',
  optionnel_indisponible:'Facultatif indisponible', a_preciser:'À préciser',
  meme_lieu:'Même lieu', canal_disponible:'Échange possible', sans_echange:'Échange à organiser'
 };
 let fieldSequence=0;

 function field(host, make, title, tag) {
  const container=make(host,'div','materiel-field');
  const label=make(container,'label','',title);
  const control=make(container,tag);
  control.id='materiel-champ-'+(++fieldSequence);
  label.htmlFor=control.id;
  return control;
 }

 function option(make, select, title, value) {
  return Object.assign(make(select,'option','',title),{value});
 }

 function contextOptions(make, select, profiles, value) {
  select.replaceChildren();
  for (const id of locations) if (profiles[id]) option(make,select,profiles[id].titre,id);
  if (profiles[value]) select.value=value;
 }

 function quantity(host, make, title, initial) {
  return Object.assign(field(host,make,title,'input'),{type:'number',min:1,max:200,step:1,value:initial,required:true});
 }

 function notice(host, make) {
  const status = make(host,'p','b3-note');
  status.setAttribute('role','status');
  return status;
 }

 function inventoryEditor(host, {make,button,request,cfg,isCurrent}, initial, updated) {
  let snapshot = initial;
  let drafts = structuredClone(initial.profils);
  const articles = Object.entries(initial.articles).sort(([,a],[,b]) =>
   Number(Boolean(b.socle_quebec))-Number(Boolean(a.socle_quebec)) || a.titre.localeCompare(b.titre,'fr-CA'));
  const section = make(host,'section','b3-child-card materiel-panel');
  make(section,'h3','','Inventaire par lieu');
  const controls = make(section,'div','materiel-controls');
  const select = field(controls,make,'Lieu','select');
  contextOptions(make,select,initial.profils);
  const preset = button(controls,'Charger un exemple fictif',() => {
   const context=select.value;
   const profile=drafts[context];
   for (const [id,count] of Object.entries(fictionalStocks[context])) {
    if (initial.articles[id] && profile.stock[id]==null) profile.stock[id]=count;
   }
   if (!profile.canaux.length) profile.canaux=[...fictionalChannels[context]];
   updateProfile();
   renderStock();
   status.textContent='Exemple fictif chargé en brouillon. Les quantités déjà saisies sont conservées.';
  },'b3-secondary');
  preset.disabled=!cfg.edition;
  const filter = field(controls,make,'Chercher du matériel','input');
  filter.type = 'search';
  filter.placeholder = 'Ex. papier, écran, crayons';
  const searchSummary = notice(section,make);
  const editor = make(section,'form','materiel-inventory');
  const metadata = make(editor,'div','materiel-controls');
  const stockList = make(editor,'div','materiel-stock');
  const more = button(editor,'Afficher davantage de matériel',() => {
   shown += 16;
   renderStock();
  },'b3-secondary');
  const status = notice(section,make);
  const save = make(editor,'button','b3-primary','Enregistrer l’inventaire');
  save.type = 'submit';
  save.disabled = !cfg.edition;
  let shown = 16;
  let busy = false;

  function dirty() {
   status.textContent = 'Modifications à enregistrer.';
  }

  function updateProfile() {
   metadata.replaceChildren();
   const profile = drafts[select.value];
   for (const [key,title,required] of [['titre','Nom affiché du lieu',true],['salle','Salle ou espace',false],['creneau','Créneau de disponibilité',false]]) {
    const input = field(metadata,make,title,'input');
    Object.assign(input,{value:profile[key]||'',maxLength:80,required,disabled:!cfg.edition});
    input.addEventListener('input',() => {
     if (input.value || required) profile[key]=input.value;
     else delete profile[key];
     dirty();
    });
   }
   const communications = make(metadata,'fieldset','materiel-switches');
   make(communications,'legend','','Moyens d’échange disponibles');
   for (const [key,label] of [['ecrit','Écrit ou document'],['oral','Oral ou appel']]) {
    const wrapper = make(communications,'label');
    const check = make(wrapper,'input');
    Object.assign(check,{type:'checkbox',checked:profile.canaux.includes(key),disabled:!cfg.edition});
    wrapper.append(' ',label);
    check.addEventListener('change',() => {
     profile.canaux=check.checked?[...profile.canaux,key]:profile.canaux.filter(value=>value!==key);
     dirty();
    });
   }
  }

  function renderStock() {
   const profile = drafts[select.value];
   const term = filter.value.trim().toLocaleLowerCase('fr-CA');
   stockList.replaceChildren();
   const matching = articles.filter(([id,article]) =>
    !term || [id,article.titre,article.categorie].some(value=>String(value).toLocaleLowerCase('fr-CA').includes(term)));
   searchSummary.textContent = matching.length ? `${Math.min(shown,matching.length)} sur ${matching.length} articles` : 'Aucun matériel ne correspond à cette recherche.';
   more.hidden = shown >= matching.length;
   for (const [id,article] of matching.slice(0,shown)) {
    const row = make(stockList,'fieldset','materiel-stock-row');
    make(row,'legend','',article.titre);
    const fields = make(row,'div','materiel-controls');
    const state = field(fields,make,'Disponibilité','select');
    state.setAttribute('aria-label',`Disponibilité de ${article.titre}`);
    option(make,state,'Inconnue','unknown');
    option(make,state,'Indisponible','absent');
    option(make,state,'Disponible','confirmed');
    const count=Number.isInteger(profile.stock[id])?profile.stock[id]:null;
    state.value=count===null?'unknown':count===0?'absent':'confirmed';
    state.disabled=!cfg.edition;
    const input = field(fields,make,`Quantité (${article.unite})`,'input');
    input.setAttribute('aria-label',`Quantité de ${article.titre}`);
    Object.assign(input,{type:'number',min:1,max:10000,step:1,required:true,value:count>0?count:1});
    const refresh = () => {input.disabled=!cfg.edition||state.value!=='confirmed';};
    refresh();
    state.addEventListener('change',() => {
     refresh();
     profile.stock[id]=state.value==='unknown'?null:state.value==='absent'?0:(input.valueAsNumber||1);
     dirty();
    });
    input.addEventListener('input',() => {
     if (input.validity.valid) profile.stock[id]=input.valueAsNumber;
     dirty();
    });
   }
  }

  select.addEventListener('change',() => {shown=16;updateProfile();renderStock();});
  filter.addEventListener('input',() => {shown=16;renderStock();});
  editor.addEventListener('submit',async event => {
   event.preventDefault();
   if (!cfg.edition || busy) return;
   busy=true;
   save.disabled=true;
   status.textContent='Enregistrement…';
   try {
    snapshot=await request(base+'contextes.json',{revision:snapshot.revision,profils:drafts});
    if (!isCurrent()) return;
    drafts=structuredClone(snapshot.profils);
    contextOptions(make,select,snapshot.profils,select.value);
    updateProfile();
    renderStock();
    updated(snapshot);
    status.textContent='Inventaire enregistré.';
   } catch (error) {
    if (isCurrent()) status.textContent='Enregistrement impossible. '+error.message;
   } finally {
    busy=false;
    save.disabled=!cfg.edition;
   }
  });
  updateProfile();
  renderStock();
 }

 function names(items) {
  return items?.map(item => (item.quantite ? item.quantite+' × ' : '') + item.titre).join(', ') || '';
 }

 function showNeeds(host, make, needs) {
  if (!needs?.length) {
   make(host,'p','b3-note','Aucun matériel documenté pour cette étape.');
   return;
  }
  const list=make(host,'ul','materiel-lines');
  for (const need of needs) {
   const line=make(list,'li');
   make(line,'strong','',need.texte);
   const state=labels[need.statut]||need.statut;
   const level={requis:'Requis',optionnel:'Facultatif',a_preciser:'À préciser'}[need.niveau];
   make(line,'p','materiel-line-state',[level,state].filter(Boolean).join(' · '));
   const choice=names(need.choix);
   if (choice) make(line,'p','',choice);
   const alternatives=(need.options||[]).map(names).filter(text=>text&&text!==choice);
   if (alternatives.length) make(line,'p','',`${choice?'Autres possibilités':'Possibilités'} · ${alternatives.join(' ou ')}`);
   if (need.motif) make(line,'p','b3-note',need.motif);
  }
 }

 function showList(host, make, title, entries, empty) {
  const section=make(host,'div','materiel-result-block');
  make(section,'h4','',title);
  if (!entries?.length) {
   make(section,'p','b3-note',empty);
   return;
  }
  const list=make(section,'ul','materiel-lines');
  for (const item of entries) {
   if (typeof item==='string') {
    make(list,'li','',item);
    continue;
   }
   const text=item.titre||item.texte||item.motif||item.article;
   const amount=item.quantite>0?`${item.quantite} × `:'';
   const location=item.contexte?' · '+(locationNames[item.contexte]||item.contexte):'';
   if (text) make(list,'li','',amount+text+location);
  }
 }

 function showPlan(host, make, plan) {
  const preparation=plan.preparation||plan;
  make(host,'h3','','Préparation du matériel');
  const summary=make(host,'div','materiel-summary');
  showList(summary,make,'À réunir ou à acheter',preparation.approvisionnement,'Aucun achat identifié.');
  showList(summary,make,'À confirmer',preparation.a_confirmer,'Aucune disponibilité supplémentaire à confirmer.');
  if (preparation.reports?.length) showList(summary,make,'À revoir ou à différer',preparation.reports);
  if (preparation.optionnels?.length) showList(summary,make,'Matériel facultatif',preparation.optionnels);
  if (plan.besoins) showNeeds(host,make,plan.besoins);
  for (const role of Object.values(plan.roles||{})) {
   const group=make(host,'details','materiel-role-result');
   group.open=true;
   make(group,'summary','',role.titre+' · '+(locationNames[role.contexte]||role.contexte));
   if (role.echange) {
    const state=labels[role.echange.statut]||role.echange.statut;
    const channel=channelNames[role.echange.canal];
    make(group,'p','b3-note',channel?`${state} · ${channel}`:state);
   }
   for (const [index,step] of Object.values(role.etapes||{}).entries()) {
    make(group,'h4','',step.titre||`Étape ${index+1}`);
    if (step.contribution) make(group,'p','','Contribution · '+step.contribution);
    if (step.transmission) make(group,'p','','Transmission · '+step.transmission);
    if (step.echanges?.length) {
     const exchanges=make(group,'ul','materiel-lines');
     for (const peer of step.echanges) {
      const verb=peer.sens==='envoyer'?'Transmettre à':'Recevoir de';
      const name=plan.roles[peer.role]?.titre||peer.role;
      const channel=channelNames[peer.canal];
      make(exchanges,'li','',`${verb} ${name} · ${labels[peer.statut]||peer.statut}${channel?' · '+channel:''}`);
     }
    }
    showNeeds(group,make,step.besoins);
   }
  }
 }

 function planner(host, {make,button,json,request,cfg,isCurrent}, form, payload, applySelection) {
  const status=notice(host,make);
  const result=make(host,'div','materiel-results');
  const submit=make(form,'button','b3-primary','Vérifier le matériel');
  submit.type='submit';
  submit.disabled=!cfg.edition;
  let epoch=0;
  let revision=0;

  function reset() {
   ++epoch;
   result.replaceChildren();
   status.textContent='';
   submit.disabled=!cfg.edition;
  }

  function present(plan, choice, run) {
   result.replaceChildren();
   showPlan(result,make,plan);
   const query=new URLSearchParams({type:choice.type,id:choice.id});
   const actions=make(result,'div','materiel-controls materiel-plan-actions');
   const print=make(actions,'a','facet-action','Imprimer la fiche de matériel');
   print.href=base+'fiche.html?'+query;
   print.target='_blank';
   print.rel='noopener';
   if (plan.retenu && !plan.a_retenir) return;
   const retain=button(actions,'Retenir cette préparation',async () => {
    retain.disabled=true;
    status.textContent='Enregistrement de la préparation…';
    try {
     const kept=await request(base+'retenir.json',{...choice,revision:plan.revision,revision_inventaire:plan.revision_inventaire});
     if (isCurrent()&&run===epoch) {
      revision=kept.revision;
      status.textContent='Préparation retenue. La vue élève et la fiche imprimable utilisent ce choix.';
      present(kept,choice,run);
     }
    } catch (error) {
     if (isCurrent()&&run===epoch) {
      status.textContent='Impossible de retenir la préparation. '+error.message;
      retain.disabled=false;
     }
    }
   },'b3-secondary');
   retain.disabled=!cfg.edition;
   make(actions,'p','b3-note','Retenir les choix met à jour la fiche imprimable.');
  }

  async function restore() {
   reset();
   revision=0;
   const choice=payload();
   if (!choice.id) return;
   const run=epoch;
   const query=new URLSearchParams({type:choice.type,id:choice.id});
   status.textContent='Chargement de la préparation…';
   submit.disabled=true;
   try {
    const plan=await json(base+'preparation.json?'+query);
    if (!isCurrent()||run!==epoch) return;
    revision=plan.revision;
    if (plan.retenu) {
     applySelection(plan);
     present(plan,payload(),run);
     status.textContent=plan.a_retenir?'La préparation retenue demande une nouvelle vérification.':'Préparation retenue.';
    } else {
     status.textContent='';
    }
   } catch (error) {
    if (isCurrent()&&run===epoch) status.textContent='Impossible de lire la préparation. '+error.message;
   } finally {
    if (run===epoch) submit.disabled=!cfg.edition;
   }
  }

  form.addEventListener('input',reset);
  form.addEventListener('submit',async event => {
   event.preventDefault();
   const run=++epoch;
   const choice={...payload(),revision};
   submit.disabled=true;
   status.textContent='Vérification des disponibilités…';
   result.replaceChildren();
   try {
    const plan=await request(base+'preparation.json',choice);
    if (!isCurrent()||run!==epoch) return;
    revision=plan.revision;
    status.textContent='Préparation disponible pour la revue.';
    present(plan,choice,run);
   } catch (error) {
    if (isCurrent()&&run===epoch) status.textContent='Préparation indisponible. '+error.message;
   } finally {
    if (run===epoch) submit.disabled=!cfg.edition;
   }
  });
  return restore;
 }

 function sessionPlanner(host, tools, prepared, getInventory, start) {
  const {make,pack}=tools;
  const section=make(host,'section','b3-child-card materiel-panel');
  make(section,'h3','','Matériel d’une séance');
  const form=make(section,'form','materiel-controls');
  const course=field(form,make,'Cours','select');
  for (const row of [...pack.cours].sort((a,b)=>a.titre.localeCompare(b.titre,'fr-CA'))) {
   if (prepared.seances[row.id]?.length) option(make,course,row.titre,row.id);
  }
  const session=field(form,make,'Séance','select');
  const context=field(form,make,'Lieu de la séance','select');
  const learners=quantity(form,make,'Nombre d’élèves',1);
  const teams=quantity(form,make,'Nombre d’équipes',1);
  function refreshSessions() {
   session.replaceChildren();
   for (const item of prepared.seances[course.value]||[]) option(make,session,item.titre,item.activite);
  }
  if (start?.cours) course.value=start.cours;
  refreshSessions();
  if (start?.seance) session.value=start.seance;
  contextOptions(make,context,getInventory().profils);
  const restore=planner(section,tools,form,()=>({
   type:'seance',id:session.value,revision_inventaire:getInventory().revision,
   contexte:context.value,eleves:learners.valueAsNumber,equipes:teams.valueAsNumber
  }),plan=>{
   context.value=plan.contexte;
   learners.value=plan.eleves;
   teams.value=plan.equipes;
  });
  course.addEventListener('change',() => {refreshSessions();restore();});
  session.addEventListener('change',restore);
  restore();
  return () => {contextOptions(make,context,getInventory().profils,context.value);restore();};
 }

 async function render(root, tools, start) {
  const {make,json,isCurrent,cfg}=tools;
  make(root,'h2','','Matériel et lieux de la 3e année');
  const [dataset,annual]=await Promise.all([
   json(base+'contextes.json'),json('/api/integrations/seances-enseignant.json')
  ]);
  if (!isCurrent()) return;
  let current=dataset;
  make(root,'p','b3-intro','Catalogue de la Médiathèque · version '+dataset.version_catalogue);
  if (!cfg.edition) make(root,'p','b3-note','L’inventaire est ouvert en lecture seule.');
  let refreshPlan;
  if (start?.seance) {
   refreshPlan=sessionPlanner(root,tools,annual,()=>current,start);
   inventoryEditor(root,tools,current,value=>{current=value;refreshPlan();});
  } else {
   inventoryEditor(root,tools,current,value=>{current=value;refreshPlan();});
   refreshPlan=sessionPlanner(root,tools,annual,()=>current,start);
  }
 }

 async function mission(host, tools, draft) {
  const {make,json,isCurrent}=tools;
  const inventory=await json(base+'contextes.json');
  if (!isCurrent()||!host.isConnected) return;
  host.replaceChildren();
  make(host,'h4','','Matériel par rôle');
  const form=make(host,'form','materiel-controls');
  const roles={};
  for (const [id,title] of Object.entries(draft.roles)) {
   const select=field(form,make,`Lieu · ${title}`,'select');
   contextOptions(make,select,inventory.profils);
   roles[id]=select;
  }
  const learners=quantity(form,make,'Nombre d’élèves',Object.keys(roles).length);
  const teams=quantity(form,make,'Nombre d’équipes',1);
  const restore=planner(host,tools,form,()=>({
   type:'mission',id:draft.mission.id,revision_inventaire:inventory.revision,
   affectations:Object.fromEntries(Object.entries(roles).map(([id,select])=>[id,select.value])),
   eleves:learners.valueAsNumber,equipes:teams.valueAsNumber
  }),plan=>{
   for (const [id,value] of Object.entries(plan.affectations||{})) if (roles[id]) roles[id].value=value;
   learners.value=plan.eleves;
   teams.value=plan.equipes;
  });
  restore();
 }

 return {render,mission};
})();
