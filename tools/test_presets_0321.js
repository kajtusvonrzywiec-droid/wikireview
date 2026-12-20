// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const src=fs.readFileSync(path.join(__dirname,'../static/app.js'),'utf8');
const labels=JSON.parse(fs.readFileSync(path.join(__dirname,'../third_party/move_to_sandbox_labels.json'),'utf8')).entries;
const definition=src.substring(src.indexOf('const draftTips='),src.indexOf('function draftDecisionButton'));
const context={labels};
vm.createContext(context);
const rendered=vm.runInContext(definition+'\ndraftQuickOptions(labels);',context);
const result=JSON.parse(JSON.stringify(rendered));
assert.deepStrictEqual(result.map(([id,label])=>[id,label]),labels);
assert.strictEqual(result.length,10);
assert(result.every(([id,label,tip])=>typeof tip==='string'&&tip.length>0));
console.log('Draft form data: ordered labels and all ten instructions OK');
