/* Editor regression tests with synthetic controls, no HTTP server or external calls. */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const source = fs.readFileSync(path.resolve(__dirname,'../enseignant-app/app.js'),'utf8');
const end = source.indexOf('  bootstrap();');
assert.ok(end > 0);
const ui = source.slice(0,end) + 'globalThis.editor={state,renderStudent};})();';

async function exercise() {
  const elements = [], writes = [];
  function element(tag) {
    const el = {tag,children:[],events:{},
      append(child){this.children.push(child);},
      replaceChildren(){this.children=[];},
      addEventListener(key,fn){(this.events[key]??=[]).push(fn);},
      emit(key){return Promise.all((this.events[key]??[]).map(fn=>fn()));},
      setAttribute(key,value){this[key]=value;}};
    elements.push(el);
    return el;
  }
  const document = {createElement:element,createTextNode:value=>({value})};
  const draft = {id:'a',_revision:'new',modules:[{id:'intro',titre:'Étape',texte:'Texte'}]};
  const fetch = async(url,opts)=>{
    if(opts.method==='POST')writes.push({url,body:JSON.parse(opts.body),headers:opts.headers});
    return {ok:true,json:async()=>opts.method==='POST'?{_revision:'a'.repeat(64)}:draft};
  };
  const ctx = {document,fetch};
  vm.runInNewContext(ui,ctx);
  const {state,renderStudent} = ctx.editor;
  state.course={id:'a'};
  state.cfg={edition:true,csrf:'test',port_public:21150};
  await renderStudent(element('main'));
  return {state,writes,
    check:elements.find(e=>e.type==='checkbox'),
    publish:elements.find(e=>e.textContent==='Publier pour les élèves'),
    title:elements.find(e=>e.className==='b3-title-input'),
    text:elements.find(e=>e.className==='b3-child-source')};
}

test('la validation est annulée dès la modification du titre ou du texte', async()=>{
  const {title,text,check,publish,writes}=await exercise();
  for(const field of [title,text]){
    check.checked=true;
    field.value+='!';
    await field.emit('input');
    assert.equal(check.checked,false);
    await publish.emit('click');
    assert.equal(writes.length,0);
  }
});
test('la révision sauvegardée accompagne la confirmation de publication', async()=>{
  const {check,publish,writes}=await exercise();
  check.checked=true;
  await publish.emit('click');
  assert.deepEqual(writes.map(x=>x.url),['/api/brouillon-eleve/a.json','/api/brouillon-eleve/a/publier']);
  assert.equal(writes[1].body._revision,'a'.repeat(64));
  assert.equal(writes[1].headers['X-Ekole-Reviewed'],'yes');
  assert.equal(check.checked,false);
});
test('changer de cours pendant la sauvegarde annule la mise en ligne', async()=>{
  const {check,publish,writes,state}=await exercise();
  check.checked=true;
  const pending=publish.emit('click');
  state.course={id:'b'};
  await pending;
  assert.deepEqual(writes.map(x=>x.url),['/api/brouillon-eleve/a.json']);
  assert.equal(check.checked,false);
});
