// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
// Versioned Base64URL, with DEFLATE when it actually shortens the payload.
const WRShare=(()=>{
 const defaults={depth:'0',min_age:'0',min_skips:'0'};
 const keys=['search','category','exclude','depth','reason','min_age','size','min_skips','status','tags','quality','history','similarity','new_history'];
 const limit=100000;
 function base64(bytes){let s='';for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(s).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')}
 async function transform(bytes,stream){const reader=new Blob([bytes]).stream().pipeThrough(stream).getReader();let size=0;const chunks=[];try{for(;;){const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>limit)throw Error('Kod jest za duży.');chunks.push(value)}}finally{await reader.cancel().catch(()=>{})}const result=new Uint8Array(size);let pos=0;for(const c of chunks){result.set(c,pos);pos+=c.length}return result}
 async function encode(items){const queues=items.map(q=>({name:q.name,settings:Object.fromEntries(keys.filter(k=>String(q.settings[k]??defaults[k]??'')!==String(defaults[k]??'')).map(k=>[k,q.settings[k]]))}));const raw=new TextEncoder().encode(JSON.stringify({version:1,queues}));if(raw.length>limit)throw Error('Kod jest za duży.');let result='WR1J:'+base64(raw);if(typeof CompressionStream!=='undefined'){const z='WR1Z:'+base64(await transform(raw,new CompressionStream('deflate')));if(z.length<result.length)result=z}return result}
 async function decode(input){const s=input.replace(/\s/g,'');if(s.length>140000||!/^WR1[ZJ]:[A-Za-z0-9_-]+$/.test(s))throw Error('Nieprawidłowy kod WikiReview.');const bytes=Uint8Array.from(atob(s.slice(5).replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));let raw=bytes;if(s.startsWith('WR1Z:')){if(typeof DecompressionStream==='undefined')throw Error('Ta przeglądarka nie obsługuje kompresji. Użyj nowszej przeglądarki.');raw=await transform(bytes,new DecompressionStream('deflate'))}if(raw.length>limit)throw Error('Kod jest za duży.');return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw))}
 return {encode,decode};
})();
