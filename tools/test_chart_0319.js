// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
class Element{constructor(tag,text,cls){this.tagName=tag;this.textContent=text;this.attrs={class:cls};this.children=[]}setAttribute(k,v){this.attrs[k]=v}append(...x){this.children.push(...x)}}
const src=fs.readFileSync(path.join(__dirname,'../static/dashboard.js'),'utf8');
const chart=src.substring(src.indexOf('function drawChart(root)'),src.indexOf('\nfunction ',src.indexOf('function drawChart(root)')+1));
const ctx={data:{archive:[],demo:true,today:'2026-12-19'},chartPeriod:'30',document:{createElementNS:(_,tag)=>new Element(tag)},el:(tag,text,cls)=>new Element(tag,text,cls),num:v=>String(v),datePL:(s,short)=>s.slice(8)+'-'+s.slice(5,7)+(short?'':'-'+s.slice(0,4)),Date,Math,Number,Map,Object};
vm.createContext(ctx);vm.runInContext(chart,ctx);
function all(root,cl){return [...(root.attrs.class===cl?[root]:[]),...root.children.flatMap(x=>all(x,cl))]}
for(const [period,bars,dates] of [['7',7,7],['30',30,15],['90',90,13]]){
 ctx.chartPeriod=period;const e=new Element('root');ctx.drawChart(e);assert.strictEqual(all(e,'chart-bar-wr').length,bars);assert.strictEqual(all(e,'chart-bar-other').length,bars);assert(all(e,'chart-date').length>=dates);assert.strictEqual(all(e,'chart-summary').length,1)
}
ctx.data={demo:false,today:'2026-12-19',archive:[{day:'2026-12-18',wikireview:0,other:25},{day:'2026-12-17',wikireview:null,other:null}]};
ctx.chartPeriod='7';const e=new Element('root');ctx.drawChart(e);assert.strictEqual(all(e,'chart-bar-other').length,1);console.log('Chart test: 7/30/90 days and missing data OK');
