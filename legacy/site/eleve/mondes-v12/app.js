/* Ekole Élève v12 : interactions déterministes et non certifiantes, commandes accessibles au clavier. */
(()=>{'use strict';
const E=window.EkoleMondesV12,root=document.querySelector('#contenu');if(!E||!root)return;
const el=(tag,text,cls)=>{const x=document.createElement(tag);if(text!==undefined)x.textContent=String(text);if(cls)x.className=cls;return x;};
const put=(p,tag,text,cls)=>{const x=el(tag,text,cls);p.append(x);return x;};
const button=(p,label,fn,cl='btn')=>{const b=put(p,'button',label,cl);b.type='button';b.onclick=fn;return b;};
const box=(p,title)=>{const c=put(p,'section',undefined,'card');put(c,'h2',title);return c;};
let catalog=[],spec=null,state=null,trials=0,shown=0,server=false;
const link=(p,txt,href)=>{const a=put(p,'a',txt,'btn');a.href=href;return a;};
const illustrations = new Map([
 ['division-partage-14-3', ['partage','Deux élèves répartissent des jetons de bois dans des boîtes.']],
 ['division-groupement-12-4', ['groupement','Deux élèves regroupent des jetons colorés sur un tapis.']],
 ['fractions-2-5-multisupport', ['bandes','Deux élèves alignent des bandes de papier coloré.']],
 ['fractions-3-4-multisupport', ['formes','Deux élèves assemblent des formes en papier.']]
]);
function visual(p,s,thumbnail=false){
 const art=illustrations.get(s.id);
 const url=s.image_url || (art && '/media/'+art[0]+'.webp');
 if(!url)return;
 const image=put(p,'img',undefined,thumbnail?'world-thumbnail':'world-art');
 image.alt=thumbnail?'':s.image_url?(s.image_alt||s.alt_visuel||''):art[1];
 image.onerror=()=>image.remove();
 image.src=url;
}
function section(p,heading,info){const x=put(p,'div',undefined,'stage');put(x,'h3',heading);if(info)put(x,'p',info);return x;}
function renderInteraction(p){const s=spec,pr=s.parameters;
 if(s.type==='representations')for(const [key,label] of [['surface','La surface'],['bande','La bande'],['collection','Les groupes d’objets']]){const f=section(p,label,'Choisis les parts du tout.');const cells=put(f,'div',undefined,'unit-grid');for(let i=0;i<pr.parts;i++){const symbol=key==='collection'?('●'.repeat(pr.group_size)):key==='bande'?'▰':'■';const b=button(cells,symbol,()=>change({action:'toggle',part:key,index:i}),'unit');b.setAttribute('aria-pressed',String(state[key].includes(i)));b.setAttribute('aria-label',`${label} : partie ${i+1} sur ${pr.parts}${state[key].includes(i)?' choisie':''}`);}}
 if(s.type==='repartition'){
  const source=section(p,'Jetons disponibles','Choisis un jeton, puis une boîte.');const sourceRow=put(source,'div',undefined,'pills');pr.total>0&&state.bins.forEach((v,i)=>{if(v===-1){const b=button(sourceRow,'● '+(i+1),()=>change({action:'select',index:i}));b.setAttribute('aria-pressed',String(state.active===i));}});
  for(let bin=0;bin<pr.bins;bin++){const x=section(p,'Boîte '+(bin+1),'');const line=put(x,'div',undefined,'basket');state.bins.forEach((n,i)=>{if(n===bin)button(line,'● '+(i+1)+' ↩',()=>change({action:'return',index:i}));});button(x,'Déposer le jeton choisi ici',()=>change({action:'place',bin}), 'btn primary');}
 }
 if(s.type==='causalite'){
  const f=section(p,'Ordre des événements','Utilise les flèches pour organiser le récit.');state.order.forEach((id,i)=>{const card=pr.events.find(e=>e.id===id),r=put(f,'div',undefined,'row-item');put(r,'strong',(i+1)+'. '+card.text);button(r,'↑',()=>change({action:'move',index:i,direction:-1})).disabled=i===0;button(r,'↓',()=>change({action:'move',index:i,direction:1})).disabled=i===state.order.length-1;});
  const g=section(p,'Cause ou simple coïncidence ?','Les phrases suivantes expriment-elles une relation justifiée ?');pr.links.forEach((l,i)=>{const r=put(g,'div',undefined,'row-item');put(r,'strong',l.statement);for(const [v,t] of [[true,'Oui'],[false,'Non']]){const b=button(r,t,()=>change({action:'link',index:i,value:v}));b.setAttribute('aria-pressed',String(state.links[i]===v));}});
 }
 if(s.type==='preuves'){const f=section(p,'Observation ou interprétation ?','Une observation est un constat. Une interprétation propose une explication.');for(const row of pr.statements){const r=put(f,'div',undefined,'row-item');put(r,'strong',row.text);for(const [kind,text] of [['observation','J’observe'],['interpretation','Je suppose']]){const b=button(r,text,()=>change({action:'classify',id:row.id,kind}));b.setAttribute('aria-pressed',String(state.classifications[row.id]===kind));}}}
 if(s.type==='expression'){const f=section(p,'Prépare ta scène','Sélectionne les moyens que tu vas utiliser. Tu les présenteras devant une personne.');for(const g of pr.gestures){const b=button(f,g,()=>change({action:'toggle',gesture:g}),'choice');b.setAttribute('aria-pressed',String(state.selected.includes(g)));}put(f,'p','Aucun score automatique : une personne observe l’expression, l’intention et les deux moyens employés.','teacher');}
}
function render(){root.replaceChildren();link(root,'← Tous les micro-mondes','./');const hero=put(root,'div',undefined,'world-hero');const text=put(hero,'div');put(text,'p','Entraînement · Pas de note scolaire','eyebrow');put(text,'h1',spec.title);put(text,'p',spec.instruction);visual(hero,spec);const area=box(root,'À toi de manipuler');renderInteraction(area);const c=put(root,'div',undefined,'actions');button(c,'Vérifier mon essai',verify,'btn primary');button(c,'Un indice',()=>showHint());button(c,'Recommencer',()=>{state=E.initial(spec,server);trials=0;shown=0;render();});put(root,'p','Chaque réussite vérifie seulement cette construction. Explique tes choix à une personne pour montrer ce que tu comprends.','muted');}
async function verify(){
 const controls=[...root.querySelectorAll('button')].filter(node=>!node.disabled);
 for(const node of controls)node.disabled=true;
 try{
  let result;
  if(server){
   const response=await fetch('/api/micro-mondes/verifier',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id:spec.id,state})});
   if(!response.ok)throw Error('Vérification indisponible.');
   result=await response.json();
  }else result=E.evaluate(spec,state);
  trials++;shown++;showFeedback(result);
 }catch(error){
  put(root,'p',error.message,'status').setAttribute('role','status');
 }finally{for(const node of controls)node.disabled=false;}
}
function change(a){
 const buttons=[...root.querySelectorAll('button')];
 const focusIndex=buttons.indexOf(document.activeElement);
 state=E.apply(spec,state,a,server);render();
 if(focusIndex>=0){const next=root.querySelectorAll('button');
  if(next.length)next[Math.min(focusIndex,next.length-1)].focus({preventScroll:true});}
}
function showHint(){const status=put(root,'div',undefined,'status');status.setAttribute('role','status');const hints={representations:['Commence par compter toutes les parts égales de chaque support.','Combien de parts choisis-tu parmi toutes les parts ?'],repartition:['Choisis un jeton, puis place-le dans une boîte.','Compare les boîtes et examine si un reste est normal.'],causalite:['Cherche l’événement qui doit arriver avant les autres.','Un événement vient-il vraiment provoquer l’autre ?'],preuves:['Le texte décrit-il un fait visible ou propose-t-il une explication ?','Les mots « parce que » indiquent souvent une interprétation.'],expression:['Choisis deux moyens différents : voix, corps ou espace.','Demande à une personne si ton intention est perceptible.']};put(status,'p',hints[spec.type][Math.min(shown++,1)]);}
function showFeedback(result){
 const s=put(root,'section',undefined,'status');s.setAttribute('role','status');
 put(s,'h2',result.correct?'Construction vérifiée':'Regarde ce que tu peux ajuster');
 put(s,'p',result.diagnostic);
 if(result.criteria.length){const ul=put(s,'ul',undefined,'criteria');
  for(const c of result.criteria)put(ul,'li',(c.ok?'✓ ':'○ ')+c.id.replaceAll('_',' ')+' — '+c.detail);
 }
 put(s,'p','Résultat formatif, jamais une preuve de maîtrise.');s.scrollIntoView({block:'nearest',behavior:'auto'});
}
async function start(){try{const r=await fetch('data/catalogue.json',{cache:'no-store'});if(!r.ok)throw Error('Catalogue indisponible');const data=await r.json();catalog=data.items;server=data.verification==='server';
if(server){const links=document.querySelectorAll('header a');links[1].href='/eleve/?page=cours';links[1].textContent='Bibliothèque';}const query=new URLSearchParams(location.search);const id=query.get('id');const course=query.get('cours');if(id){spec=catalog.find(x=>x.id===id);if(!spec)throw Error('Micro-monde inconnu');E.validateSpec(spec,server);state=E.initial(spec,server);render();}else{root.replaceChildren();put(root,'p','Des mondes pour essayer','eyebrow');put(root,'h1','Mes petits mondes');put(root,'p','Choisis une activité et construis une réponse avec les objets proposés. Les exercices ne donnent aucune note scolaire.');const list=put(root,'div',undefined,'catalogue');for(const item of catalog.filter(x=>!course||x.kristal_id===course)){const a=link(list,item.title,'?id='+encodeURIComponent(item.id));visual(a,item,true);put(a,'p',item.instruction,'muted');}put(root,'p','Les activités sont des prototypes pédagogiques à faire réviser avec des enseignants.','muted');}}catch(e){root.replaceChildren();put(root,'h1','Activité indisponible');put(root,'p',e.message);}}start();
})();
