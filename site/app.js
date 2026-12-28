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
const current=()=>new URLSearchParams(location.search);

// Compagnons facultatifs : le catalogue appartient au paquet de contenu.
let COMPAGNON_THEMES=[];
const COMPAGNON_FLAG='ekole-demo-compagnon-active-v2';
const COMPAGNON_CHOICE='ekole-demo-compagnon-choice-v2';
function demoStorage(){try{return window.sessionStorage;}catch(_){return null;}}
function demoCompagnonActif(){
 // Catalogue v2 explicitement activé par le pack : visible sans compte ni suivi personnel.
 if(!COMPAGNON_THEMES.length||base!=='/eleve/'||pack?.id!=='primaire-qc')return false;
 if(['ekole.personnages/2','ekole.personnages/3','ekole.personnages/4'].includes(window.EkolePersonnages.catalogue.format))return pack.personnages_compagnons_actifs===true;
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
 const niveau=add(section,'label','compagnon-niveau-label','Année scolaire');
 const select=add(niveau,'select','compagnon-niveau');
 for(let i=1;i<=6;i++){const option=add(select,'option','',`${i}${i===1?'re':'e'} année`);option.value=String(i);option.selected=i===grade;}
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
  bouton.addEventListener('click',()=>{enregistrerCompagnon(theme.id,Number(select.value));render();});
 }
 select.addEventListener('change',()=>{if(choisi){enregistrerCompagnon(choisi.id,Number(select.value));render();}});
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
function pill(host,title){add(host,'span','chip',title);}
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
function card(host,c,retour=''){
 const x=a(host,'',ctxLink(c.id,retour),'card');const meta=add(x,'div','card-meta');pill(meta,c.discipline);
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
  try{sessionStorage.setItem('ekole-univers',menu.value);}catch(_){}
  const chosen=universe.themes.find(item=>item.id===menu.value);
  if(chosen?.companion&&!lireCompagnon())enregistrerCompagnon(chosen.companion,niveauPage());
  if(current().get('vue')==='activite'){
   const next=current();next.delete('activite');location.search=next.toString();
  }else location.reload();
 });
 add(box,'p','hint',theme.intro);
 a(box,'Jouer un rôle dans cet univers',{page:'parcours-roles',univers:theme.id},'button-link');
 if(current().get('page')!=='parcours')a(box,'Choisir aussi un compagnon',{page:'parcours'});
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
 heading(root,'Choisir un parcours','Choisis ton niveau pour retrouver les leçons disponibles.');
 pickUniverse(root);
 choixCompagnon(root);
 const list=add(root,'div','path-cards');const featured=pack.parcours_mis_en_avant;
 const all=[...pack.parcours].sort((x,y)=>(x.id===featured?-1:0)-(y.id===featured?-1:0));
 for(const p of all){const x=a(list,'',{parcours:p.id},'path-card');add(x,'span','eyebrow',p.id===featured?'À découvrir':'Parcours');add(x,'strong','',p.titre);add(x,'span','hint',p.cours_ids.length+' cours');}
 if(!pack.parcours.length)add(root,'p','empty','Aucun parcours disponible dans ce dépôt.');
}
function home(root){
 const featured=paths.get(pack.parcours_mis_en_avant);
 if(featured){crumb(root,[{text:'Accueil'}]);heading(root,`Bonjour, bienvenue dans ${pack.nom}`,'Commence par choisir une activité ou retrouve ton parcours.');
 pickUniverse(root);
 presenterCompagnon(root,'Salut ! Découvrons une notion à ton rythme.','saluer');
 const hero=add(root,'section','feature-hero');add(hero,'span','eyebrow','Parcours mis en avant');add(hero,'h2','',featured.titre);
 add(hero,'p','',`${featured.cours_ids.length} cours organisés par matière. Tu peux explorer une notion à ton rythme.`);
 buttonlink(hero,`Explorer la ${featured.titre} →`,{parcours:featured.id},'button-link primary');
 }else heading(root,'Bienvenue',pack.description||'');
 add(root,'h2','section-title','Autres parcours');const grid=add(root,'div','path-cards');for(const p of pack.parcours){if(featured&&p.id===featured.id)continue;const item=a(grid,'',{parcours:p.id},'path-card');add(item,'strong','',p.titre);add(item,'span','hint',`${p.cours_ids.length} cours`);}
 if(!pack.parcours.length)add(root,'p','empty','Aucun parcours n’est encore publié.');
 const disclaimer=add(root,'p','disclaimer',`Contenus : ${pack.statut||'statut non précisé'}. Ce portail ne déclare aucune validation pédagogique.`);
}
function pathPage(root,p){
 crumb(root,[{text:'Accueil',url:'./'},{text:p.titre}]);
 heading(root,p.titre,`${p.cours_ids.length} cours · Choisis une matière, puis une notion.`,'Mon parcours');
 presenterCompagnon(root,'Je t’accompagne pendant ce parcours.','presenter');
 if(p.id===pack.parcours_mis_en_avant||graph){const actions=add(root,'div','quick-actions');if(p.id===pack.parcours_mis_en_avant)buttonlink(actions,'Explorer les fiches Spek',{parcours:p.id,vue:'spek'},'button-link');if(graph)buttonlink(actions,'Carte des connaissances',{parcours:p.id,vue:'carte'},'button-link');}
 const q=current(),v=q.get('vue');if(v==='spek'){renderSpek(root,p);return;}if(v==='carte'){renderGraph(root,null,p.id);return;}
 const featured=(p.cours_ids.length>0&&p.id===pack.parcours_mis_en_avant?(pack.cours_a_decouvrir||[]).filter(id=>p.cours_ids.includes(id)):[]);
 if(featured.length){const section=add(root,'section','featured-lessons');add(section,'h2','section-title','Trois notions pour commencer');
 const grid=add(section,'div','cards');featured.forEach(id=>card(grid,courses.get(id),p.id));}
 add(root,'h2','section-title','Toutes les matières');add(root,'p','hint','Ouvre seulement la matière qui t’intéresse. Les autres restent rangées.');
 const groups=grouping(p.cours_ids.filter(id=>!featured.includes(id)));const chips=add(root,'nav','subject-nav');chips.setAttribute('aria-label','Choisir une matière');
 for(const [domain] of groups){const href=add(chips,'a','subject-chip',domain);href.href='#matiere-'+slug(domain);href.addEventListener('click',()=>{const elem=document.getElementById('matiere-'+slug(domain));if(elem)elem.open=true;});}
 for(const [domain,arr] of groups){const sec=add(root,'details','subject-section');sec.id='matiere-'+slug(domain);
 const summary=add(sec,'summary','section-head');add(summary,'span','subject-title',domain);add(summary,'span','count',arr.length+' cours');
 const grid=add(sec,'div','cards');for(const c of arr)card(grid,c,p.id);
 }
}
function slug(text){return text.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9]+/g,'-');}
function catalog(root){
 const search=$('#search').value.trim().toLocaleLowerCase('fr'),d=$('#domain').value;
 const filtered=pack.cours.filter(c=>(!d||c.discipline===d)&&(!search||[c.titre,c.objectif,c.discipline,c.id].join(' ').toLocaleLowerCase('fr').includes(search)));
 crumb(root,[{text:'Accueil',url:'./'},{text:'Bibliothèque'}]);heading(root,'Bibliothèque',`${filtered.length} cours sur ${pack.cours.length}.`);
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
async function showApprovedImages(host,cid,index){
 const theme=selectedPastoralStyle()?.id || iconikVisualTheme || selectedUniverse()?.id;
 const suffix=theme?'?theme='+encodeURIComponent(theme):'';
 let data;try{data=await fetchJson('/api/visuels/'+encodeURIComponent(cid)+'.json'+suffix);}catch(_){return;}
 const placement=index<2?'decouvrir':index<4?'explorer':'essayer';
 for(const item of (data.visuels||[]).filter(v=>v.placement===placement)){
  const fig=add(host,'figure','lesson-illustration');const image=add(fig,'img');
  image.src=item.url;image.alt=item.alt||'Illustration';image.loading='lazy';
  add(fig,'figcaption','hint',item.alt||'');
 }
}
async function detail(root,c){
 const q=current(),retour=activeReturn(q,c.id),group=paths.get(retour),mode=q.get('vue');
 crumb(root,[{text:'Accueil',url:'./'},...(group?[{text:group.titre,url:url({parcours:group.id})}]:[{text:'Bibliothèque',url:url({page:'cours'})}]),{text:c.titre}]);
 heading(root,c.titre,c.objectif||'',c.discipline);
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
 }
 const openBank=reviewedBanks.has(c.id);
 let savedBank=false;
 try{savedBank=Boolean(sessionStorage.getItem('ekole-reviewed-bank:'+c.id));}catch(_){}
 if(openBank||savedBank)a(tabs,'Questions relues',ctxLink(c.id,retour,{vue:'banque'}),'tab');
 if(c.micro_mondes){
  const practice=add(tabs,'a','tab','Micro-mondes');
  practice.href='/eleve/mondes-v12/?'+new URLSearchParams({cours:c.id});
 }
 [['lecon','La leçon'],...(activities?.activites?.some(x=>x.cours_id===c.id)?[['pratique','Je pratique']]:[]),...(c.activite_locale?[['activite','Activité pilote']]:[]),['spek','Fiches Spek'],...(graph?[['carte','Carte des liens']]:[])].forEach(([k,label])=>{const x=a(tabs,label,ctxLink(c.id,retour,k==='lecon'?{}:{vue:k}),'tab'+((mode||'lecon')===k?' selected':''));if((mode||'lecon')===k)x.setAttribute('aria-current','page');});
 if(mode==='banque'&&(openBank||savedBank)){renderReviewedBank(root,c,openBank);return;}
 if(mode==='activite'&&c.activite_locale){await renderLocalActivity(root,c,retour);return;}
 if(mode==='pratique'){renderPractice(root,c);return;}if(mode==='spek'){renderSpek(root,group||null,c.id);return;}if(mode==='carte'){renderGraph(root,c.id,retour);return;}
 const summary=add(root,'div','course-objective');add(summary,'strong','','Ce que je vais apprendre');add(summary,'p','',c.objectif||'Objectif non renseigné');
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
 const note=add(reading,'p','lesson-context','Lis une partie à la fois. Tu peux revenir aux autres étapes avec les boutons ci-dessous.');
 renderMarkdown(reading,mod.texte||'',{course:c.id,retour,moduleIds:data.modules.map(m=>m.id)});
 const controls=add(root,'nav','step-controls');controls.setAttribute('aria-label','Navigation dans les étapes');
 if(index>0)buttonlink(controls,'← Étape précédente',ctxLink(c.id,retour,{module:data.modules[index-1].id}),'button-link');
 else add(controls,'span','hint','Début du cours');
 if(index<data.modules.length-1)buttonlink(controls,'Étape suivante →',ctxLink(c.id,retour,{module:data.modules[index+1].id}),'button-link primary');
 else buttonlink(controls,`← Retour au ${group?group.titre:'catalogue'}`,group?{parcours:group.id}:{page:'cours'},'button-link primary');
 /* Aucune note ni critère enseignant dans l’interface ou le DOM de l’élève. */
}
function introNotice(root,msg){add(root,'p','review-note',msg);}
function renderSpek(root,p,courseId=''){
 const returnPath=p?.id||pack.parcours_mis_en_avant;
 add(root,'h2','section-title','Fiches Spek · propositions');
 const scoped=courses.get(courseId);
 if(scoped?.activites_locales?.some(item=>item.spek)){
  const section=add(root,'div','spek-list');
  for(const item of scoped.activites_locales.filter(item=>item.spek)){
   const path='/apercus-spek/'+encodeURIComponent(item.id)+'/';
   for(const [lang,label] of [['fr','Français'],['en','English']]){
    const link=add(section,'a','spek-item',item.titre+' · '+label);
    link.href=path+lang+'/index.html';
   }
  }
 }
 if(!spek){if(!scoped?.activites_locales?.length)add(root,'p','empty','Aucune fiche Spek n’est fournie par ce dépôt.');return;}
 introNotice(root,spek.avertissement||'Fiches à valider.');
 const relevant=spek.semaines.filter(s=>!courseId||s.correspondances.some(c=>c.id===courseId));
 if(!relevant.length){add(root,'p','empty','Aucune fiche Spek reliée à ce cours pour le moment.');if(courseId)buttonlink(root,'Voir toutes les fiches Spek',{parcours:returnPath,vue:'spek'});return;}
 const pick=current().get('fiche');const currentWeek=relevant.find(s=>s.id===pick);
 if(currentWeek){buttonlink(root,'← Toutes les fiches',courseId?ctxLink(courseId,returnPath,{vue:'spek'}):{parcours:returnPath,vue:'spek'},'back-link');
 add(root,'h3','week-heading',currentWeek.titre);
 const content=add(root,'article','spek-sheet');
 for(const [label,key] of [['Objectif','objectif'],['Préalables','prerequis'],['Déroulement','etapes'],['Je fais le point','reflexion']]){
 if(currentWeek[key]?.length){add(content,'h4','',label);const lst=add(content,'ul','');currentWeek[key].forEach(t=>add(lst,'li','',t));}}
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
  const result=add(box,'p','manip-answer');result.setAttribute('aria-live','polite');const board=add(box,'div','group-board');
  const refresh=()=>{const count=Number(a.value),each=Number(b.value);board.replaceChildren();for(let i=0;i<count;i++){
   const g=add(board,'div','single-group');g.setAttribute('aria-label',`Groupe ${i+1} : ${each} jetons`);for(let j=0;j<each;j++)add(g,'span','token','●');}
   result.textContent=`${count} groupes de ${each} jetons = ${count} × ${each} = ${count*each} jetons`;
  };a.addEventListener('input',refresh);b.addEventListener('input',refresh);refresh();
 }else if(activity.type==='question-choix'){
  add(box,'p','practice-text',activity.texte);add(box,'h4','',activity.question);
  const choices=add(box,'div','choices');const feedback=add(box,'p','feedback');feedback.setAttribute('aria-live','polite');
  activity.choix.forEach((option,i)=>{const btn=add(choices,'button','choice',option);btn.type='button';btn.addEventListener('click',async()=>{
   const buttons=[...choices.querySelectorAll('button')];
   for(const n of buttons)n.disabled=true;
   try{
    const response=await fetch('/api/integrations/activites/verifier',{method:'POST',headers:{'Content-Type':'application/json'},
     body:JSON.stringify({cours:c.id,choix:i})});
    if(!response.ok)throw Error('Vérification indisponible.');
    const outcome=await response.json();
    for(const n of buttons)n.classList.remove('good','bad');
    btn.classList.add(outcome.correct?'good':'bad');
    feedback.textContent=(outcome.correct?'Oui, bonne interprétation. ':'Pas tout à fait. ')+outcome.retroaction;
    reactionCompagnon(outcome.correct);
   }catch(error){feedback.textContent=error.message;}
   finally{for(const n of buttons)n.disabled=false;}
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
 add(root,'h2','section-title','Carte des liens entre notions');
 if(pack.exploration_konstellation){
  const link=add(root,'a','button-link','Ouvrir l’aperçu visuel Konstellation');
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
 const output=add(root,'section','graph-results');output.setAttribute('aria-live','polite');
 function filter(){
  output.replaceChildren();
  const result=graphNeighbors(graph,{focus:focus||'',path:path.value,discipline:discipline.value,kind:kind.value,
                                     released:released.checked,cross:cross.checked,search:search.value});
  add(output,'p','hint',result.edges.length+' lien(s) pédagogique(s)'+(focus?'':', '+result.ids.length+' notion(s)'));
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
 if(graph){const nav=document.querySelector('.header nav');if(nav)a(nav,'Carte des notions',{page:'carte'});}
 if(pack.micro_mondes){
  const nav=document.querySelector('.header nav');
  if(nav)add(nav,'a','','Micro-mondes').href='/eleve/mondes-v12/';
 }
 if(pack.portail_spek){
  const nav=document.querySelector('.header nav');
  if(nav)a(nav,'Pages de l’école',{page:'portail-spek'});
 }
 $('#ensemble').textContent=pack.nom;$('#ensembleDescription').textContent=pack.description||'';
 $('#sidebarCount').textContent=pack.cours.length+' cours · '+pack.parcours.length+' parcours';document.title=pack.nom+' — Ekole';
 const sel=$('#domain');for(const d of [...new Set(pack.cours.map(c=>c.discipline))].sort((a,b)=>a.localeCompare(b,'fr'))){const o=add(sel,'option','',d);o.value=d;}
 $('#search').addEventListener('input',()=>{history.replaceState(null,'',url({page:'cours'}));render();});
 $('#domain').addEventListener('change',()=>{history.replaceState(null,'',url({page:'cours'}));render();});
 window.addEventListener('popstate',render);await render();
 }catch(e){const root=$('#main');root.replaceChildren();heading(root,'Chargement impossible');add(root,'p','warning',e.message);}}
async function render(){const root=$('#main');root.replaceChildren();try{synchroniserNiveau();const q=current();const course=q.get('cours'),path=q.get('parcours');
 if(q.get('page')==='carte'){crumb(root,[{text:'Accueil',url:base},{text:'Carte des notions'}]);renderGraph(root,null);}
 else if(q.get('page')==='portail-spek'&&pack.portail_spek){await renderPortalPages(root);}
 else if(q.get('page')==='parcours-roles'&&window.EkoleParcoursRoles){await window.EkoleParcoursRoles.render(root);}
 else if(q.get('page')==='missions'){await window.EkoleMissions.render(root);}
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
main();

/* kOA : choix par rôle pour les illustrations libres */

/* kOA : ergonomie eleve v1 */

