const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs'), path = require('node:path'), vm = require('node:vm');
const src=fs.readFileSync(path.join(__dirname,'../enseignant-app/pilotage.js'),'utf8');
function setup(){
  const win={};vm.runInNewContext(src,{window:win});
  const root={children:[]};
  const make=(parent,tag,cls,text)=>{const node={tag,cls,text,children:[]};parent.children.push(node);return node};
  const nav=[], calls=[];
  const button=(parent,label,fn)=>{const node=make(parent,'button','',label);node.fn=fn;return node};
  const flatten=node=>[node,...node.children.flatMap(flatten)];
  return {root,make,button,nav,calls,flatten,fn:win.EkolePilotage};
}
test('pilotage agrège les données des propriétaires et ouvre leurs vues sans écrire',async()=>{
  const s=setup();
  const inputs={
    '/api/lecons-locales.json':[{courses:[{seeded:true,draft:true,reviewed:true,published:false},{seeded:true}]}],
    '/api/banques-locales.json':[{reviewed:1,items:5}],
    '/api/univers.json':{choices:[],themes:[{id:'a'}]},
    '/api/activites-locales/couverture.json':[{lecon_eleve:true,activites:['x'],variantes:[],micro_mondes:[]}],
    '/api/activites-locales/scenarios.json':[{id:'s'}],
  };
  await s.fn(s.root,{...s,cfg:{edition:true,lecons_locales:true,banques_questions:true,univers:true,banque_scenarios:true},pack:{nom:'Test',cours:[{}]},navigate:x=>s.nav.push(x),isCurrent:()=>true,json:async(...args)=>{s.calls.push(args);return inputs[args[0]]}});
  const nodes=s.flatten(s.root);
  assert.ok(nodes.some(x=>x.text?.includes('2 / 2 préremplies')));
  assert.ok(nodes.some(x=>x.text?.includes('0 / 1 univers ouverts')));
  assert.ok(nodes.some(x=>x.text?.includes('1 / 5 questions revues')));
  assert.ok(s.calls.every(a=>a.length===1));
  nodes.find(x=>x.text==='Préparer et relire les leçons').fn();
  assert.deepEqual(s.nav,['lessons']);
});
test('catalogue absent: pas de faux zéro ni appel à une API désactivée',async()=>{
  const s=setup();
  await s.fn(s.root,{...s,cfg:{edition:false},pack:{cours:[]},navigate:()=>{},isCurrent:()=>true,json:async()=>{throw Error('appel non permis')}});
  const nodes=s.flatten(s.root);
  assert.ok(nodes.some(x=>x.text?.includes('Profil minimal')));
  assert.ok(nodes.some(x=>x.text?.includes('Univers non activés')));
  assert.equal(nodes.some(x=>x.text==='Configurer les univers'),false);
});
test('une réponse tardive ne remplace pas la vue active',async()=>{
  const s=setup();await s.fn(s.root,{...s,cfg:{univers:true},pack:{cours:[]},navigate:()=>{},isCurrent:()=>false,json:async()=>({choices:[],themes:[]})});
  assert.equal(s.flatten(s.root).some(x=>x.text==='Univers de la classe'),false);
});
