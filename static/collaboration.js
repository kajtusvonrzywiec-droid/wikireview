// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
// Separate optional UI; the core queue and its shortcuts keep their existing behavior.
const personalLater=location.pathname==='/later';
const myReports=location.pathname==='/my-reports';
let focusedArticle=/^[1-9]\d{0,14}$/.test(new URLSearchParams(location.hash.slice(1)).get('focus')||'')?new URLSearchParams(location.hash.slice(1)).get('focus'):'';
const focusedKind=['changes','new','redirect','all'].includes(new URLSearchParams(location.hash.slice(1)).get('scope'))?new URLSearchParams(location.hash.slice(1)).get('scope'):'all';
const presenceTab=Array.from(crypto.getRandomValues(new Uint32Array(4)),x=>x.toString(36)).join('-');
let focusOpened=false;
let presenceSleeping=false,presenceBusy=false,presenceAgain=false,presenceTime=Date.now(),presenceTimer=null,presenceLocal={},presenceReady=false;
function collabPost(payload,name=actor(),keepalive=false){return request('/api/collaboration',{method:'POST',headers:{'Content-Type':'application/json','X-WikiReview-Token':config.token},body:JSON.stringify({actor:name,...payload}),keepalive})}
function profilePref(){return 'presence.'+(config?.server?config.uid:(config?.demo?'demo.':'live.')+actor())}
function collabNav(){
  const n=data?.later_count; $('later-count').textContent=Number.isInteger(n)?' ('+n+')':'';
  if(focusedArticle){$('focus-back').href='/#'+new URLSearchParams(config.server?{}:{actor:actor()});}
}
function collabActorChanged(old){
  if(config&&old&&presenceReady)collabPost({action:'presence',tab:presenceTab,active:null,visible:[]},old,true).catch(()=>{});
  presenceLocal={};$('share-presence').checked=canReview()&&pref(profilePref(),'0')==='1';$('share-presence').disabled=!canReview();$('expertise-button').hidden=!canReview();
  presenceTime=Date.now();schedulePresence();
}
function collabInit(){
  $('share-presence').checked=canReview()&&pref(profilePref(),'0')==='1';
  $('share-presence').disabled=!canReview();$('expertise-button').hidden=!canReview();
  $('share-presence').onchange=()=>{setPref(profilePref(),$('share-presence').checked?'1':'0');presenceTime=Date.now();schedulePresence()};
  $('auto-structure').checked=pref('auto-structure','1')==='1';$('auto-structure').onchange=()=>{setPref('auto-structure',$('auto-structure').checked?'1':'0');const p=cardFor(expandedKey)?.querySelector('.structure-panel');if($('auto-structure').checked)p?.start();else p?.cancel()};
  $('expertise-button').onclick=expertiseDialog;
  if(personalLater){
    document.body.classList.add('personal-later');$('later-link').setAttribute('aria-current','page');
    $('main-title').textContent='Do sprawdzenia później';$('main-intro').textContent='Twoja prywatna kolejka. Zapisanie artykułu nie jest pominięciem ani zgłoszeniem problemu.';
    $('later-bar').hidden=false;const controls=$('later-bar').firstElementChild;const limitField=form.elements.limit;limitField.setAttribute('form','filters');controls.insertBefore(limitField.parentElement,$('later-refresh'));controls.insertBefore($('sort').parentElement,$('later-refresh'));limitField.onchange=()=>{serverPage=1;currentKey=null;expandedKey=null;load(false,false,{page:1,anchor:null})};$('later-refresh').onclick=()=>load(true);
  }
  if(focusedArticle){document.body.classList.add('focused-article');$('focus-bar').hidden=false;const lim=form.elements.limit;lim.value='all';$('main-intro').textContent='Wybrany artykuł w aktualnej kolejce WikiReview.'}
  if(myReports){
    document.body.classList.add('own-reports-page');$('reports-link').setAttribute('aria-current','page');$('main-title').textContent='Moje zgłoszenia';$('main-intro').textContent='Twoje problemy, wysłane aktywne prośby o pomoc i przypisane Tobie zgłoszenia EK/DNU.';
    $('own-reports').hidden=false;return;
  }
  presenceReady=true;presenceTime=Date.now();
  for(const event of ['pointerdown','keydown','scroll','touchstart'])document.addEventListener(event,()=>{const wasIdle=Date.now()-presenceTime>180000;presenceTime=Date.now();if(wasIdle){presenceSleeping=false;schedulePresence()}},{passive:true});
  document.addEventListener('visibilitychange',()=>{if(document.hidden)releasePresence();else{presenceSleeping=false;presenceTime=Date.now();schedulePresence()}});
  window.addEventListener('pagehide',releasePresence);
  setInterval(()=>{if(!document.hidden&&Date.now()-presenceTime<=180000)schedulePresence();else if(!document.hidden&&!presenceSleeping){presenceSleeping=true;releasePresence();clearPresenceBadges()}},30000);
}
function releasePresence(){
  if(!config||!presenceReady)return;
  collabPost({action:'presence',tab:presenceTab,active:null,visible:[]},actor(),true).catch(()=>{});
}
function clearPresenceBadges(){presenceLocal={};drawPresence()}
function drawPresence(){
  for(const card of document.querySelectorAll('#pages .article')){
    const key=card.dataset.key.split(':');const people=presenceLocal[key[0]]||[];const badge=card.querySelector('.presence-mark');if(!badge)continue;
    const names=people.map(p=>p.name+(String(p.rev)!==key[1]||String(p.stable)!==key[2]?' (inna wersja)':''));
    badge.textContent=people.length?'Sprawdza: '+names[0]+(names.length>1?' +'+(names.length-1):''):'';
    badge.title=names.join(', ');badge.hidden=!names.length;
  }
}
function schedulePresence(){
  if(!presenceReady||myReports||document.hidden)return;
  clearTimeout(presenceTimer);presenceTimer=setTimeout(tickPresence,120);
}
async function tickPresence(){
  if(!presenceReady||document.hidden||!data||myReports)return;
  if(presenceBusy){presenceAgain=true;return}
  const cards=[...document.querySelectorAll('#pages .article')].slice(0,40);
  if(!cards.length&&!expandedKey){releasePresence();clearPresenceBadges();return;}
  if(Date.now()-presenceTime>180000){releasePresence();clearPresenceBadges();return}
  const name=actor();const active=canReview()&&$('share-presence').checked&&expandedKey&&cardFor(expandedKey)?expandedKey.split(':').map(Number):null;
  presenceBusy=true;
  try {const response=await collabPost({action:'presence',tab:presenceTab,active,visible:cards.map(c=>Number(c.dataset.key.split(':')[0]))},name);if(name!==actor()||document.hidden){collabPost({action:'presence',tab:presenceTab,active:null,visible:[]},name,true).catch(()=>{});return;}presenceLocal=response.checking||{};drawPresence()}
  catch{clearPresenceBadges()} // No failure of presence should interrupt reviewing.
  finally{presenceBusy=false;if(presenceAgain){presenceAgain=false;schedulePresence()}}
}
function collabExpanded(key){
  presenceTime=Date.now();
  for(const p of document.querySelectorAll('.structure-panel')){if(p.closest('.article')?.dataset.key===key)p.start?.();else p.cancel?.()}
  schedulePresence();
}
function collabRender(){
  collabNav();if(focusedArticle&&!focusOpened&&data?.pages.length){focusOpened=true;focusArticle(pageKey(data.pages[0]));}drawPresence();schedulePresence();
  if(!personalLater||authorScope)return;
  $('later-total').textContent='Zapisane strony: '+(data.later_count??'–');
  const box=$('later-missing');box.replaceChildren();box.hidden=!data.later_missing?.length;
  if(box.hidden)return;
  box.append(el('p','Poza pobraną kolejką (mogły zostać przejrzane, przeniesione lub znajdować się poza próbką). Nie oznacza to automatycznie usunięcia.','small muted'));
  for(const p of data.later_missing){const row=el('div',null,'help-request-line');row.append(el('span','Strona nr '+p.pageid+' · zapisana '+datePL(p.created),'small'));if(!data.demo)row.append(link('Otwórz w Wikipedii ↗','https://pl.wikipedia.org/wiki/Specjalna:Przekieruj/page/'+p.pageid));row.append(button('Usuń z kolejki',async()=>{try{await collabPost({action:'later',pageid:p.pageid,enabled:false});await load(false,true)}catch(e){msg(e.message,true)}}));box.append(row)}
}
function laterButton(p){
  let saved=!!p.saved_later;const b=button(saved?'Zapisano na później ✓ (E)':'Na później (E)',async()=>{
    if(busy||b.disabled)return;b.disabled=true;
    try{const r=await collabPost({action:'later',pageid:p.pageid,rev:p.rev,stable:p.stable,enabled:!saved});saved=r.saved;p.saved_later=saved;const mark=b.closest('.article')?.querySelector('.later-mark');if(mark)mark.textContent=saved?'Na później':'';b.textContent=saved?'Zapisano na później ✓ (E)':'Na później (E)';b.setAttribute('aria-pressed',String(saved));if(data){data.later_count=r.count;collabNav()}if(personalLater&&!saved)await load(false,true);else msg(saved?'Dodano do prywatnej kolejki na później.':'Usunięto z kolejki na później.')}
    catch(e){msg(e.message,true)}finally{b.disabled=false}
  },'later-action');
  b.dataset.act='later';b.setAttribute('aria-pressed',String(saved));b.title=saved?'Kliknij, aby usunąć z prywatnej kolejki':'Zapisz w prywatnej kolejce bez pomijania';return b;
}
async function expertiseDialog(){
  if(!canReview()||busy)return;
  const dialog=el('dialog',null,'wr-dialog expertise-dialog');dialog.setAttribute('aria-label','Moje specjalizacje');
  dialog.append(el('strong','Moje specjalizacje'),el('p','Wybierz dowolne kategorie Wikipedii. Wybrana kategoria obejmuje także jej podkategorie. Zmiany zapisują się od razu.','small muted'));
  const broad=el('details');broad.append(el('summary','Ogólne obszary zainteresowań'));const general=el('div',null,'expertise-grid');broad.append(general);
  const selectedDetails=el('details');const selectedSummary=el('summary','Wybrane kategorie');const selectedBox=el('div',null,'expertise-list');selectedDetails.append(selectedSummary,selectedBox);
  const search=el('input');search.type='search';search.placeholder='Szukaj kategorii po nazwie';search.setAttribute('aria-label','Szukaj kategorii Wikipedii');
  const controls=el('div',null,'actions'),locationText=el('p','','small muted'),results=el('div',null,'expertise-list'),status=el('p','Wczytywanie…','small muted');
  const actions=el('div',null,'actions');actions.append(button('Zamknij',()=>dialog.close(),'primary'));
  dialog.append(broad,selectedDetails,controls,locationText,results,status,actions);
  let picked=new Set(),topics=new Set(),selectedLoading=false,searchSeq=0;
  const displayName=title=>title.replace(/^Kategoria:/,'');
  const roots=['Historia','Geografia','Kultura','Sztuka','Nauka','Technika','Sport','Społeczeństwo','Gospodarka','Polityka','Religia','Filozofia','Medycyna','Biologia','Transport','Literatura','Muzyka','Film','Edukacja','Prawo','Informatyka'];
  function drawSelected(){
    selectedSummary.textContent='Wybrane kategorie ('+picked.size+')';selectedBox.replaceChildren();
    if(!picked.size){selectedBox.append(el('p','Brak wybranych kategorii.','small muted'));return}
    for(const title of [...picked].sort((a,b)=>a.localeCompare(b,'pl'))){const line=el('div',null,'expertise-row');line.append(el('span',displayName(title)),button('Usuń',async()=>{if(!selectedLoading)await changeCategory(title,false)}));selectedBox.append(line)}
  }
  async function changeCategory(title,enabled){
    if(selectedLoading)return;selectedLoading=true;status.textContent='Zapisywanie…';
    try{await collabPost({action:'expertise_category',category:title,enabled});if(enabled)picked.add(title);else picked.delete(title);status.textContent='Zapisano.'}
    catch(e){status.textContent=e.message}
    finally{selectedLoading=false;if(dialog.open){drawSelected();for(const box of results.querySelectorAll('input[data-category]'))box.checked=picked.has(box.dataset.category)}}
  }
  function showCategory(container,title,ancestors=new Set()){
    const item=el('div'),row=el('div',null,'expertise-row'),label=el('label',null,'check'),checkbox=el('input');checkbox.type='checkbox';checkbox.dataset.category=title;checkbox.checked=picked.has(title);checkbox.title='Obejmuje również podkategorie';
    checkbox.onchange=async()=>{if(selectedLoading){checkbox.checked=picked.has(title);return}checkbox.disabled=true;await changeCategory(title,checkbox.checked);checkbox.checked=picked.has(title);checkbox.disabled=false};
    const children=el('div',null,'category-branch');children.hidden=true;let loaded=false;
    const branch=button('Rozwiń ›',()=>{children.hidden=!children.hidden;branch.textContent=children.hidden?'Rozwiń ›':'Zwiń ▾';branch.setAttribute('aria-expanded',String(!children.hidden));if(!children.hidden&&!loaded){loaded=true;loadBranch(children,title,'',new Set([...ancestors,title]))}});
    branch.setAttribute('aria-expanded','false');if(ancestors.has(title)){branch.disabled=true;branch.textContent='Już wyżej w drzewie'}
    label.append(checkbox,document.createTextNode(displayName(title)));row.append(label,branch);item.append(row,children);container.append(item)
  }
  async function loadBranch(container,parent,prefix,ancestors=new Set(),cursor='',ticket=null){
    if(!dialog.open)return;const waiting=el('p','Pobieranie kategorii…','small muted');container.append(waiting);
    try{
      const x=await request('/api/expertise-categories?'+new URLSearchParams({prefix,parent,cursor,search:prefix?'1':'0',actor:actor()}));
      if(!dialog.open||ticket!==null&&ticket!==searchSeq||!container.isConnected)return;
      waiting.remove();for(const title of x.categories)showCategory(container,title,ancestors);
      if(!x.categories.length&&!cursor)container.append(el('p','Brak kategorii.','small muted'));
      if(x.next){const more=button('Pokaż więcej',()=>{more.remove();loadBranch(container,parent,prefix,ancestors,x.next,ticket)});container.append(more)}
    }catch(e){waiting.remove();if(container.isConnected)container.append(el('p',e.message,'small muted'),button('Ponów',e=>{e.currentTarget.remove();loadBranch(container,parent,prefix,ancestors,cursor,ticket)}))}
  }
  function tree(){searchSeq++;results.replaceChildren();locationText.textContent='Główne obszary tematyczne';for(const title of roots)showCategory(results,'Kategoria:'+title)}
  const find=button('Szukaj',()=>{const prefix=search.value.trim().replace(/^Kategoria:/i,'');if(!prefix){tree();return}const ticket=++searchSeq;results.replaceChildren();locationText.textContent='Wyniki wyszukiwania: '+prefix;loadBranch(results,'',prefix,new Set(),'',ticket)});
  controls.append(search,find,button('Drzewo kategorii',()=>{search.value='';tree()}));search.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();find.click()}});
  dialog.addEventListener('close',()=>dialog.remove(),{once:true});document.body.append(dialog);dialog.showModal();
  try{
    const x=await request('/api/expertise?'+new URLSearchParams({actor:actor()}));if(!dialog.open)return;picked=new Set(x.categories||[]);topics=new Set(x.topics);drawSelected();
    for(const [id,title] of Object.entries(x.catalog)){
      const c=el('input');c.type='checkbox';c.checked=topics.has(id);const l=el('label',null,'check');l.append(c,document.createTextNode(title));
      c.onchange=async()=>{if(selectedLoading){c.checked=topics.has(id);return}selectedLoading=true;const next=new Set(topics);if(c.checked)next.add(id);else next.delete(id);c.disabled=true;try{await collabPost({action:'expertise',topics:[...next]});topics=next;status.textContent='Zapisano.'}catch(e){status.textContent=e.message;c.checked=topics.has(id)}finally{selectedLoading=false;c.disabled=false}};general.append(l);
    }
    tree()
  }catch(e){status.textContent=e.message}
}
const structuralLabels={references:'Przypisy',links:'Linki wewnętrzne',categories:'Kategorie',urls:'Adresy URL',templates:'Wywołania szablonów',infoboxes:'Infoboksy',headings:'Nagłówki',numbers:'Liczby',issue_templates:'Wybrane szablony problemów',prose:'Wiersze tekstu'};
function structurePanel(p){
  const panel=el('div',null,'structure-panel');const line=el('div',null,'similarity-line small');panel.append(line);
  let timer=null,running=false,done=false;
  const idle=()=>{line.replaceChildren(el('span','Analiza zmian: nie wykonano','muted'));if(!$('auto-structure').checked)line.append(button('Analizuj',()=>panel.start(true),'similarity-details'))};
  idle();
  function details(x){const d=el('dialog',null,'wr-dialog');d.setAttribute('aria-label','Charakter zmian');d.append(el('strong','Charakter zmian'),el('p','Porównano wikikod wersji '+p.stable+' i '+p.rev+'. Wyniki reguł pomocniczych, bez SI; nie są oceną poprawności artykułu.','small muted'));const table=el('table',null,'structure-table');const tr=el('tr');for(const t of ['Element','Dodano','Usunięto'])tr.append(el('th',t));table.append(tr);for(const [key,title] of Object.entries(structuralLabels)){const r=el('tr');const v=x.changes[key];r.append(el('td',title),el('td',String(v.added)),el('td',String(v.removed)));table.append(r)}d.append(table,el('p','Zmiana rozmiaru wikikodu: '+(x.net_bytes>0?'+':'')+x.net_bytes+' B.','small muted'),el('p','Nowe lub zmienione wiersze przypominające akapity bez znacznika ref w danym wierszu: '+x.new_prose_without_ref+'. Nie oznacza to braku źródła – przypis może znajdować się w innym miejscu. Zmieniony element zwykle liczymy jako usunięty i dodany. Szablony i znaczniki złożone mogą być niedokładnie rozpoznane.','small muted'),button('Zamknij',()=>d.close()));d.addEventListener('close',()=>d.remove(),{once:true});document.body.append(d);d.showModal()}
  panel.cancel=()=>{clearTimeout(timer);timer=null;if(!done&&!running)idle()};
  panel.start=(force=false)=>{if(running||done&&!force)return;if(!force&&!$('auto-structure').checked){idle();return}clearTimeout(timer);timer=setTimeout(async()=>{
    if(!panel.isConnected||expandedKey!==pageKey(p)||document.hidden)return;
    if(!force&&!$('auto-structure').checked){idle();return}
    if(panel.closest('.article')?.querySelector('.comparison')?.isLoading?.()){panel.start(force);return}
    running=true;line.replaceChildren(el('span','Analiza zmian…','muted'));
    try{const x=await request('/api/structure?'+new URLSearchParams({pageid:p.pageid,rev:p.rev,stable:p.stable}));
      if(!panel.isConnected||expandedKey!==pageKey(p)){idle();return}
      if(x.status!=='complete'){line.replaceChildren(el('span',x.status==='busy'?'Analiza zajęta':x.reason==='markup'?'Analiza niepełna – wikikod':'Analiza niepełna – duży zakres','muted'),button(x.changes?'Szczegóły':'Ponów',()=>x.changes?details(x):panel.start(true),'similarity-details'));return}
      const signals=[];for(const k of ['references','categories','urls','links','issue_templates','numbers','infoboxes','templates','headings','prose']){const v=x.changes[k];if(v.added||v.removed)signals.push(structuralLabels[k]+' '+[v.added?'+'+v.added:'',v.removed?'−'+v.removed:''].filter(Boolean).join('/'))}
      line.replaceChildren(el('span',signals.length?signals.slice(0,2).join(' · '):x.identical?'Wikikod identyczny':x.same_plain?'Tekst po uproszczeniu bez zmian':'Brak zmian w liczonych elementach','structure-result'),button('Szczegóły'+(signals.length>2?' (+'+(signals.length-2)+')':''),()=>details(x),'similarity-details'));done=true;
    }catch{if(panel.isConnected)line.replaceChildren(el('span','Analiza zmian niedostępna','muted'),button('Ponów',()=>panel.start(true),'similarity-details'))}finally{running=false}
  },650)};
  return panel;
}
let ownTab='reports',ownStatus='all',ownPage=1,ownSerial=0;
function ownFocus(row){
  const params=new URLSearchParams({focus:String(row.pageid),scope:row.kind||'all'});if(!config.server){params.set('actor',actor());params.set('limit','all')}return '/#'+params;
}
async function loadOwnReports(page=1){
  ownPage=page;const ticket=++ownSerial;const root=$('own-reports');root.replaceChildren();
  const tabs=el('div',null,'actions own-tabs');for(const [id,title] of [['reports','Problemy'],['sent','Wysłane prośby'],['triage','EK / DNU']]){const b=button(title,()=>{ownTab=id;loadOwnReports(1)});b.classList.toggle('primary',ownTab===id);b.setAttribute('aria-pressed',String(ownTab===id));tabs.append(b)}
  if(ownTab==='reports'){const select=el('select');select.setAttribute('aria-label','Stan zgłoszeń');for(const [id,title] of [['all','Wszystkie'],['open','Aktywne'],['resolved','Rozwiązane'],['withdrawn','Wycofane'],['obsolete','Nieaktualne']]){const opt=el('option',title);opt.value=id;select.append(opt)}select.value=ownStatus;select.onchange=()=>{ownStatus=select.value;loadOwnReports(1)};tabs.append(select)}
  if(canReview())tabs.append(button('Moje specjalizacje',expertiseDialog));tabs.append(button('Odśwież',()=>loadOwnReports(ownPage)));root.append(tabs);
  const status=el('p','Pobieranie…','small muted'),list=el('div',null,'own-list');root.append(status,list);
  try{
    const x=await request('/api/my-reports?'+new URLSearchParams({actor:actor(),tab:ownTab,status:ownStatus,page:String(page)}));
    if(ticket!==ownSerial)return;
    status.textContent='Liczba pozycji: '+x.total+(ownTab==='triage'?' · tylko zgłoszenia zapisane z przypisaniem konta od 0.3.18.':ownTab==='sent'?' · tylko aktywne prośby.':'');
    if(!x.items.length&&page>1&&x.total){loadOwnReports(Math.max(1,Math.ceil(x.total/x.page_size)));return}
    const states={open:'Aktywne',resolved:'Rozwiązane / zamknięte',withdrawn:'Wycofane',obsolete:'Nieaktualne',pending:'Oczekujące',deleted:'Usunięto',left:'Pozostawiono',untagged:'Zdjęto EK',draft:'Przeniesiono do brudnopisu',dnu:'Przekazano do DNU',other:'Inne rozstrzygnięcie',unknown:'Nieustalone'};
    for(const r of x.items){const row=el('div',null,'own-row');const a=el('a',r.title||'Strona nr '+r.pageid);a.href=ownFocus(r);const meta=el('span',ownTab==='reports'?(config.reasons[r.reason]||r.reason)+' · '+(states[r.status]||r.status)+' · Potwierdzenia: '+r.confirmations+' · Komentarze: '+r.comments:ownTab==='sent'?(config.reasons[r.reason]||r.reason)+' · do: '+r.recipient:r.action.toUpperCase()+' · '+(states[r.outcome]||'Nieustalone'),'small');row.append(a,meta,el('span',datePL(r.created),'small muted'));
      if(ownTab==='reports'&&r.status!=='withdrawn'){if(r.last_actor)row.append(el('span','Ostatnia reakcja: '+r.last_actor,'small muted'));row.append(history({...r,events:null}))}
      if(ownTab==='sent'&&canReview())row.append(button('Cofnij prośbę',async()=>{try{await request(config.server?'/api/help-action':'/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-WikiReview-Token':config.token},body:JSON.stringify({actor:actor(),action:'help_cancel',id:r.id,recipient:r.recipient_id})});loadOwnReports(page)}catch(e){msg(e.message,true)}}));
      if(!config.demo)row.append(link('Wikipedia ↗',r.stable?'https://pl.wikipedia.org/w/index.php?oldid='+r.stable+'&diff='+r.rev:'https://pl.wikipedia.org/wiki/Specjalna:Przekieruj/page/'+r.pageid));list.append(row);}
    if(!x.items.length)list.append(el('p','Brak pozycji.','muted'));
    if(x.total>x.page_size){const bar=el('div',null,'actions');const prev=button('Poprzednia',()=>loadOwnReports(page-1));prev.disabled=page<=1;const next=button('Następna',()=>loadOwnReports(page+1));next.disabled=page*x.page_size>=x.total;bar.append(prev,el('span',page+' / '+Math.ceil(x.total/x.page_size),'small'),next);root.append(bar)}
  }catch(e){if(ticket===ownSerial)status.textContent=e.message}
}
