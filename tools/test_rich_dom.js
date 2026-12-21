// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),assert=require('node:assert/strict');
class Node {
  constructor(tag,text=''){this.tag=tag;this.text=text;this.children=[];this.attrs={};this.classes=new Set();this.classList={add:(x)=>this.classes.add(x)}}
  append(...nodes){this.children.push(...nodes)}
  prepend(...nodes){this.children.unshift(...nodes)}
  setAttribute(k,v){this.attrs[k]=v}
}
const document={createTextNode:t=>new Node('#text',t),createDocumentFragment:()=>new Node('#fragment')};
const el=(tag,text,cls)=>{let n=new Node(tag,text);for(const c of (cls||'').split(' '))if(c)n.classes.add(c);return n};
const source=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');
const code=source.slice(source.indexOf('const richTags='),source.indexOf('function articleComparison(p)'));
const context={document,el,URL};vm.createContext(context);
vm.runInContext(code+'\nthis.richNode=richNode;this.richComparison=richComparison;',context);
const {richNode,richComparison}=context;
function flatten(n){return [n,...n.children.flatMap(flatten)]}
const value=(tag,children=[],attrs={})=>({tag,attrs,children});
const cell=value('td',[{parts:[{text:'Nowy',changed:true}]}],{colspan:2});
const table=value('table',[value('tbody',[value('tr',[cell])])],{kinds:['infobox','evil']});
const img=value('img',[],{src:'https://upload.wikimedia.org/wikipedia/commons/thumb/a/a1/a.jpg',alt:'Grafika',width:200});
const rendered=richNode(table,'new');
assert.equal(rendered.tag,'table');
assert.ok(rendered.classes.has('rich-kind-infobox'));assert.ok(!rendered.classes.has('rich-kind-evil'));
assert.equal(flatten(rendered).find(x=>x.tag==='td').attrs.colspan,'2');
assert.ok(flatten(rendered).some(x=>x.classes.has('rich-change-new')));
assert.equal(richNode(img,'new').src,img.attrs.src);
assert.equal(richNode(img,'new').loading,'lazy');
for(const src of ['javascript:evil()','https://upload.wikimedia.org.evil.example/wikipedia/a','https://evil@example.org/wikipedia/a','http://upload.wikimedia.org/wikipedia/a','https://upload.wikimedia.org/private/a']){
  assert.equal(richNode(value('img',[],{src}),'new').tag,'span');
}
assert.equal(richNode(value('script',['evil()']),'old').tag,'#text');
const link=richNode(value('a',['etykieta'],{target:'javascript:evil()'}),'old');
assert.equal(link.tag,'span');assert.equal(link.href,undefined);
const blocks=[{old:table,new:table,changed:false},{old:null,new:img,changed:true}];
const cols=richComparison(blocks,'columns',1,2);
assert.equal(cols.children.length,2);assert.equal(flatten(cols).filter(n=>n.tag==='img').length,1);
assert.equal(richComparison(blocks,'full',1,2).children.length,6);
assert.ok(flatten(richComparison(blocks,'fragments',1,2)).some(n=>n.classes.has('rich-fragment-new')));
assert.ok(flatten(richComparison([blocks[0]],'fragments',1,2)).some(n=>n.classes.has('notice')));
console.log('OK: DOM – tabela, oznaczanie zmian, bezpieczne elementy i adresy obrazów, wszystkie tryby.');
const articleLink=richNode(value('a',['Kraków'],{href:'https://pl.wikipedia.org/wiki/Krak%C3%B3w'}),'new');
assert.equal(articleLink.tag,'a');assert.equal(articleLink.target,'_blank');assert.equal(articleLink.rel,'noopener noreferrer');
for(const href of ['javascript:evil()','https://pl.wikipedia.org.evil.example/wiki/A','https://pl.wikipedia.org/wiki/Special:Logout','https://pl.wikipedia.org/wiki/A?action=edit','https://pl.wikipedia.org@evil.example/wiki/A']){
  assert.equal(richNode(value('a',['link'],{href}),'new').tag,'span');
}
context.pref=(key,d)=>d;
assert.equal(vm.runInContext("preferredScope('visual')",context),'columns');
assert.equal(vm.runInContext("preferredScope('code')",context),'fragments');
console.log('OK: bezpieczne linki w nowej karcie i domyślny zakres widoku.');
