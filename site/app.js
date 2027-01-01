'use strict';
// Ekole core : aucune hypothèse sur un curriculum; tout est défini par le paquet externe.
const $ = (s)=>document.querySelector(s);
const elt = (tag,cls='',text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!==undefined)n.textContent=String(text);return n;};
const add = (host,tag,cls='',text)=>{const n=elt(tag,cls,text);host.append(n);return n;};
const base=location.pathname.startsWith('/eleve/')?'/eleve/':'/';
const url=(params)=>base+'?'+new URLSearchParams(params).toString();
const a=(host,text,params,cls='')=>{const n=add(host,'a',cls,text);n.href=url(params);return n;};
const fetchJson=async(path)=>{const r=await fetch(path,{cache:'no-store'});if(!r.ok)throw Error('Ressource indisponible : '+r.status);return r.json();};
let reviewedBanks=new Set();
let universe=null;
let pack, courses=new Map(), paths=new Map(), spek=null, graph=null, activities=null;
let renderedSearch;
const current=()=>new URLSearchParams(location.search);

// Compagnons facultatifs : le catalogue appartient au paquet de contenu.
let COMPAGNON_THEMES=[];
const COMPAGNON_FLAG='ekole-demo-compagnon-active-v2';
const COMPAGNON_CHOICE='ekole-demo-compagnon-choice-v2';
function demoStorage(){try{return window.sessionStorage;}catch(_){return null;}}
function demoCompagnonActif(){
 // Catalogue v2 explicitement activé par le pack : visible sans compte ni suivi personnel.
 if(!COMPAGNON_THEMES.length||base!=='/eleve/')return false;
 if(['ekole.personnages/2','ekole.personnages/3','ekole.personnages/4'].includes(window.EkolePersonnages.catalogue.format))return pack.personnages_compagnons_actifs===true;
 if(pack?.id!=='primaire-qc')return false;
 // L’ancien pilote v1 reste volontairement réservé au serveur local.
 if(!['127.0.0.1','localhost','::1','[::1]'].includes(location.hostname))return false;
 const storage=demoStorage();if(!storage)return false;
 try{
  const flag=current().get('pilote_compagnon');
  if(flag==='0'){storage.removeItem(COMPAGNON_FLAG);storage.removeItem(COMPAGNON_CHOICE);}
  if(flag==='1')storage.setItem(COMPAGNON_FLAG,'1');
  return Boolean(universe?.choices.length)||storage.getItem(COMPAGNON_FLAG)==='1';
 }catch(_){return false;}
}
function anneeParcours(id){const m=/^annee-([1-6])$/.exec(id||'');return m?Number(m[1]):null;}
function lireCompagnon(){
 if(!demoCompagnonActif())return null;
 try{
  const value=JSON.parse(demoStorage().getItem(COMPAGNON_CHOICE)||'null');
  const id=window.EkolePersonnages.choiceId(window.EkolePersonnages.catalogue.anciens_choix?.[value?.theme]||value?.theme);
  const theme=COMPAGNON_THEMES.find(t=>t.id===id);
  const valide=Number.isInteger(value?.annee)&&value.annee>=1&&value.annee<=6;
  return theme&&valide&&(['ekole.personnages/2','ekole.personnages/3','ekole.personnages/4'].includes(window.EkolePersonnages.catalogue.format)||theme.annees?.includes(value.annee))?{...theme,annee:value.annee}:null;
 }catch(_){return null;}
}
function niveauPage(){
 const q=current();const path=q.get('parcours')||q.get('retour')||(q.get('cours')?getPathFor(q.get('cours')):'');
 return anneeParcours(path)||lireCompagnon()?.annee||3;
}
function enregistrerCompagnon(theme,annee){
 if(!demoCompagnonActif()||!COMPAGNON_THEMES.some(t=>t.id===theme)||!Number.isInteger(annee)||annee<1||annee>6)return;
 try{demoStorage().setItem(COMPAGNON_CHOICE,JSON.stringify({theme,annee}));}catch(_){/* stockage bloqué : aucune sauvegarde */}
}
function synchroniserNiveau(){
 const choisi=lireCompagnon();if(!choisi)return;
 const q=current(),path=q.get('parcours')||q.get('retour')||(q.get('cours')?getPathFor(q.get('cours')):'');
 const grade=anneeParcours(path);
 if(grade&&grade!==choisi.annee)enregistrerCompagnon(choisi.id,grade);
}
function choixCompagnon(root){
 if(!demoCompagnonActif())return;
 const choisi=lireCompagnon(),grade=niveauPage();
 const section=add(root,'section','compagnon-choix');section.setAttribute('aria-label','Choix facultatif du compagnon-rôle');
 add(section,'h2','','Choisis ton compagnon-rôle (facultatif)');
 const freeCount=COMPAGNON_THEMES.filter(c=>c.mode_libre).length;
 const explanation=freeCount===COMPAGNON_THEMES.length?`${freeCount} rôles illustrés. Ton compagnon conserve le même portrait pendant les leçons.`:freeCount?`${freeCount} rôles illustrés en mode libre, avec des représentations variées. D’autres compagnons peuvent être proposés.`:'Choisis parmi les compagnons proposés.';
 add(section,'p','compagnon-note',explanation+' Ton choix est facultatif et gardé uniquement dans cet onglet.');
 const years=[...new Set(pack.parcours.map(path=>anneeParcours(path.id)).filter(Boolean))];
 let select;
 if(years.length>1){
  const niveau=add(section,'label','compagnon-niveau-label','Année scolaire');
  select=add(niveau,'select','compagnon-niveau');
  for(const year of years){const option=add(select,'option','',`${year}${year===1?'re':'e'} année`);option.value=String(year);option.selected=year===grade;}
 }
 const recherche=add(section,'label','compagnon-recherche-label','Chercher un compagnon-rôle');
 const filtre=add(recherche,'input','compagnon-recherche');filtre.type='search';filtre.placeholder='Ex. photographe, sorcière…';
 const grid=add(section,'div','compagnon-options');
 const normalizeRole=s=>String(s).normalize('NFD').replace(/\p{M}/gu,'').toLocaleLowerCase('fr');
 filtre.addEventListener('input',()=>{const q=normalizeRole(filtre.value.trim());
  for(const bouton of grid.children){bouton.hidden=!bouton.dataset.nom.includes(q);}
 });
 for(const theme of COMPAGNON_THEMES){
  const bouton=add(grid,'button','compagnon-option'+(choisi?.id===theme.id?' compagnon-selected':''));
  bouton.type='button';bouton.dataset.nom=normalizeRole(theme.nom);bouton.setAttribute('aria-pressed',choisi?.id===theme.id?'true':'false');
  if(theme.mode_libre)bouton.classList.add('compagnon-option-libre');
  window.EkolePersonnages.companion(bouton,theme,grade,'neutre',Boolean(theme.mode_libre));
  add(bouton,'strong','',theme.nom);if(!theme.mode_libre)add(bouton,'span','compagnon-univers',theme.role_id?'Compagnon · rôle':'Compagnon');
  bouton.addEventListener('click',()=>{enregistrerCompagnon(theme.id,select?Number(select.value):grade);render();});
 }
 select?.addEventListener('change',()=>{if(choisi){enregistrerCompagnon(choisi.id,Number(select.value));render();}});
 const actions=add(section,'div','compagnon-actions');
 const sans=add(actions,'button','compagnon-sans','Continuer sans compagnon');sans.type='button';
 sans.addEventListener('click',()=>{try{demoStorage()?.removeItem(COMPAGNON_CHOICE);}catch(_){}render();});
 if(!['ekole.personnages/2','ekole.personnages/3','ekole.personnages/4'].includes(window.EkolePersonnages.catalogue.format))a(actions,'Quitter la démonstration',{page:'parcours',pilote_compagnon:'0'},'compagnon-sortie');
}
function presenterCompagnon(root,message,pose='neutre'){
 const choisi=lireCompagnon();if(!choisi)return;
 const grade=niveauPage();
 const box=add(root,'section','compagnon-apercu');box.setAttribute('aria-label','Compagnon visuel');
 window.EkolePersonnages.companion(box,choisi,grade,pose,true);
 const words=add(box,'div','compagnon-mots');
 add(words,'strong','',`${choisi.nom} · ${grade}${grade===1?'re':'e'} année`);
 add(words,'p','compagnon-message',message).setAttribute('aria-live','polite');
 add(words,'small','compagnon-note','Compagnon visuel facultatif · Ne représente pas une évaluation');
}
function reactionCompagnon(reussite){
 const choisi=lireCompagnon();if(!choisi)return;
 const portrait=document.querySelector('[data-compagnon-portrait]');
 if(portrait){const host=portrait.parentElement;portrait.remove();const updated=window.EkolePersonnages.companion(host,choisi,niveauPage(),reussite?'celebrer':'aider',true);host.prepend(updated);}
 const message=document.querySelector('.compagnon-message');
 if(message)message.textContent=reussite?'Bravo, tu as trouvé cette réponse.':'Tu peux réessayer en utilisant les indices.';
}
function compatible(p){return p.format==='ekole.content-pack/0.1'&&Array.isArray(p.cours)&&Array.isArray(p.parcours);}
function getPathFor(id){
 // En démo, garder le niveau déjà choisi lorsque le cours appartient à plusieurs parcours.
 const choice=lireCompagnon();
 if(choice){const preferred=paths.get('annee-'+choice.annee);if(preferred?.cours_ids.includes(id))return preferred.id;}
 return pack.parcours.find(p=>p.cours_ids.includes(id))?.id||'';
}
function ctxLink(c,retour='',extra={}){return {cours:c,...(retour?{retour}:{}),...extra};}
function activeReturn(q,c){const target=q.get('retour');return target&&paths.get(target)?.cours_ids.includes(c)?target:getPathFor(c);}
function crumb(host,parts){const nav=add(host,'nav','breadcrumbs');nav.setAttribute('aria-label','Fil d’Ariane');parts.forEach((p,i)=>{if(i)add(nav,'span','divider-crumb','›');if(p.url){const x=add(nav,'a','',p.text);x.href=p.url;}else add(nav,'span','crumb-current',p.text);});}
function pill(host,title){return add(host,'span','chip',title);}
function heading(host,title,lead='',eyebrow=''){if(eyebrow)add(host,'p','eyebrow',eyebrow);add(host,'h1','page-heading',title);if(lead)add(host,'p','intro',lead);}
function buttonlink(host,label,params,cls='button-link'){return a(host,label,params,cls);}
function coursePublicationLabel(c,compact=false){
 const state=c.etat_publication_eleve;
 if(state==='retire_local_b2')return compact?'Leçon retirée →':'Leçon retirée de la diffusion locale';
 if(state==='retenu_local_b2')return compact?'Leçon réservée à la revue →':'Leçon réservée à la revue enseignante';
 if(state==='indisponible_local_b2'||state==='indisponible')return compact?'Leçon indisponible →':'Leçon momentanément indisponible';
 if(state==='publie_local_b2')return compact?'Découvrir la leçon relue →':'Leçon relue et diffusée localement · À vérifier avec un enseignant';
 return c.publication_eleve
  ?(compact?'Découvrir la leçon →':state==='publication_fichier_locale'?'Leçon disponible localement · À vérifier avec un enseignant':'Leçon pilote · À vérifier avec un enseignant')
  :(compact?'Leçon élève en préparation →':'Leçon élève en préparation');
}
const subjectAppearances=[
 {name:/^math/,icon:'math',family:'stem'},
 {name:/\b(langues?|francais|anglais|linguistique|language|french|english)\b/,icon:'languages',family:'languages'},
 {name:/\b(drame|drama|dramatique|theatre)\b/,icon:'theatre',family:'arts'},
 {name:/\b(arts-plastiques|visual-arts|dessin)\b/,icon:'palette',family:'arts'},
 {name:/\b(danse|dance)\b/,icon:'move',family:'arts'},
 {name:/\b(musique|music)\b/,icon:'music',family:'arts'},
 {name:/\b(education-physique|physical-education|sante|health)\b/,icon:'move',family:'movement'},
 {name:/\b(geographie|geography|histoire|history|social-studies|univers-social)\b/,icon:'globe',family:'society'},
 {name:/\b(citoyennete|citizenship|culture)\b/,icon:'people',family:'society'},
 {name:/\b(sciences?|technologie|technology)\b/,icon:'flask',family:'stem'},
];
function subjectAppearance(discipline){
 const name=slug(discipline||'');
 return subjectAppearances.find(subject=>subject.name.test(name))||{icon:'book',family:'neutral'};
}
function card(host,c,retour='',featured=false){
 const x=a(host,'',ctxLink(c.id,retour),'card');
 const subject=subjectAppearance(c.discipline);
 x.dataset.subjectFamily=subject.family;
 if(featured || (pack.compilation_akor_kamel && retour==='annee-3')){
  const cover=add(x,'div','campus-card-cover');cover.hidden=true;cover.setAttribute('aria-hidden','true');
  const theme=selectedPastoralStyle()?.id || selectedUniverse()?.id;
  approvedImages(c.id,theme).then(items=>{
   if(!items.length||!cover.isConnected)return;
   const themed=items.filter(item=>item.theme_source===theme);
   const preferred=themed.length?themed:items;
   const art=preferred.find(item=>item.placement==='decouvrir')||preferred[0];
   const choices=[art,...items.filter(item=>item.url!==art.url)];
   const image=add(cover,'img');image.alt='';image.decoding='async';image.loading=featured?'eager':'lazy';
   cover.hidden=false;
   image.addEventListener('error',()=>{
    if(next<choices.length)image.src=choices[next++].url;
    else cover.remove();
   });
   let next=1;
   image.src=art.url;
  });
 }
 const meta=add(x,'div','card-meta');
 const badge=pill(meta,c.discipline);
 if(c.discipline)window.EkoleIcons?.prepend(badge,subject.icon);
 add(x,'strong','card-title',c.titre);add(x,'p','card-description',c.objectif||'Objectif à préciser');add(x,'span','card-next',coursePublicationLabel(c,true));
 return x;
}
function grouping(ids){const by=new Map();for(const id of ids){const c=courses.get(id);if(!c)continue;const k=c.discipline||'Autres';if(!by.has(k))by.set(k,[]);by.get(k).push(c);}return [...by.entries()].sort((a,b)=>a[0].localeCompare(b[0],'fr'));}
function selectedUniverse(){
 if(!universe?.choices.length)return null;
 let saved;
 try{saved=sessionStorage.getItem('ekole-univers');}catch(_){}
 return universe.themes.find(item=>item.id===saved)||universe.themes.find(item=>item.id===universe.default);
}
function universeCompanion(theme){
 const id=window.EkolePersonnages.choiceId(theme.companion);
 return COMPAGNON_THEMES.find(companion=>companion.id===id);
}
function chooseUniverse(theme){
 try{sessionStorage.setItem('ekole-univers',theme.id);}catch(_){}
 const companion=universeCompanion(theme);
 if(companion&&!lireCompagnon())enregistrerCompagnon(companion.id,niveauPage());
}
function pickUniverse(root){
 const theme=selectedUniverse();
 if(!theme)return;
 const box=add(root,'section','ekole-univers-card');
 add(box,'h2','','Choisis ton univers');
 const label=add(box,'label','stage-select-label','Univers');
 const menu=add(label,'select','stage-picker');
 for(const item of universe.themes){const option=add(menu,'option','',item.name);option.value=item.id;}
 menu.value=theme.id;
 menu.addEventListener('change',()=>{
  const chosen=universe.themes.find(item=>item.id===menu.value);
  if(!chosen)return;
  chooseUniverse(chosen);
  if(current().get('vue')==='activite'){
   const next=current();next.delete('activite');location.search=next.toString();
  }else location.reload();
 });
 add(box,'p','hint',theme.intro);
 const actions=add(box,'div','quick-actions');
 if(theme.mission)a(actions,'Jouer un rôle dans cet univers',{page:'parcours-roles',univers:theme.id},'button-link');
 if(demoCompagnonActif()&&current().get('page')!=='parcours')a(actions,'Choisir aussi un compagnon',{page:'parcours'});
}
function annualUniverses(root,path){
 const theme=selectedUniverse();
 if(!theme)return;
 const section=add(root,'section','lesson-panel campus-universes');
 section.id='univers-et-personnages';
 section.setAttribute('aria-labelledby','titre-univers-et-personnages');
 const title=add(section,'h2','section-title','Univers et personnages');
 title.id='titre-univers-et-personnages';
 const currentTheme=add(section,'div','campus-universe-current');
 const companion=universeCompanion(theme);
 if(companion)window.EkolePersonnages.companion(currentTheme,companion,3,'neutre',true);
 const label=add(currentTheme,'div');
 add(label,'h3','',theme.name);
 add(label,'p','',theme.intro);
 if(companion)add(label,'p','hint',companion.nom);

 const actions=add(section,'div','quick-actions');
 if(theme.mission)a(actions,'Jouer un rôle dans cet univers',{page:'parcours-roles',univers:theme.id},'button-link');
 if(path.cours_ids.includes('qc-pri-ma-009')){
  buttonlink(actions,'Essayer le défi de partage',ctxLink('qc-pri-ma-009',path.id,{vue:'activite'}));
 }
 const themes=add(section,'details','campus-universe-options');
 add(themes,'summary','','Changer d’univers');
 const grid=add(themes,'div','campus-universe-grid');
 for(const item of universe.themes){
  const choice=add(grid,'button','campus-universe-choice');
  choice.type='button';
  choice.setAttribute('aria-pressed',String(item.id===theme.id));
  const guide=universeCompanion(item);
  if(guide)window.EkolePersonnages.companion(choice,guide,3);
  add(choice,'span','',item.name);
  choice.addEventListener('click',async()=>{
   chooseUniverse(item);
   await render();
   $('#univers-et-personnages .campus-universe-options > summary')?.focus();
  });
 }
 if(demoCompagnonActif()){
  const characters=add(section,'details','campus-universe-options');
  add(characters,'summary','','Choisir mon compagnon');
  characters.addEventListener('toggle',()=>{
   if(characters.open&&!characters.querySelector('.compagnon-choix'))choixCompagnon(characters);
  });
 }
}
async function universeForCourse(root,course,retour){
 const theme=selectedUniverse();
 if(!theme)return null;
 let details;
 try{details=await fetchJson('/api/univers/'+encodeURIComponent(theme.id)+'.json?cours='+encodeURIComponent(course.id));}
 catch(_){return null;}
 const box=add(root,'section','ekole-univers-card');
 add(box,'h2','',details.name);
 add(box,'p','',details.frame);
 if(details.image){
  const image=add(box,'img');image.src=details.image.url;image.alt=details.image.alt;
 }
 const actions=add(box,'div','quick-actions');
 if(details.spek){
  const context=add(actions,'a','button-link','Fiche Spek de ce cours dans cet univers');
  context.href=details.spek;
 }
 if(details.activity){
  buttonlink(actions,'Jouer dans cet univers',ctxLink(course.id,retour,{vue:'activite',activite:details.activity.id}));
  const page=add(actions,'a','button-link','Fiche Spek de l’activité');
  page.href='/apercus-spek/'+encodeURIComponent(details.activity.id)+'/fr/index.html';
 }
 return details.activity;
}
function pathsHome(root){
 heading(illustratedHeading(root,'calendrier'),'Choisir un parcours','Choisis ton niveau pour retrouver les leçons disponibles.');
 pickUniverse(root);
 choixCompagnon(root);
 const list=add(root,'div','path-cards');const featured=pack.parcours_mis_en_avant;
 const all=[...pack.parcours].sort((x,y)=>(x.id===featured?-1:0)-(y.id===featured?-1:0));
 for(const p of all){const x=a(list,'',{parcours:p.id},'path-card');add(x,'span','eyebrow',p.id===featured?'À découvrir':'Parcours');add(x,'strong','',p.titre);add(x,'span','hint',p.cours_ids.length+' cours');}
 if(!pack.parcours.length)add(root,'p','empty','Aucun parcours disponible dans ce dépôt.');
}
function illustratedHeading(root, name){
 if(!pack.compilation_akor_kamel || base!=='/eleve/')return root;
 const banner=add(root,'div','campus-illustrated');
 const words=add(banner,'div');
 const art=add(banner,'img');
 art.alt='';art.src='/media/'+name+'.webp';
 art.onerror=()=>art.remove();
 return words;
}
function campusHero(root,overline,title,description,kind=''){
 const hero=add(root,'section',`facet-hero campus-hero ${kind}`);
 const copy=add(hero,'div','facet-hero-copy campus-copy');
 add(copy,'p','campus-overline',overline);
 add(copy,'h1','page-heading campus-title',title);
 add(copy,'p','campus-lead',description);
 const art=add(hero,'div','campus-art');
 const image=add(art,'img');
 image.alt='';image.width=1280;image.height=720;
 image.sizes='(max-width: 730px) 92vw, 560px';
 if(kind==='campus-hero--path' && pack.compilation_akor_kamel){
  image.src='/media/calendrier.webp';
 }else{
  image.srcset='/media/campus-ekole-720.webp 720w, /media/campus-ekole.webp 1280w';
  image.src='/media/campus-ekole.webp';
 }
 image.fetchPriority='high';image.decoding='async';
 return copy;
}
function campusDoor(list,href,title,description,icon){
 const door=add(list,'a','facet-destination campus-door');door.href=href;
 const mark=add(door,'span','campus-mark');mark.setAttribute('aria-hidden','true');
 window.EkoleIcons?.prepend(mark,icon);
 const label=add(door,'span','campus-door-label');
 add(label,'strong','',title);add(label,'small','',description);
 add(door,'span','campus-door-arrow','→').setAttribute('aria-hidden','true');
}
function spectacleDoor(root){
 if(!pack.compilation_akor_kamel||base!=='/eleve/')return;
 const door=add(root,'a','spectacle-door');
 door.href='/mission-apercu/?mission=spectacle-des-histoires&equipe=1';
 const art=add(door,'img');art.src='/media/spectacle-lanterne.webp';art.alt='';
 const copy=add(door,'div');
 add(copy,'small','','Mission en équipe · 3e année');
 add(copy,'strong','','Le spectacle des histoires inventées');
 add(copy,'span','','Choisis une histoire et prépare la scène avec la troupe.');
 add(copy,'b','','Rejoindre la troupe →');
}
function ateliersCreatifs(root){
 crumb(root,[{text:'3e année',url:url({parcours:'annee-3'})},{text:'Ateliers créatifs'}]);
 heading(root,'Ateliers créatifs','Invente un personnage, joue avec ta voix ou compose une palette.');
 const choices=[
  {id:'karacter',name:'Karacter',title:'Invente un personnage',icon:'theatre'},
  {id:'khorus',name:'Khorus',title:'La voix en rythme',icon:'music'},
  {id:'kolor',name:'Kolor',title:'Compose une palette',icon:'palette'},
 ];
 const list=add(root,'div','creative-ateliers');
 for(const {id,name,title,icon} of choices){
  const link=add(list,'a','creative-atelier');
  link.href=`/ateliers/${id}.html`;
  const picture=add(link,'div','creative-atelier-art');
  const image=add(picture,'img');
  image.src=`/media/${id}.webp`;
  image.alt='';
  image.decoding='async';
  const label=add(link,'div','creative-atelier-copy');
  const nameLabel=add(label,'span','creative-atelier-name',name);
  window.EkoleIcons?.prepend(nameLabel,icon);
  add(label,'h2','',title);
  add(label,'span','creative-atelier-cta','Ouvrir l’atelier →').setAttribute('aria-hidden','true');
 }
}
function home(root){
 const featured=paths.get(pack.parcours_mis_en_avant)||pack.parcours[0];
 const copy=campusHero(root,'Espace apprenant','Bienvenue à Ékole',
  featured?'Choisis un cours, explore une notion et essaie-la à ton rythme.':pack.description||'Retrouve les ressources pédagogiques du portail.');
 if(featured){
  buttonlink(copy,`Parcours · ${featured.titre} →`,{parcours:featured.id},'button-link primary campus-cta');
  add(copy,'p','campus-meta',`${featured.cours_ids.length} cours dans ce parcours`);
 }
 const doors=add(root,'nav','facet-destinations campus-doors');doors.setAttribute('aria-label','Espaces pédagogiques');
 campusDoor(doors,url({page:'parcours'}),'Parcours','Choisir un niveau','route');
 campusDoor(doors,url({page:'cours'}),'Bibliothèque','Rechercher une notion','book');
 if(pack.micro_mondes)campusDoor(doors,'/eleve/mondes-v12/','Micro-mondes','Manipuler et expérimenter','blocks');
 else if(pack.portail_spek)campusDoor(doors,url({page:'portail-spek'}),'Pages de l’école','Lire les fiches du portail','document');
 else if(graph)campusDoor(doors,url({page:'carte'}),'Carte des notions','Explorer les liens','network');
 else if(base==='/eleve/')campusDoor(doors,url({page:'missions'}),'Missions démo','Découvrir les activités par rôle','spark');
 if(!featured)add(root,'p','empty','Aucun parcours n’est encore publié.');
 spectacleDoor(root);
 pickUniverse(root);
 presenterCompagnon(root,'Salut ! Découvrons une notion à ton rythme.','saluer');
 const others=pack.parcours.filter(p=>p.id!==featured?.id);
 if(others.length){
  add(root,'h2','section-title','Autres parcours');
  const grid=add(root,'div','path-cards');
  for(const p of others){const item=a(grid,'',{parcours:p.id},'path-card');add(item,'strong','',p.titre);add(item,'span','hint',`${p.cours_ids.length} cours`);}
 }
 add(root,'p','disclaimer',`Contenus : ${pack.statut||'statut non précisé'}. Ce portail ne déclare aucune validation pédagogique.`);
}
function pathActions(host,p){
 if(p.id!==pack.parcours_mis_en_avant&&!graph)return;
 const actions=add(host,'div','facet-actions campus-path-actions');
 if(p.id===pack.parcours_mis_en_avant){
  const spekLink=buttonlink(actions,spek?.seances?'Plan des 36 semaines':'Explorer les fiches Spek',
    {parcours:p.id,vue:'spek'},'button-link');
  window.EkoleIcons?.prepend(spekLink,'document');
  if(spek?.seances){
   const index=buttonlink(actions,'Explorer par notion',{parcours:p.id,vue:'notions'},'button-link');
   window.EkoleIcons?.prepend(index,'book');
  }
 }
 if(graph){
  const map=buttonlink(actions,'Carte des connaissances',{parcours:p.id,vue:'carte'},'button-link');
  window.EkoleIcons?.prepend(map,'network');
 }
 if(spek?.seances&&selectedUniverse()&&!current().has('vue')){
  const universes=add(actions,'a','button-link','Univers et personnages');
  universes.href='#univers-et-personnages';
  window.EkoleIcons?.prepend(universes,'people');
 }
}
function pathPage(root,p){
 const v=current().get('vue');
 if(v==='notions'&&spek?.seances){
  crumb(root,[{text:'Accueil',url:'./'},{text:p.titre,url:url({parcours:p.id})},{text:'Notions'}]);
  const head=illustratedHeading(root,'bibliotheque');
  heading(head,'Explorer par notion','Choisis une matière et ouvre une séance.');
  pathActions(head,p);
  const groups=window.EkoleNotions.groupes(spek.seances,pack.cours);
  const toolbar=add(root,'div','notion-filters');
  const subject=add(add(toolbar,'label','','Matière'),'select','stage-picker');
  add(subject,'option','','Toutes les matières').value='';
  for(const discipline of new Set(groups.map(g=>g.discipline)))add(subject,'option','',discipline).value=discipline;
  const search=add(add(toolbar,'label','','Chercher une notion'),'input');
  search.type='search';search.placeholder='Ex. périmètre, ombre…';
  const summary=add(root,'p','hint');
  summary.setAttribute('role','status');
  const list=add(root,'div','notion-list');
  function display(){
   list.replaceChildren();
   let count=0;
   const words=slug(search.value.trim());
   for(const g of groups){
    if(subject.value&&subject.value!==g.discipline)continue;
    const items=g.items.filter(({seance:s})=>slug([g.theme,s.titre,s.objectif].join(' ')).includes(words));
    if(!items.length)continue;
    count+=items.length;
    const group=add(list,'details','subject-section');
    group.open=Boolean(words||subject.value);
    const heading=add(group,'summary','subject-title',g.theme+' · '+items.length);
    window.EkoleIcons?.prepend(heading,subjectAppearance(g.discipline).icon);
    const rows=add(group,'div','spek-list');
    for(const {cours,seance:s} of items){
     const link=a(rows,'',ctxLink(cours,p.id,{vue:'seances',seance:s.id}),'spek-item');
     add(link,'strong','',s.titre);
     add(link,'span','hint','Semaine '+s.semaine+' · '+s.duree+' min');
     add(link,'span','',s.objectif);
    }
   }
   summary.textContent=count ? count+(count===1?' séance à explorer':' séances à explorer') : 'Aucune séance trouvée. Essaie un autre mot.';
  }
  subject.onchange=search.oninput=display;
  display();
  return;
 }
 if(v==='spek'||v==='carte'){
  crumb(root,[{text:'Accueil',url:'./'},{text:p.titre,url:url({parcours:p.id})},
   {text:v==='spek'?'Fiches Spek':'Carte des connaissances'}]);
  const banner=illustratedHeading(root,v==='spek'?'calendrier':'carte');
  heading(banner,p.titre,`${p.cours_ids.length} cours`);
  pathActions(banner,p);
  if(v==='spek')renderSpek(root,p);else renderGraph(root,null,p.id);
  return;
 }
 crumb(root,[{text:'Accueil',url:'./'},{text:p.titre}]);
 const copy=campusHero(root,'Mon parcours',p.titre,'Choisis une matière, puis une notion.','campus-hero--path');
 add(copy,'p','campus-meta',`${p.cours_ids.length} cours`);
 pathActions(copy,p);
 if(p.id==='annee-3')spectacleDoor(root);
 if(spek?.seances&&p.id===pack.parcours_mis_en_avant)annualUniverses(root,p);
 presenterCompagnon(root,'Je t’accompagne pendant ce parcours.','presenter');
 const featured=(p.cours_ids.length>0&&p.id===pack.parcours_mis_en_avant?(pack.cours_a_decouvrir||[]).filter(id=>p.cours_ids.includes(id)):[]);
 if(featured.length){const section=add(root,'section','featured-lessons');add(section,'h2','section-title','Pour commencer');
 const grid=add(section,'div','cards campus-featured-cards');featured.forEach(id=>card(grid,courses.get(id),p.id,true));}
 add(root,'h2','section-title','Toutes les matières');
 const groups=grouping(p.cours_ids.filter(id=>!featured.includes(id)));const chips=add(root,'nav','subject-nav');chips.setAttribute('aria-label','Choisir une matière');
 for(const [domain] of groups){
  const id='matiere-'+slug(domain);
  const subject=subjectAppearance(domain);
  const link=add(chips,'a','subject-chip',domain);link.href='#'+id;link.dataset.subjectFamily=subject.family;
  window.EkoleIcons?.prepend(link,subject.icon);
  link.addEventListener('click',event=>{
   if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
   const section=document.getElementById(id);
   if(!section)return;
   event.preventDefault();
   section.open=true;
   if(location.hash!==link.hash)history.pushState(history.state,'',link.hash);
   section.scrollIntoView({block:'start'});
   section.querySelector('summary').focus({preventScroll:true});
  });
 }
 for(const [domain,arr] of groups){const sec=add(root,'details','subject-section');sec.id='matiere-'+slug(domain);
 const subject=subjectAppearance(domain);
 sec.dataset.subjectFamily=subject.family;sec.open=location.hash==='#'+sec.id;
 const summary=add(sec,'summary','section-head');
 const title=add(summary,'span','subject-title',domain);
 window.EkoleIcons?.prepend(title,subject.icon);
 add(summary,'span','count',arr.length+' cours');
 const grid=add(sec,'div','cards');for(const c of arr)card(grid,c,p.id);
 }
}
function slug(text){return text.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-');}
function catalog(root){
 const search=$('#search').value.trim().toLocaleLowerCase('fr'),d=$('#domain').value;
 const filtered=pack.cours.filter(c=>(!d||c.discipline===d)&&(!search||[c.titre,c.objectif,c.discipline,c.id].join(' ').toLocaleLowerCase('fr').includes(search)));
 crumb(root,[{text:'Accueil',url:'./'},{text:'Bibliothèque'}]);heading(illustratedHeading(root,'bibliotheque'),'Bibliothèque',`${filtered.length} cours sur ${pack.cours.length}.`);
 presenterCompagnon(root,'Cherche un sujet qui t’intéresse.','reflechir');
 const grid=add(root,'div','cards');for(const c of filtered)card(grid,c,getPathFor(c.id));if(!filtered.length)add(root,'p','empty','Aucun cours trouvé. Essaie un autre mot.');
}
function pastoralStyles(){
 const cfg=pack?.visuels_themes;
 return pack?.id==='ecole-pastorale' && Array.isArray(cfg?.styles) ? cfg.styles : [];
}
function selectedPastoralStyle(){
 const all=pastoralStyles();
 if (!all.length) return null;
 let saved='';try { saved=sessionStorage.getItem('ekole-pastorale-style')||''; } catch(_) {}
 return all.find(x=>x.id===saved) || all.find(x=>x.id===pack.visuels_themes.default) || all[0];
}
function pickPastoralStyle(root){
 const styles=pastoralStyles();
 if (!styles.length) return;
 const chosen=selectedPastoralStyle();
 const section=add(root,'section','pastorale-style-choice');
 add(section,'h2','','Style des illustrations');
 const label=add(section,'label','stage-select-label','Choisir le style visuel');
 const menu=add(label,'select','stage-picker');
 menu.setAttribute('aria-label','Style des illustrations École Pastorale');
 for(const style of styles){ const option=add(menu,'option','',style.name);option.value=style.id; }
 menu.value=chosen?.id || '';
 menu.addEventListener('change',()=>{
  if(!styles.some(s=>s.id===menu.value)) return;
  try { sessionStorage.setItem('ekole-pastorale-style',menu.value); } catch(_) {}
  location.reload();
 });
 add(section,'p','hint','Les cours conservent leur contenu. Seules les illustrations approuvées pour ce style sont affichées.');
}
let iconikVisualTheme = '';
async function pickIconikTheme(root,cid){
 iconikVisualTheme='';
 let data;try{data=await fetchJson('/api/visuels-themes/'+encodeURIComponent(cid)+'.json');}catch(_){return;}
 const themes=Array.isArray(data.themes)?data.themes:[];if(!themes.length)return;
 let saved='';try{saved=sessionStorage.getItem('ekole-iconik-visuel')||'';}catch(_){}
 const preferred=selectedUniverse()?.id;
 iconikVisualTheme=themes.includes(saved)?saved:themes.includes(preferred)?preferred:themes[0];
 const section=add(root,'section','pastorale-style-choice');
 add(section,'h2','','Univers des illustrations');
 const label=add(section,'label','stage-select-label','Choisir un univers visuel');
 const menu=add(label,'select','stage-picker');menu.setAttribute('aria-label','Univers des illustrations Iconik');
 const names={camping:'Camping entre amis',jardinage:'Les jardins du village',jazz:'Le festival de jazz'};
 for(const theme of themes){const opt=add(menu,'option','',names[theme]||theme);opt.value=theme;}
 menu.value=iconikVisualTheme;
 menu.addEventListener('change',()=>{try{sessionStorage.setItem('ekole-iconik-visuel',menu.value);}catch(_){}location.reload();});
 add(section,'p','hint','Variantes intégrées au catalogue · Le contenu pédagogique demeure identique.');
}
async function approvedImages(cid,theme){
 const suffix=theme?'?theme='+encodeURIComponent(theme):'';
 try{
  const data=await fetchJson('/api/visuels/'+encodeURIComponent(cid)+'.json'+suffix);
  return Array.isArray(data.visuels)?data.visuels:[];
 }catch(_){return [];}
}
async function showApprovedImages(host,cid,index){
 const theme=selectedPastoralStyle()?.id || iconikVisualTheme || selectedUniverse()?.id;
 const images=await approvedImages(cid,theme);
 const placement=index<2?'decouvrir':index<4?'explorer':'essayer';
 for(const item of images.filter(v=>v.placement===placement)){
  const fig=add(host,'figure','lesson-illustration');const image=add(fig,'img');
  image.alt=item.alt||'Illustration';image.loading='lazy';
  image.addEventListener('error',()=>fig.remove(),{once:true});image.src=item.url;
  add(fig,'figcaption','hint',item.alt||'');
 }
}
async function detail(root,c){
 const q=current(),retour=activeReturn(q,c.id),group=paths.get(retour),mode=q.get('vue');
 crumb(root,[{text:'Accueil',url:'./'},...(group?[{text:group.titre,url:url({parcours:group.id})}]:[{text:'Bibliothèque',url:url({page:'cours'})}]),{text:c.titre}]);
 const head=add(root,'div','course-intro');
 const words=add(head,'div');
 heading(words,c.titre,c.objectif||'',c.discipline);
 const theme=selectedUniverse();
 const companion=theme&&universeCompanion(theme);
 if(companion&&base==='/eleve/'){
  const art=add(head,'div','course-intro-art');
  const portrait=window.EkolePersonnages.companion(art,companion,niveauPage(),'presenter',true);
  portrait.setAttribute('aria-hidden','true');
  approvedImages(c.id,theme.id).then(images=>{
   const picture=images.find(item=>item.placement==='decouvrir')||images[0];
   if(!picture||!art.isConnected)return;
   const img=add(art,'img','course-scene');
   img.alt=picture.alt||'';
   img.onerror=()=>img.remove();
   img.src=picture.url;
  });
 }
 pickUniverse(root);
 pickPastoralStyle(root);
 if(pack?.id==='primaire-qc')await pickIconikTheme(root,c.id);
 presenterCompagnon(root,mode==='pratique'?'Observe les indices et essaie par toi-même.':'Découvrons cette notion ensemble.','expliquer');
 const themed=await universeForCourse(root,c,retour);
 if(themed)c={...c,activite_locale:true,activites_locales:[themed,...(c.activites_locales||[])]};
 const status=add(root,'div','course-status');const statusLabel=add(status,'span','small-note',coursePublicationLabel(c));
 const tabs=add(root,'nav','course-tabs');tabs.setAttribute('aria-label','Explorer la notion');
 if(c.fiche_decouverte){
  const discovery=add(tabs,'a','tab','Fiche de découverte');
  discovery.href='/notions-spek/'+encodeURIComponent(c.id)+'/fr/index.html';
  window.EkoleIcons?.prepend(discovery,'document');
 }
 const openBank=reviewedBanks.has(c.id);
 let savedBank=false;
 try{savedBank=Boolean(sessionStorage.getItem('ekole-reviewed-bank:'+c.id));}catch(_){}
 if(openBank||savedBank)a(tabs,'Questions relues',ctxLink(c.id,retour,{vue:'banque'}),'tab');
 if(c.micro_mondes){
  const practice=add(tabs,'a','tab','Micro-mondes');
  practice.href='/eleve/mondes-v12/?'+new URLSearchParams({cours:c.id});
  window.EkoleIcons?.prepend(practice,'blocks');
 }
 const views=[['lecon','La leçon','book']];
 if(spek?.seances?.[c.id]?.length)views.push(['seances','Séances','document']);
 if(activities?.activites?.some(x=>x.cours_id===c.id))views.push(['pratique','Je pratique','pencil']);
 if(c.activite_locale)views.push(['activite','Exercice','pencil']);
 views.push(['spek','Fiches Spek','document']);
 if(graph)views.push(['carte','Carte des liens','network']);
 for(const [key,label,icon] of views){
  const selected=(mode||'lecon')===key;
  const tab=a(tabs,label,ctxLink(c.id,retour,key==='lecon'?{}:{vue:key}),'tab'+(selected?' selected':''));
  if(selected)tab.setAttribute('aria-current','page');
  window.EkoleIcons?.prepend(tab,icon);
 }
 if(mode==='banque'&&(openBank||savedBank)){renderReviewedBank(root,c,openBank);return;}
 if(mode==='seances'&&spek?.seances?.[c.id]?.length){renderAnnualSessions(root,c,retour);return;}
 if(mode==='activite'&&c.activite_locale){await renderLocalActivity(root,c,retour);return;}
 if(mode==='pratique'){renderPractice(root,c);return;}if(mode==='spek'){renderSpek(root,group||null,c.id);return;}if(mode==='carte'){renderGraph(root,c.id,retour);return;}
 const summary=add(root,'div','course-objective');add(summary,'strong','','Ce que je vais apprendre');add(summary,'p','',c.objectif||'Objectif non renseigné');
 if(spek?.seances?.[c.id]?.length)buttonlink(summary,'Voir les séances et les exercices',
  ctxLink(c.id,retour,{vue:'seances'}),'button-link');
 let data;try{data=await fetchJson('/api/cours/'+encodeURIComponent(c.id)+'.json');}catch(e){add(root,'p','warning',e.message);return;}
 if(data.id!==c.id||!Array.isArray(data.modules)){add(root,'p','warning','Modules indisponibles ou incorrects.');return;}
 if(!data.modules.length){
  statusLabel.textContent=coursePublicationLabel({publication_eleve:false,etat_publication_eleve:data.statut_publication});
  add(root,'p','empty',data.message||'Cette leçon est en préparation pour les élèves.');
  if(c.fiche_decouverte){
   const discovery=add(root,'a','button-link primary','Ouvrir la fiche de découverte');
   discovery.href='/notions-spek/'+encodeURIComponent(c.id)+'/fr/index.html';
  }
  return;
 }
 let index=Math.max(0,data.modules.findIndex(m=>m.id===q.get('module')));const mod=data.modules[index];
 const bar=add(root,'div','stage-top');add(bar,'span','stage-counter',`Étape ${index+1} sur ${data.modules.length}`);
 const jump=add(bar,'label','stage-select-label','Aller à une étape');const select=add(jump,'select','stage-picker');select.setAttribute('aria-label','Choisir une étape du cours');
 for(const [i,m] of data.modules.entries()){const op=add(select,'option','',`${i+1}. ${m.titre}`);op.value=m.id;if(i===index)op.selected=true;}
 select.addEventListener('change',()=>{location.href=url(ctxLink(c.id,retour,{module:select.value}));});
 const progress=add(root,'div','step-progress');progress.setAttribute('role','progressbar');progress.setAttribute('aria-valuemin','1');progress.setAttribute('aria-valuemax',String(data.modules.length));progress.setAttribute('aria-valuenow',String(index+1));progress.setAttribute('aria-label','Étape affichée');add(progress,'span','step-progress-bar').style.width=((index+1)/data.modules.length*100)+'%';
 const panel=add(root,'article','lesson-panel');add(panel,'h2','lesson-title',mod.titre||'Étape');
 await showApprovedImages(panel,c.id,index);
 // Illustration et texte côte à côte lorsque l’espace disponible le permet.
 const body=add(panel,'div','lesson-reading');
 const figures=Array.from(panel.querySelectorAll(':scope > .lesson-illustration'));
 if(figures.length){const art=add(body,'div','lesson-art');for(const figure of figures)art.append(figure);body.classList.add('lesson-with-art');}
 const reading=add(body,'div','lesson-reading-text');
 const cue=add(reading,'div','lesson-cue');
 if(companion&&!lireCompagnon())window.EkolePersonnages.companion(cue,companion,niveauPage(),'expliquer',true);
 const note=add(cue,'p','lesson-context','Lis une partie à la fois. Tu peux revenir aux autres étapes avec les boutons ci-dessous.');
 renderMarkdown(reading,mod.texte||'',{course:c.id,retour,moduleIds:data.modules.map(m=>m.id)});
 window.EkoleLearningInteractions?.render(panel,{courseId:c.id,moduleId:mod.id});
 const controls=add(root,'nav','step-controls');controls.setAttribute('aria-label','Navigation dans les étapes');
 if(index>0)buttonlink(controls,'← Étape précédente',ctxLink(c.id,retour,{module:data.modules[index-1].id}),'button-link');
 else add(controls,'span','hint','Début du cours');
 if(index<data.modules.length-1)buttonlink(controls,'Étape suivante →',ctxLink(c.id,retour,{module:data.modules[index+1].id}),'button-link primary');
 else buttonlink(controls,`← Retour au ${group?group.titre:'catalogue'}`,group?{parcours:group.id}:{page:'cours'},'button-link primary');
 /* Aucune note ni critère enseignant dans l’interface ou le DOM de l’élève. */
}
function introNotice(root,msg){add(root,'p','review-note',msg);}

function renderAnnualSessions(root,course,retour){
 const items=spek.seances[course.id];
 const selection=current().get('seance');
 const session=items.find(item=>item.id===selection);
 const params=ctxLink(course.id,retour,{vue:'seances'});
 if(!session){
  add(root,'h2','section-title','Séances');
  const list=add(root,'div','spek-list');
  for(const item of items){
   const link=a(list,'',{...params,seance:item.id},'spek-item');
   add(link,'strong','',item.titre);
   add(link,'span','hint',`Semaine ${item.semaine} · ${item.duree} min`);
   add(link,'span','',item.objectif);
  }
  return;
 }
 buttonlink(root,'← Toutes les séances du cours',params,'back-link');
 if(retour==='annee-3')buttonlink(root,'Explorer par notion',{parcours:retour,vue:'notions'},'back-link');
 const mission=current().get('mission');
 const step=current().get('etape');
 if(pack.compilation_akor_kamel&&/^[a-z0-9-]+$/.test(mission||'')&&/^[a-z0-9-]+$/.test(step||'')){
  const back=add(root,'a','button-link','Retour à ma mission');
  back.href='/mission-apercu/?'+new URLSearchParams({mission,etape:step,...(current().get('equipe')==='1'?{equipe:'1'}:{})});
 }
 const panel=add(root,'article','lesson-panel');
 const language=course.id.startsWith('qc-pri-ale-')?'en':'fr-CA';
 add(panel,'h2','lesson-title',session.titre).lang=language;
 add(panel,'p','hint',`Semaine ${session.semaine} · ${session.duree} min`);
 add(panel,'p','',session.objectif).lang=language;
 add(panel,'h3','','Matériel');
 const supply=add(panel,'ul');
 supply.lang=language;
 for(const item of session.materiel)add(supply,'li','',item);
 if(pack.materiel_3e===true){
  const query=new URLSearchParams({id:session.activite});
  fetchJson('/api/materiel/seance.json?'+query).then(plan=>{
   if(!supply.isConnected||!plan.besoins?.length)return;
   supply.replaceChildren();
   supply.lang='fr-CA';
   for(const need of plan.besoins){
    const optionnel=need.niveau==='optionnel'||need.niveau==='facultatif';
    const items=need.choix?.map(item=>item.quantite>1?`${item.quantite} × ${item.titre}`:item.titre);
    const text=items?.length?items.join(', '):need.texte;
    const pending=need.niveau==='a_preciser'||['a_confirmer','manquant','a_preciser'].includes(need.statut);
    add(supply,'li','',text+(optionnel?' (facultatif)':pending?' (à confirmer avec ton enseignant)':''));
   }
  }).catch(()=>{});
 }
 const blocks=[['Exemple guidé','modelage'],['À toi de pratiquer','pratique'],
               ['Défi à réaliser','transfert'],['Ce que je vérifie','critere']];
 for(const [label,key] of blocks){
  add(panel,'h3','',label);
  renderMarkdown(panel,session[key],null);
  panel.lastElementChild.lang=language;
 }
 const actions=add(panel,'div','step-controls');
 const context=mission&&step?{mission,etape:step,...(current().get('equipe')==='1'?{equipe:'1'}:{})}:{};
 buttonlink(actions,'Faire l’exercice',ctxLink(course.id,retour,{vue:'activite',activite:session.activite,...context}),
  'button-link primary');
 buttonlink(actions,'Remettre le défi',ctxLink(course.id,retour,{vue:'activite',mode:'bilan',activite:session.activite,...context}));
}

function renderSpek(root,p,courseId=''){
 const returnPath=p?.id||pack.parcours_mis_en_avant;
 add(root,'h2','section-title',spek?.seances?spek.titre:'Fiches Spek · propositions');
 const scoped=courses.get(courseId);
 if(scoped?.activites_locales?.some(item=>item.spek&&!item.seance)){
  const section=add(root,'div','spek-list');
  for(const item of scoped.activites_locales.filter(item=>item.spek&&!item.seance)){
   const path='/apercus-spek/'+encodeURIComponent(item.id)+'/';
   for(const [lang,label] of [['fr','Français'],['en','English']]){
    const link=add(section,'a','spek-item',item.titre+' · '+label);
    link.href=path+lang+'/index.html';
   }
  }
 }
 if(!spek){if(!scoped?.activites_locales?.length)add(root,'p','empty','Aucune fiche Spek n’est fournie par ce dépôt.');return;}
 introNotice(root,spek.avertissement||'Fiches à valider.');
 const relevant=spek.semaines.filter(s=>!courseId||s.correspondances.some(c=>c.id===courseId)
  ||s.seances?.some(session=>session.cours===courseId));
 if(!relevant.length){add(root,'p','empty','Aucune fiche Spek reliée à ce cours pour le moment.');if(courseId)buttonlink(root,'Voir toutes les fiches Spek',{parcours:returnPath,vue:'spek'});return;}
 const pick=current().get('fiche');const currentWeek=relevant.find(s=>s.id===pick);
 if(currentWeek){buttonlink(root,'← Toutes les fiches',courseId?ctxLink(courseId,returnPath,{vue:'spek'}):{parcours:returnPath,vue:'spek'},'back-link');
 add(root,'h3','week-heading',currentWeek.titre);
 const content=add(root,'article','spek-sheet');
 for(const [label,key] of [['Objectif','objectif'],['Préalables','prerequis'],['Déroulement','etapes'],['Je fais le point','reflexion']]){
 if(currentWeek[key]?.length){add(content,'h4','',label);const lst=add(content,'ul','');currentWeek[key].forEach(t=>add(lst,'li','',t));}}
 if(currentWeek.routines?.length){
  add(content,'h4','','Routines de la semaine');
  const list=add(content,'ul');
  for(const routine of currentWeek.routines){
   const line=add(list,'li');add(line,'strong','',routine.titre+' · ');add(line,'span','',routine.consigne);
  }
 }
 if(currentWeek.seances?.length){
  add(content,'h4','','Séances prévues');
  const list=add(content,'div','spek-list');
  for(const item of currentWeek.seances){
   const found=courses.get(item.cours);
   if(!found)continue;
   const link=a(list,'',ctxLink(item.cours,returnPath,{vue:'seances',seance:item.id}),'spek-item');
   add(link,'strong','',item.titre);
   add(link,'span','hint',found.discipline+' · '+item.duree+' min');
  }
 }
 const ul=add(content,'div','spek-related');for(const c of currentWeek.correspondances){const found=courses.get(c.id);
 if(found)buttonlink(ul,'Aller à la leçon : '+found.titre,ctxLink(c.id,returnPath),'button-link');}
 if(currentWeek.limites?.length){const warn=add(content,'p','review-note',currentWeek.limites.join(' '));}
 return;}
 const list=add(root,'div','spek-list');for(const w of relevant){const x=a(list,'',courseId?ctxLink(courseId,returnPath,{vue:'spek',fiche:w.id}):{parcours:returnPath,vue:'spek',fiche:w.id},'spek-item');
 add(x,'strong','',w.titre);add(x,'span','hint',w.objectif[0]||'Voir la fiche');add(x,'span','card-next','Lire la fiche →');}
}
function renderPractice(root,c){
 const activity=activities?.activites.find(x=>x.cours_id===c.id);
 add(root,'h2','section-title','Je pratique');
 introNotice(root,activities?.avertissement||'Activité de démonstration.');
 if(!activity){add(root,'p','empty','Pas encore d’activité interactive pour ce cours.');return;}
 const box=add(root,'section','practice-card');add(box,'h3','',activity.titre);if(activity.consigne)add(box,'p','',activity.consigne);
 if(activity.type==='groupes-egaux'){
  const controls=add(box,'div','manip-controls');const groups=add(controls,'label','', 'Nombre de groupes');const a=add(groups,'input');a.type='range';a.min='1';a.max='7';a.value='3';
  const items=add(controls,'label','','Jetons par groupe');const b=add(items,'input');b.type='range';b.min='1';b.max='7';b.value='4';
  const result=add(box,'p','manip-answer');result.setAttribute('role','status');const board=add(box,'div','group-board');
  board.setAttribute('aria-hidden','true');
  const refresh=()=>{const count=Number(a.value),each=Number(b.value);board.replaceChildren();for(let i=0;i<count;i++){
   const g=add(board,'div','single-group');g.setAttribute('aria-label',`Groupe ${i+1} : ${each} jetons`);for(let j=0;j<each;j++)add(g,'span','token','●');}
   result.textContent=`${count} groupes de ${each} jetons = ${count} × ${each} = ${count*each} jetons`;
  };a.addEventListener('input',refresh);b.addEventListener('input',refresh);refresh();
 }else if(activity.type==='question-choix'){
  add(box,'p','practice-text',activity.texte);
  const question=add(box,'h4','',activity.question);
  question.id='practice-question';
  const choices=add(box,'div','choices');
  choices.setAttribute('role','group');
  choices.setAttribute('aria-labelledby',question.id);
  const feedback=add(box,'p','feedback');
  feedback.setAttribute('role','status');
  feedback.setAttribute('aria-atomic','true');
  activity.choix.forEach((option,i)=>{const btn=add(choices,'button','choice',option);btn.type='button';btn.addEventListener('click',async()=>{
   const buttons=[...choices.querySelectorAll('button')];
   if(choices.getAttribute('aria-busy')==='true')return;
   choices.setAttribute('aria-busy','true');
   feedback.textContent='Vérification en cours…';
   for(const n of buttons)n.setAttribute('aria-disabled','true');
   try{
    const response=await fetch('/api/integrations/activites/verifier',{method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({cours:c.id,choix:i})});
    if(!response.ok)throw Error('Vérification indisponible.');
    const outcome=await response.json();
    for(const n of buttons){
     n.classList.remove('good','bad');
     n.setAttribute('aria-pressed',String(n===btn));
    }
    btn.classList.add(outcome.correct?'good':'bad');
    feedback.textContent=(outcome.correct?'Oui, bonne interprétation. ':'Pas tout à fait. ')+outcome.retroaction;
    reactionCompagnon(outcome.correct);
   }catch(error){feedback.textContent=error.message;}
   finally{
    for(const n of buttons)n.removeAttribute('aria-disabled');
    choices.removeAttribute('aria-busy');
   }
  });});
 }
 add(box,'p','practice-privacy','Cet exercice de pratique ne crée ni note ni dossier d’élève.');
}
function graphMeaning(edge,focus){
 if(edge.type==='requires')return edge.to===focus?'Notion qui s’appuie sur celle-ci':'Préalable';
 if(edge.type==='recommends_before')return edge.to===focus?'Notion conseillée ensuite':'Notion conseillée avant';
 return 'Renforcement / transfert';
}
function graphNeighbors(data,{focus='',path='',discipline='',kind='',released=false,cross=true,search=''}={}){
 const nodes=data.noeuds||{}, members=path?new Set(data.parcours?.[path]?.cours_ids||[]):null;
 const normalize=text=>String(text||'').normalize('NFD').replace(/\p{M}/gu,'').toLocaleLowerCase('fr');
 const phrase=normalize(search.trim());
 const matches=id=>{
  const node=nodes[id];
  return node&&(!discipline||node.discipline===discipline)&&(!released||node.publication_eleve)&&
   (!phrase||normalize([id,node.titre,node.discipline].join(' ')).includes(phrase));
 };
 const ids=Object.keys(nodes).filter(id=>(!members||members.has(id))&&matches(id));
 const edges=(data.relations||[]).filter(e=>{
  if(!nodes[e.from]||!nodes[e.to]||kind&&e.type!==kind)return false;
  if(focus){if(e.from!==focus&&e.to!==focus)return false;const other=e.from===focus?e.to:e.from;
   return (!members||members.has(other)||(cross&&members.has(focus)))&&matches(other);}
  if(members){
   if(cross){if(!members.has(e.from)&&!members.has(e.to))return false;}
   else if(!members.has(e.from)||!members.has(e.to))return false;
  }
  return (!released||nodes[e.from].publication_eleve&&nodes[e.to].publication_eleve)&&
    (matches(e.from)||matches(e.to));
 });
 return {ids,edges};
}
function renderGraph(root,focus,returnPath=''){
 const header=returnPath||focus?root:illustratedHeading(root,'carte');
 add(header,'h2','section-title','Carte des liens entre notions');
 if(pack.exploration_konstellation){
  const link=add(header,'a','button-link','Ouvrir l’aperçu visuel Konstellation');
  link.href='/eleve/konstellation/?'+new URLSearchParams({retour:'/eleve/',...(focus?{focus}:{})});
 }
 introNotice(root,'Les liens proviennent des prérequis du catalogue et de son aperçu public. Ils ne mesurent pas tes réussites et n’autorisent pas une publication.');
 if(!graph){add(root,'p','empty','Aucun graphe associé à ce dépôt.');return;}
 const nodes=graph.noeuds||{};
 const pathFor=id=>paths.get(returnPath)?.cours_ids.includes(id)?returnPath:getPathFor(id);
 if(focus){
  const main=add(root,'div','graph-focus');add(main,'strong','',nodes[focus]?.titre||courses.get(focus)?.titre||focus);
  if(nodes[focus])add(main,'span','hint',coursePublicationLabel(nodes[focus]));
  buttonlink(main,'Voir la leçon ou son état',ctxLink(focus,pathFor(focus)),'back-link');
  buttonlink(main,'Toutes les notions',returnPath?{parcours:returnPath,vue:'carte'}:{page:'carte'},'back-link');
 }
 const options=add(root,'div','graph-options');
 function select(label,entries,value=''){
  const wrap=add(options,'label','stage-select-label',label);const control=add(wrap,'select');
  for(const [id,name] of entries){const opt=add(control,'option','',name);opt.value=id;}
  control.value=value;return control;
 }
 const path=select('Parcours',[['','Tous les parcours'],...Object.entries(graph.parcours||{}).map(([id,p])=>[id,p.titre])],returnPath);
 const disciplines=[...new Set(Object.values(nodes).map(n=>n.discipline).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'fr'));
 const discipline=select('Matière',[['','Toutes les matières'],...disciplines.map(d=>[d,d])]);
 const kind=select('Relation',[['','Tous les liens'],['requires','Préalables'],['recommends_before','Notions conseillées'],['reinforces','Renforcement']]);
 const search=add(add(options,'label','stage-select-label','Chercher une notion'),'input');search.type='search';search.placeholder='Titre, matière…';
 const availableLabel=add(options,'label','graph-checkbox');const released=add(availableLabel,'input');released.type='checkbox';add(availableLabel,'span','','Leçons disponibles seulement');
 const crossLabel=add(options,'label','graph-checkbox');const cross=add(crossLabel,'input');cross.type='checkbox';cross.checked=true;add(crossLabel,'span','','Inclure les liens vers d’autres parcours');
 const count=add(root,'p','hint');
 count.setAttribute('role','status');
 count.setAttribute('aria-atomic','true');
 const output=add(root,'section','graph-results');
 output.setAttribute('aria-label','Résultats de la carte des notions');
 function filter(){
  output.replaceChildren();
  const result=graphNeighbors(graph,{focus:focus||'',path:path.value,discipline:discipline.value,kind:kind.value,
                                     released:released.checked,cross:cross.checked,search:search.value});
  count.textContent=result.edges.length+' lien(s) pédagogique(s)'+(focus?'':', '+result.ids.length+' notion(s)');
  if(!result.edges.length)add(output,'p','empty','Aucun lien correspondant à ces filtres.');
  const grid=add(output,'div','relations');
  function nodeLink(panel,id){
   const node=nodes[id];if(!node)return;
   const ret=paths.get(path.value)?.cours_ids.includes(id)?path.value:pathFor(id);
   buttonlink(panel,node.titre,ctxLink(id,ret,{vue:'carte'}),'relation-link');
   add(panel,'p','hint',coursePublicationLabel(node));
  }
  for(const edge of result.edges){
   const panel=add(grid,'article','relation-card');
   add(panel,'span','eyebrow',graphMeaning(edge,focus));
   if(focus)nodeLink(panel,edge.from===focus?edge.to:edge.from);
   else{
    nodeLink(panel,edge.from);
    add(panel,'p','relation-caption',edge.type==='requires'?'S’appuie sur ↓':edge.type==='recommends_before'?'À découvrir avant ↓':'Renforce / transfère vers ↓');
    nodeLink(panel,edge.to);
   }
  }
  // Catalogue de notions, y compris celles sans lien documenté.
  if(!focus&&result.ids.length){
   const listing=add(output,'details','subject-section');listing.open=!result.edges.length;
   add(listing,'summary','section-head','Notions correspondantes ('+result.ids.length+')');
   const cards=add(listing,'div','relations');
   for(const id of result.ids){const panel=add(cards,'article','relation-card');nodeLink(panel,id);}
  }
 }
 for(const control of [path,discipline,kind,released,cross])control.addEventListener('change',filter);
 search.addEventListener('input',filter);filter();
}
async function renderPortalPages(root){
 heading(root,'Pages de l’école','Aperçus locaux issus des énoncés structurés du portail Québec.');
 const entries=await fetchJson('/api/portail-spek.json');
 const list=add(root,'ul','spek-list');
 for(const entry of entries){
  const link=add(add(list,'li'),'a','spek-item',entry.titre);
  link.href='/portail-spek/'+encodeURIComponent(entry.id)+'/fr/index.html';
 }
}
async function main(){try{
 pack=await fetchJson('/api/pack.json');if(!compatible(pack))throw Error('Paquet non compatible');
 courses=new Map(pack.cours.map(x=>[x.id,x]));paths=new Map(pack.parcours.map(x=>[x.id,x]));
 const data=await Promise.allSettled([fetchJson('/api/integrations/spek.json'),fetchJson('/api/integrations/graphe.json'),fetchJson('/api/integrations/activites.json'),fetchJson('/api/personnages/catalogue.json'),
 pack.cours.some(course=>course.fiche_decouverte)?fetchJson('/api/banques-locales/disponibles.json'):Promise.resolve([])]);
 if(data[0].status==='fulfilled'&&data[0].value.format==='ekole.spek-preview/1')spek=data[0].value;
 if(data[1].status==='fulfilled'&&data[1].value.format==='ekole.graph-preview/1')graph=data[1].value;
 if(data[2].status==='fulfilled'&&data[2].value.format==='ekole.activities-preview/1')activities=data[2].value;
 if(data[4].status==='fulfilled'&&Array.isArray(data[4].value))reviewedBanks=new Set(data[4].value);
 window.EkolePersonnages.configure(data[3].status==='fulfilled'?data[3].value:null);
 COMPAGNON_THEMES=window.EkolePersonnages.choices();
 if(pack.univers_classe&&base==='/eleve/'){
  try{
   universe=await fetchJson('/api/univers.json');
   document.documentElement.dataset.ekoleStyle=universe.style;
  }catch(_){}
 }
 const nav=$('#campus-navigation');
 if(graph&&nav){
  const link=a(nav,'Carte des notions',{page:'carte'});
  window.EkoleIcons?.prepend(link,'network');
 }
 if(pack.micro_mondes&&nav){
  const worlds=add(nav,'a','','Micro-mondes');
  worlds.href='/eleve/mondes-v12/';
  window.EkoleIcons?.prepend(worlds,'blocks');
 }
 if(pack.portail_spek&&nav){
  const link=a(nav,'Pages de l’école',{page:'portail-spek'});
  window.EkoleIcons?.prepend(link,'document');
 }
 if(pack.ateliers_creatifs===true&&nav&&base==='/eleve/'){
  const link=a(nav,'Ateliers créatifs',{page:'ateliers',retour:'annee-3'});
  window.EkoleIcons?.prepend(link,'palette');
 }
 $('#ensemble').textContent=pack.nom;$('#ensembleDescription').textContent=pack.description||'';
 $('#sidebarCount').textContent=pack.cours.length+' cours · '+pack.parcours.length+' parcours';document.title=pack.nom+' — Ekole';
 const sel=$('#domain');for(const d of [...new Set(pack.cours.map(c=>c.discipline))].sort((a,b)=>a.localeCompare(b,'fr'))){const o=add(sel,'option','',d);o.value=d;}
 $('#search').addEventListener('input',()=>{history.replaceState(null,'',url({page:'cours'}));render();});
 $('#domain').addEventListener('change',()=>{history.replaceState(null,'',url({page:'cours'}));render();});
 window.addEventListener('popstate',()=>{
  if(renderedSearch!==location.search){render();return;}
  const section=document.getElementById(location.hash.slice(1));
  if(section?.matches('details.subject-section'))section.open=true;
 });
 await render();
 }catch(e){const root=$('#main');root.replaceChildren();heading(root,'Chargement impossible');add(root,'p','warning',e.message);}}
async function render(){const root=$('#main');renderedSearch=location.search;root.replaceChildren();try{synchroniserNiveau();const q=current();const course=q.get('cours'),path=q.get('parcours');
 updateCampusNavigation(q);
 if(q.get('page')==='carte'){crumb(root,[{text:'Accueil',url:base},{text:'Carte des notions'}]);renderGraph(root,null);}
 else if(q.get('page')==='portail-spek'&&pack.portail_spek){await renderPortalPages(root);}
 else if(q.get('page')==='ateliers'&&pack.ateliers_creatifs===true&&base==='/eleve/'){ateliersCreatifs(root);}
 else if(q.get('page')==='parcours-roles'&&window.EkoleParcoursRoles){await window.EkoleParcoursRoles.render(root);}
 else if(q.get('page')==='missions'){await window.EkoleMissions.render(root,{compilationAkorKamel:pack.compilation_akor_kamel===true});}
 else if(course){const c=courses.get(course);if(!c)throw Error('Cours introuvable');await detail(root,c);}
 else if(path){const p=paths.get(path);if(!p)throw Error('Parcours introuvable');pathPage(root,p);}
 else if(q.get('page')==='cours')catalog(root);else if(q.get('page')==='parcours')pathsHome(root);else home(root);
 }catch(e){heading(root,'Impossible de présenter cette page');add(root,'p','warning',e.message);}}
function escapeHtml(s){return s.replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));}
const moduleNames={'01_':'01','02_':'02','03_':'03','04_':'04','05_':'05','06_':'06'};
function safeHref(dest,context){const value=dest.replace(/&amp;/g,'&').trim();if(!value||/[\u0000-\u001f]/.test(value))return null;
 if(/^https?:\/\//i.test(value)||/^mailto:/i.test(value)){try{const u=new URL(value);return ['https:','http:','mailto:'].includes(u.protocol)?u.href:null;}catch(_){return null;}}
 if(value.startsWith('#')&&/^#[A-Za-z][\w-]*$/.test(value))return value;
 if(context&&/^[A-Za-z0-9_-]+\.md$/i.test(value)){
 const prefix=value.slice(0,2);const found=context.moduleIds.find(x=>x.startsWith(prefix));if(found)return url(ctxLink(context.course,context.retour,{module:found}));
 }
 return null; // legacy attachments and non-published teacher files must not yield broken links
}
function inlineMarkdown(source,context){let html=escapeHtml(source);html=html.replace(/`([^`]+)`/g,'<code>$1</code>')
 .replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/__([^_]+)__/g,'<strong>$1</strong>')
 .replace(/\*([^*]+)\*/g,'<em>$1</em>');
 html=html.replace(/\[([^\]]+)\]\(([^)]+)\)/g,(_all,label,dest)=>{const href=safeHref(dest,context);return href?`<a href="${escapeHtml(href)}" rel="noopener noreferrer">${label}</a>`:`<span class="unavailable-link" title="Ressource source non publiée dans l’interface">${label} (ressource non disponible ici)</span>`;});
 return html;
}
function isTable(line){return /\|/.test(line)&&/^\s*\|?.*\|.*\|?\s*$/.test(line);}
function splitRow(line){return line.trim().replace(/^\|/,'').replace(/\|$/,'').split('|').map(s=>s.trim());}
function isSep(line){return /^\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?$/.test(line.trim());}
function blockStart(t,next){return !t||/^#{1,6}\s+/.test(t)||/^```/.test(t)||/^>\s?/.test(t)||/^[-*]\s+/.test(t)||/^\d+\.\s+/.test(t)||/^---+$/.test(t)||(isTable(t)&&isSep(next));}
function renderMarkdown(host,text,context){const wrap=add(host,'div','markdown');const lines=text.replace(/\r\n/g,'\n').split('\n');let i=0;
 while(i<lines.length){const t=lines[i].trim(),next=(lines[i+1]||'').trim();if(!t){i++;continue;}
 let match;if((match=t.match(/^(#{1,6})\s+(.*)$/))){const h=add(wrap,'h'+Math.min(6,match[1].length+2));h.innerHTML=inlineMarkdown(match[2],context);i++;continue;}
 if(/^```/.test(t)){i++;const buf=[];while(i<lines.length&&!/^```/.test(lines[i].trim()))buf.push(lines[i++]);if(i<lines.length)i++;add(wrap,'pre','',buf.join('\n'));continue;}
 if(isTable(t)&&isSep(next)){const table=add(wrap,'table');const tr=add(add(table,'thead'),'tr');splitRow(t).forEach(x=>add(tr,'th').innerHTML=inlineMarkdown(x,context));i+=2;const tbody=add(table,'tbody');while(i<lines.length&&isTable(lines[i])){const row=add(tbody,'tr');splitRow(lines[i]).forEach(x=>add(row,'td').innerHTML=inlineMarkdown(x,context));i++;}continue;}
 if(/^[-*]\s+/.test(t)||/^\d+\.\s+/.test(t)){const ordered=/^\d+\./.test(t);const ul=add(wrap,ordered?'ol':'ul');while(i<lines.length && (ordered?/^\s*\d+\.\s+/:/^\s*[-*]\s+/).test(lines[i])){add(ul,'li').innerHTML=inlineMarkdown(lines[i].replace(/^\s*(?:[-*]|\d+\.)\s+/,''),context);i++;}continue;}
 if(/^>\s?/.test(t)){const buf=[];while(i<lines.length&&/^>\s?/.test(lines[i].trim()))buf.push(lines[i++].trim().replace(/^>\s?/,''));add(wrap,'blockquote').innerHTML=inlineMarkdown(buf.join(' '),context);continue;}
 if(/^---+$/.test(t)){add(wrap,'hr');i++;continue;}
 const buf=[];while(i<lines.length&&!blockStart(lines[i].trim(),(lines[i+1]||'').trim())){if(lines[i].trim())buf.push(lines[i].trim());i++;}
 if(buf.length)add(wrap,'p').innerHTML=inlineMarkdown(buf.join(' '),context);else i++;
 }
}
function updateCampusNavigation(query){
 let section=query.get('page');
 if(section==='parcours-roles')section='missions';
 if(!section){
  if(query.has('parcours')||query.has('retour'))section='parcours';
  else section=query.has('cours')?'cours':'';
 }
 for(const link of document.querySelectorAll('#campus-navigation > a')){
  const target=new URL(link.href);
  if(target.pathname===base&&(target.searchParams.get('page')||'')===section){
   link.setAttribute('aria-current',target.search===location.search?'page':'location');
  }else{
   link.removeAttribute('aria-current');
  }
 }
}

function initCampusMenu(){
 const button=$('.campus-menu');
 const nav=$('#campus-navigation');
 if(!button||!nav)return;
 button.hidden=false;
 window.EkoleIcons?.prepend(button,'menu');
 for(const link of nav.querySelectorAll('[data-campus-icon]')){
  window.EkoleIcons?.prepend(link,link.dataset.campusIcon);
 }
 nav.dataset.collapsed='true';
 nav.addEventListener('keydown',event=>{
  if(event.key!=='Escape'||button.getAttribute('aria-expanded')!=='true')return;
  button.setAttribute('aria-expanded','false');
  nav.dataset.collapsed='true';
  button.focus();
 });
 button.addEventListener('click',()=>{
  const expanded=button.getAttribute('aria-expanded')==='true';
  button.setAttribute('aria-expanded',String(!expanded));
  nav.dataset.collapsed=String(expanded);
 });
}

initCampusMenu();
main();

/* kOA : choix par rôle pour les illustrations libres */

/* kOA : ergonomie eleve v1 */

