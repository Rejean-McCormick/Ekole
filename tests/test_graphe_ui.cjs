const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const source=fs.readFileSync(path.join(__dirname,'../site/app.js'),'utf8');
class Element{
 constructor(tag){this.tag=tag;this.children=[];this.listeners={};this.value='';}
 append(n){this.children.push(n);}
 replaceChildren(){this.children=[];}
 setAttribute(k,v){this[k]=v;}
 addEventListener(k,fn){this.listeners[k]=fn;}
}
function setup(){
 const context={document:{createElement:t=>new Element(t),querySelector:()=>null},
 location:{pathname:'/eleve/',hostname:'localhost',search:''},URLSearchParams,URL,console,window:{}};
 const entry=/^main\(\);[ \t]*\r?$/gm;
 assert.equal((source.match(entry)||[]).length,1);
 const graph={format:'ekole.graph-preview/1',noeuds:{
   alpha:{titre:'Première notion',discipline:'Français',publication_eleve:true,etat_publication_eleve:'pilote_legacy'},
   beta:{titre:'Deuxième notion',discipline:'Français',publication_eleve:false,etat_publication_eleve:'retire_local_b2'},
   gamma:{titre:'Géométrie',discipline:'Mathématique',publication_eleve:true,etat_publication_eleve:'publie_local_b2'},
   delta:{titre:'Notion isolée',discipline:'Mathématique',publication_eleve:false,etat_publication_eleve:'en_preparation'}},
  parcours:{a:{titre:'A',cours_ids:['alpha','beta']},b:{titre:'B',cours_ids:['gamma','delta']}},
  relations:[{from:'beta',to:'alpha',type:'requires'},{from:'gamma',to:'alpha',type:'reinforces'},
             {from:'alpha',to:'gamma',type:'recommends_before'}]};
 context.fixture=graph;
 vm.runInNewContext(source.replace(entry,'')+`
   graph=fixture;pack={id:'fixture',parcours:Object.entries(graph.parcours).map(([id,p])=>({id,...p}))};
   paths=new Map(pack.parcours.map(p=>[p.id,p]));
   courses=new Map(Object.entries(graph.noeuds));globalThis.check={renderGraph,graphNeighbors,graphMeaning};
 `,context);
 return {graph,...context.check,root:new Element('main')};
}
function flatten(node){return [node,...node.children.flatMap(flatten)];}

test('Graph filters preserve direction, pathway scope, availability and isolated concepts',()=>{
 const {graph,graphNeighbors,graphMeaning}=setup();
 assert.equal(graphNeighbors(graph,{path:'a'}).edges.length,3,'neighbors in other paths enabled');
 assert.equal(graphNeighbors(graph,{path:'a',cross:false}).edges.length,1);
 assert.equal(graphNeighbors(graph,{focus:'alpha',path:'b',cross:true}).edges.length,2);
 assert.equal(graphNeighbors(graph,{focus:'alpha',released:true}).edges.length,2);
 assert.equal(graphNeighbors(graph,{released:true}).edges.length,2);
 assert.equal(graphNeighbors(graph,{kind:'requires'}).edges.length,1);
 assert.equal(graphNeighbors(graph,{search:'geometrie'}).ids.join(','),'gamma');
 assert.equal(graphNeighbors(graph,{path:'b',search:'isolee'}).ids.join(','),'delta');
 assert.equal(graphMeaning(graph.relations[0],'alpha'),'Notion qui s’appuie sur celle-ci');
 assert.equal(graphMeaning(graph.relations[0],'beta'),'Préalable');
});

test('Map links open matching course and path, show withdrawal, and filter real controls',()=>{
 const {root,renderGraph}=setup();
 renderGraph(root,'alpha','a');
 let nodes=flatten(root);
 assert.ok(nodes.some(n=>n.href==='/eleve/?cours=beta&retour=a&vue=carte'));
 assert.ok(nodes.some(n=>n.href==='/eleve/?cours=gamma&retour=b&vue=carte'));
 assert.ok(nodes.some(n=>n.textContent==='Leçon retirée de la diffusion locale'));
 assert.ok(nodes.some(n=>n.href==='/eleve/?cours=alpha&retour=a'));
 const search=nodes.find(n=>n.type==='search');search.value='geometrie';search.listeners.input();
 nodes=flatten(root);
 assert.ok(!nodes.some(n=>n.href==='/eleve/?cours=beta&retour=a&vue=carte'));
 assert.ok(nodes.some(n=>n.href==='/eleve/?cours=gamma&retour=b&vue=carte'));
});
