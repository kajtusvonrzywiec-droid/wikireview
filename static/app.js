// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
const $=id=>document.getElementById(id);const personalHelp=location.pathname==='/my-help';const newQueue=location.pathname==='/new';let newKind=new URLSearchParams(location.hash.slice(1)).get('kind')==='redirect'?'redirect':'new';let config, data, busy=false;let serverPage=1,sortSeed=String(Math.random()),nextAnchor=null;const form=$('filters');const labels={report:'zgłoszono problem',confirm:'potwierdzono – nie potrafię rozwiązać',confirm_general:'potwierdzono problem',confirm_unable:'potwierdzono – nie potrafię rozwiązać',unconfirm:'cofnięto potwierdzenie',withdraw:'wycofano zgłoszenie',resolve:'oznaczono jako rozwiązane',note:'komentarz',reopen:'ponownie zgłoszono',obsolete:'oznaczono jako nieaktualne'};
function el(tag,text,cls){const node=document.createElement(tag);if(text!=null)node.textContent=text;if(cls)node.className=cls;return node}
const problemKeys={missing_sources:'A',expert_needed:'S',gen_si:'D',inconsistency:'F',technical:'G',language:'Z',neutrality:'X',second_opinion:'C',other:'V'};
const revertKeys={vandalism:'A',spam:'S',error:'D',no_sources:'F',unreliable_sources:'G',gen_si:'Z',inconsistency:'X',neutrality:'C',experiment:'V',other:'B'};
function keyButton(text,key,fn,cls){const b=button(key?`${text} (${key})`:text,fn,cls);if(key){b.dataset.shortcut=key.toLowerCase();}return b}
function button(text,fn,cls){const b=el('button',text,cls);b.type='button';b.onclick=fn;return b}
function link(text,url){const a=el('a',text);a.href=url;a.target='_blank';a.rel='noopener';return a}
function msg(text,error=false){
  if(newQueue && text?.includes('--include-new')){
    const box=el('div','Lista nowych stron nie jest jeszcze dostępna. ','notice');
    const back=el('a','Przejdź do zmian');back.href='/';box.append(back);
    $('message').replaceChildren(box);return;
  }
$('message').replaceChildren();if(text)$('message').append(el('div',text,'notice'+(error?' error':'')))}
async function request(url,opts){const res=await fetch(url,opts);const json=await res.json();if(!res.ok)throw Error(json.error||'Błąd połączenia');return json}
function datePL(v,short=false){const m=String(v??'').match(/^(\d{4})-(\d{2})-(\d{2})/);return m?`${m[3]}-${m[2]}${short?'':'-'+m[1]}`:'–'}
function stampPL(v){if(v==null)return '–';const d=new Date(v);if(!Number.isFinite(d.getTime()))return '–';const parts=new Intl.DateTimeFormat('pl-PL',{timeZone:'Europe/Warsaw',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(d);const o=Object.fromEntries(parts.map(p=>[p.type,p.value]));return `${o.day}-${o.month}-${o.year}, ${o.hour}:${o.minute}:${o.second}`}
function canReview(){return config?.server?config.can_review===true:actor()!=='Wikipedysta (bez uprawnień)'}
function actor(){return $('actor').value}
async function load(refresh=false,keep=false,options={}){if(busy)return;cancelPrefetch();busy=true;lockPresetSelection(true);$('actor').disabled=true;if(!keep)msg(config?.server?'Odczyt wspólnej kolejki…':refresh?'Odświeżanie kolejki Wikipedii…':'Pobieranie kolejki… Postęp w CMD.');try{let q=new URLSearchParams(new FormData(form));q.set('actor',actor());if(newQueue)q.set('queue',newKind);else if(helpQueue||personalHelp)q.set('queue','all');if(personalHelp)q.set('include_new','1');if(personalLater&&!authorScope){q.set('my_later','1');q.set('queue','all');for(const k of presetFields)q.delete(k)}if(focusedArticle&&!authorScope){q.set('focus_id',focusedArticle);q.set('queue',focusedKind);for(const k of presetFields)q.delete(k)}if(personalHelp&&!authorScope){q.set('my_help','1');for(const k of presetFields)q.delete(k)}if(!config?.demo){q.set('page',String(options.page??serverPage));q.set('sort',$('sort').value);q.set('seed',sortSeed);if(!config.server)q.set('skipped_keys',[...skippedThisView.keys()].join(','));const anchor=options.anchor===undefined?currentKey:options.anchor;if(anchor)q.set('anchor',anchor)}if(customHelpActive&&!authorScope&&!active.length){q.set('help_reason',helpQueue[2].reason);q.set('help_confirm',helpParams.get('confirm')||'0')}if(authorScope){q.set('author',authorScope.name);q.set('author_exclude',authorScope.pageid)}else if(active.length&&!personalHelp&&!personalLater&&!focusedArticle)q.set('filtersets',JSON.stringify(readPresets().filter(p=>active.includes(p.name)).map(p=>p.settings)));const presets=personalHelp||personalLater||focusedArticle?[]:readPresets().slice(0,30);q.set('countsets',JSON.stringify(presets.map(p=>p.settings)));if(refresh)q.set('refresh','1');const oldPages=data?.pages||[];data=await request('/api/pages?'+q);if(config?.server)skippedThisView=new Map(data.pages.filter(p=>p.personal_skipped).map(p=>[pageKey(p),'session']));if(data.page_size)serverPage=Math.floor(data.offset/data.page_size)+1;const oldKeys=new Map(oldPages.map(p=>[p.pageid,pageKey(p)]));for(const p of data.pages)if(oldKeys.has(p.pageid)&&oldKeys.get(p.pageid)!==pageKey(p))changedPages.add(pageKey(p));queueCounts=Object.fromEntries(presets.map((p,i)=>[p.name,data.queue_counts[i]]));renderPresets();render();renderStats();renderAuthorScope();renderPersonalHelp();collabRender();if(newQueue){$('new-articles').textContent='Artykuły ('+(data.queue_counts_kind.new??'–')+')';$('new-redirects').textContent='Przekierowania ('+(data.queue_counts_kind.redirect??'–')+')';} $('signal-warning').hidden=!data.signals_partial;$('signal-warning').textContent=data.signals_partial?(config.server?'Wyniki częściowe – część znaczników lub historii nie jest jeszcze dostępna. Dane uzupełniane są w tle; sprawdź stan synchronizacji powyżej.':'Wyniki częściowe – nie sprawdzono wszystkich historii lub znaczników. Zawęź kryteria albo ponów filtrowanie.'):' ';const dl=$('category-suggestions');dl.replaceChildren();for(const c of data.category_suggestions){const o=el('option');o.value=c.replace(/^Kategoria:/,'');dl.append(o)}if(!keep)msg('')}catch(e){data=null;$('rail').hidden=true;$('start-review').hidden=true;$('my-help-count').textContent='';$('missing-help').replaceChildren();$('missing-help').hidden=true;$('signal-warning').hidden=true;renderAuthorScope();$('pages').replaceChildren();$('summary').textContent='';$('pagination').replaceChildren();msg(e.message+(config?.server?' – odśwież później.':' – spróbuj zakresu 50 artykułów lub ponów później.'),true)}finally{busy=false;lockPresetSelection(false);$('actor').disabled=!!config?.server}}
async function action(payload,success,reloadOptions={}){if(busy)return;busy=true;$('actor').disabled=true;try{const result=await request(config.server&&payload.action.startsWith('help_')?'/api/help-action':'/api/action',{method:'POST',headers:{'Content-Type':'application/json','X-WikiReview-Token':config.token},body:JSON.stringify({actor:actor(),...payload})});const key=[payload.pageid,payload.rev,payload.stable].join(':');if(payload.action==='skip')skippedThisView.set(key,result.undo_token);if(payload.action==='undo_skip')skippedThisView.delete(key);busy=false;await load(false,true,reloadOptions);if(data)msg(success);return result}catch(e){msg(e.message,true);return false}finally{busy=false;$('actor').disabled=!!config?.server}}
// Saved filters are local to the browser, mode and profile.
const presetFields=['search','category','exclude','depth','reason','min_age','size','min_skips','status','tags','quality','history','similarity','new_history'];
const defaults={depth:'0',min_age:'0',min_skips:'0'};let queueCounts={};
let selected=[],active=[],authorScope=null;
// Help queues use a fixed, allowlisted URL fragment and tab-local selection.
const helpQueues=[['skipped','Min. 5 pominięć, bez aktywnego problemu',{min_skips:'5',status:'none'}],['unable','Nie potrafią rozwiązać',{status:'unable'}],['confirmed','Min. 2 potwierdzenia',{status:'confirmed'}],['old','Minimum 180 dni oczekiwania',{min_age:'180'}],['expert','Potrzebny ekspert',{reason:'expert_needed'}],['da','Dobre Artykuły',{quality:'da'}],['anm','Artykuły na Medal',{quality:'anm'}]];
const helpParams=new URLSearchParams(location.hash.slice(1));
const customHelp=helpParams.get('help')==='custom'&&/^[a-z_]+$/.test(helpParams.get('reason')||'');
const helpQueue=customHelp?['custom','Problem',{reason:helpParams.get('reason'),min_age:/^\d{1,6}$/.test(helpParams.get('days')||'')?helpParams.get('days'):'0',category:(helpParams.get('category')||'').slice(0,255)}]:helpQueues.find(([key])=>key===helpParams.get('help'));
let customHelpActive=!!customHelp;

function initializeHelpQueue(){
  if(!helpQueue)return false;
  active=[];selected=[];
  for(const k of presetFields)form.elements[k].value=helpQueue[2][k]??defaults[k]??'';
  syncProblemFilter();return true;
}
function initializeHelpTab(){
  if(!helpQueue&&!personalHelp&&!helpParams.has('actor'))return;
  if(!config.server){const a=helpParams.get('actor');if([...$('actor').options].some(o=>o.value===a))$('actor').value=a;const limit=helpParams.get('limit');if([...form.elements.limit.options].some(o=>o.value===limit))form.elements.limit.value=limit;}
  lastActor=actor();if(helpQueue||personalHelp)document.title='WikiReview PL – kolejka pomocy';
}
let remotePresets={version:0,items:[]};function presetKey(){return 'wikireview.presets.v1.'+(config.server?'server.'+config.uid:(config.demo?'demo':'live')+'.'+actor())}
function normalizePreset(settings){settings.reason=[...new Set((settings.reason||'').split(',').map(r=>r==='verification'?'missing_sources':r).filter(Boolean))].join(',');if(settings.status==='ready')settings.status='';return settings}
function readPresets(){try{const v=config.server?remotePresets.items:JSON.parse(localStorage.getItem(presetKey())||'[]');return Array.isArray(v)?v.filter(p=>p&&typeof p.name==='string'&&p.settings&&typeof p.settings==='object').map(p=>({name:p.name,settings:normalizePreset(Object.fromEntries(presetFields.map(k=>[k,String(p.settings[k]??(defaults[k]??''))])))})):[]}catch(e){return []}}
async function writePresets(items){if(config.server){if(busy)return false;busy=true;try{remotePresets=await request('/api/presets',{method:'POST',headers:{'Content-Type':'application/json','X-WikiReview-Token':config.token},body:JSON.stringify({version:remotePresets.version,items})});return true}catch(e){msg(e.message,true);return false}finally{busy=false}}try{localStorage.setItem(presetKey(),JSON.stringify(items));return true}catch(e){msg('Nie można zapisać filtrów w przeglądarce.',true);return false}}
function capturePreset(){return Object.fromEntries(presetFields.map(k=>[k,form.elements[k].value.trim()]))}
function saveActive(){if(helpQueue||personalHelp||personalLater||focusedArticle)return;try{localStorage.setItem(presetKey()+'.active',JSON.stringify(active))}catch(e){/* selection remains available for this session */}}
function restoreActive(){if(personalHelp||personalLater||focusedArticle){active=[];selected=[];resetManualCriteria();return}if(initializeHelpQueue())return;try{const a=JSON.parse(localStorage.getItem(presetKey()+'.active')||'[]');active=Array.isArray(a)?a.filter(n=>readPresets().some(p=>p.name===n)).slice(0,10):[]}catch(e){active=[]}selected=[...active]}
function manual(){if(busy)return;serverPage=1;currentKey=null;expandedKey=null;customHelpActive=false;authorScope=null;renderAuthorScope();active=[];selected=[];saveActive();renderPresets();load()}
function resetManualCriteria(){for(const k of presetFields)form.elements[k].value=defaults[k]??'';syncProblemFilter();}
let tagLabels={},tagCatalogReady=false,tagLoading=false;
function parseTags(raw){try{return raw?JSON.parse(raw):[]}catch{return []}}
function validTags(raw){const a=parseTags(raw);return (!raw||JSON.stringify(a)===raw||Array.isArray(a)&&a.length>0)&&Array.isArray(a)&&a.length<=10&&a.every(t=>typeof t==='string'&&t.length>0&&t.length<=100&&!/[\x00-\x1f]/.test(t))&&raw.length<=255;}
function pickedTags(){const a=parseTags(form.elements.tags.value);return Array.isArray(a)?a:[]}
function setTags(a){const raw=a.length?JSON.stringify([...new Set(a)]):'';if(!validTags(raw)){msg('Maksymalnie 10 znaczników i 255 znaków w filtrze.',true);return}form.elements.tags.value=raw;drawTags()}
const tagGroups=[
  ['Potencjalne problemy',/^(?:mw-replace|mw-blank|wulgaryzmy|usuwanie tekstu|blanking|zabawa przyciskami|emoji(?: w artykule)?|spam[?]?|skibidi|hoax|eksperyment|visualeditor-needcheck|nowiki|brak kategorii|usuwanie kategorii|disambiguator-link-added|sprawdź-styl|styl|editcheck-tone.*|hotlinkowanie)$/i],
  ['Weryfikowalność',/^(?:raw-link|bibliografia-do-sprawdzenia|link w opublikowany|wikirefs|editcheck-references.*|editcheck-newreference.*|editcheck-paste-shown|local file link)$/i],
  ['Sztuczna inteligencja',/^(?:wspomagany przez AI|editcheck-llm-paste.*|app-ai-assist|contenttranslation-high-unmodified-mt-text|campaign-external-machine-translation)$/i],
  ['Sugerowane edycje',/^(?:newcomer task.*|app-suggestededit.*|editsuggestion-used)$/i],
  ['Wycofania',/^(?:mw-reverted|mw-manual-revert|mw-undo|mw-rollback|app-undo|app-rollback)$/i],
  ['Przekierowania i historia strony',/^(?:mw-new-redirect|mw-changed-redirect-target|mw-removed-redirect|przekierowanie do nieistniejącej strony|page-recreation|mw-recreated|sandbox-republish|przeniesienie do brudnopisu)$/i],
  ['Pozostałe przydatne',/^(?:QRC|polska-w-liczbach|commons-filename-change|contenttranslation.*|app-image-add.*)$/i]
];
let showAllTags=false;
function drawTags(){
  const chosen=pickedTags(),box=$('tags-picked');box.replaceChildren();$('tags-all').classList.toggle('primary',!chosen.length);
  for(const t of chosen)box.append(button((tagLabels[t]||t)+' ×',()=>{if(!busy)setTags(chosen.filter(x=>x!==t))},'chip'));
  const list=$('tags-list');list.replaceChildren();if(tagLoading){list.append(el('p','Pobieranie znaczników…','small'));return}if(!tagCatalogReady)return;
  const q=$('tags-search').value.trim().toLocaleLowerCase('pl'),groups=new Map();
  for(const [id,title] of Object.entries(tagLabels).sort((a,b)=>a[1].localeCompare(b[1],'pl'))){
    if(!(`${id} ${title}`.toLocaleLowerCase('pl').includes(q)))continue;
    const group=tagGroups.find(([,pattern])=>pattern.test(id))?.[0]||'Pozostałe znaczniki (techniczne i inne)';
    if(group.startsWith('Pozostałe znaczniki')&&!q&&!showAllTags&&!chosen.includes(id))continue;
    if(!groups.has(group))groups.set(group,[]);groups.get(group).push([id,title]);
  }
  for(const name of [...tagGroups.map(g=>g[0]),'Pozostałe znaczniki (techniczne i inne)']){
    const entries=groups.get(name);if(!entries?.length)continue;const section=el('section',null,'tag-group'),grid=el('div');section.append(el('strong',name,'small'),grid);
    for(const [id,title] of entries){const l=el('label',null,'check');const c=el('input');c.type='checkbox';c.checked=chosen.includes(id);c.disabled=busy;c.onchange=()=>setTags(c.checked?[...chosen,id]:chosen.filter(x=>x!==id));l.append(c,document.createTextNode(title));grid.append(l)}list.append(section)
  }
  if(!list.childElementCount)list.append(el('p','Brak pasujących znaczników.','small muted'));
  if(!q)list.append(button(showAllTags?'Ukryj pozostałe znaczniki':'Pokaż wszystkie znaczniki',()=>{showAllTags=!showAllTags;drawTags()},'tag-more'));
}
$('tags-all').onclick=()=>{if(!busy)setTags([])};$('tags-search').oninput=drawTags;$('tags-choose').onclick=async()=>{if(busy)return;const menu=$('tags-menu');menu.hidden=!menu.hidden;if(menu.hidden||tagCatalogReady||tagLoading)return;tagLoading=true;drawTags();try{tagLabels=(await request('/api/tags')).tags;tagCatalogReady=true}catch(e){msg(e.message,true);menu.hidden=true}finally{tagLoading=false;drawTags()}};
let problemMode='all',problemMenuOpen=false;
const reasonField=()=>form.elements.reason,statusField=()=>form.elements.status;
function chosenProblems(){return reasonField().value.split(',').filter(Boolean)}
function syncProblemFilter(){drawTags();problemMode=statusField().value==='none'?'none':chosenProblems().length?'selected':'all';problemMenuOpen=false;drawProblemFilter()}
function changeProblems(values){reasonField().value=values.join(',');statusField().value='';problemMode=values.length?'selected':'all';if(!values.length)problemMenuOpen=false;drawProblemFilter();manual()}
function drawProblemFilter(){
  const root=$('problem-filter'),picked=$('problem-picked'),options=$('problem-options'),extra=$('problem-status'),chosen=chosenProblems();
  for(const b of root.querySelectorAll('[data-mode]')){const on=b.dataset.mode===problemMode;b.classList.toggle('primary',on);b.setAttribute('aria-pressed',String(on))}
  picked.hidden=problemMode!=='selected';picked.replaceChildren();options.hidden=picked.hidden||!problemMenuOpen;options.replaceChildren();
  if(!picked.hidden){for(const id of chosen){const b=button((config?.reasons[id]||id)+' ×',()=>changeProblems(chosen.filter(x=>x!==id)),'chip');b.setAttribute('aria-label','Usuń problem '+(config?.reasons[id]||id));picked.append(b)}const add=button('+ Dodaj problemy',()=>{problemMenuOpen=!problemMenuOpen;drawProblemFilter()});add.setAttribute('aria-expanded',String(problemMenuOpen));picked.append(add);if(!chosen.length)picked.append(el('span','Wybierz rodzaj problemu, aby zastosować filtr.','small muted'));
    if(!options.hidden){for(const [id,title] of Object.entries(config?.reasons||{})){const l=el('label',null,'check');const c=el('input');c.type='checkbox';c.checked=chosen.includes(id);c.onchange=()=>changeProblems(c.checked?[...chosen,id]:chosen.filter(x=>x!==id));l.append(c,document.createTextNode(title));options.append(l)}options.append(button('Zamknij',()=>{problemMenuOpen=false;drawProblemFilter()}))}}
  const state=statusField().value;extra.hidden=!['reported','confirmed','unable'].includes(state);extra.replaceChildren();if(!extra.hidden)extra.append(el('span',{'reported':'Tylko aktywne problemy','confirmed':'Min. 2 potwierdzenia','unable':'Nie potrafią rozwiązać'}[state],'small'),button('Usuń warunek',()=>{statusField().value='';syncProblemFilter();manual()}));
}
for(const b of $('problem-filter').querySelectorAll('[data-mode]'))b.onclick=()=>{if(busy)return;const mode=b.dataset.mode;if(mode==='selected'){if(problemMode==='selected'){problemMenuOpen=!problemMenuOpen;drawProblemFilter();return}const needsReset=!!reasonField().value||!!statusField().value||active.length||!!authorScope;reasonField().value='';statusField().value='';problemMode='selected';problemMenuOpen=true;drawProblemFilter();if(needsReset)manual();return}reasonField().value='';statusField().value=mode==='none'?'none':'';problemMode=mode;problemMenuOpen=false;drawProblemFilter();manual()};
function lockPresetSelection(locked){for(const input of $('preset-list').querySelectorAll('input[type=checkbox]'))input.disabled=locked; $('preset-clear').disabled=locked;for(const b of $('tag-filter').querySelectorAll('button,input'))if(b.type!=='hidden')b.disabled=locked;for(const b of $('problem-filter').querySelectorAll('button,input[type=checkbox]'))b.disabled=locked;}
function applySelected(){if(busy)return;serverPage=1;currentKey=null;expandedKey=null;customHelpActive=false;authorScope=null;renderAuthorScope();active=[...selected];if(!active.length)resetManualCriteria();saveActive();renderPresets();load()}
function renderPresets(){const list=$('preset-list');list.replaceChildren();if(!config)return;const items=readPresets();if(!items.length)list.append(el('span','Brak zapisanych filtrów.','muted small'));for(const p of items){const row=el('div',null,'preset-row');const check=el('input');check.type='checkbox';check.checked=selected.includes(p.name);check.disabled=busy;check.setAttribute('aria-label','Wybierz filtr '+p.name);check.onchange=()=>{if(busy){check.checked=selected.includes(p.name);return}if(check.checked&&selected.length>=10){check.checked=false;msg('Możesz zastosować maksymalnie 10 filtrów jednocześnie.',true);return}selected=check.checked?[...selected,p.name]:selected.filter(n=>n!==p.name);applySelected()};const quick=button(p.name+' ('+(queueCounts[p.name]??'–')+')',()=>{if(busy)return;selected=[p.name];applySelected()});quick.title='Zastosuj tylko ten filtr';const edit=button('Edytuj',()=>{if(busy)return;for(const k of presetFields)form.elements[k].value=p.settings[k];syncProblemFilter();$('preset-name').value=p.name;msg('Zmieniaj pola, a następnie kliknij „Zapisz filtr”.')});edit.setAttribute('aria-label','Edytuj filtr '+p.name);const remove=button('Usuń',async()=>{if(busy||!window.confirm('Usunąć filtr „'+p.name+'”?'))return;if(await writePresets(readPresets().filter(x=>x.name!==p.name))){const was=active.includes(p.name);active=active.filter(n=>n!==p.name);selected=selected.filter(n=>n!==p.name);if(was&&!active.length)resetManualCriteria();saveActive();renderPresets();if($('preset-name').value===p.name)$('preset-name').value='';if(was)load();else msg('Usunięto filtr: '+p.name)}});remove.setAttribute('aria-label','Usuń filtr '+p.name);row.append(check,quick,edit,remove);list.append(row)}$('preset-clear').disabled=busy;$('preset-active').textContent=active.length?'Aktywne: '+active.join(', '):'Brak aktywnych zapisanych kolejek.'}
function closeShare(){const p=$('share-panel');p.hidden=true;p.replaceChildren()}
function sharePanel(title){const p=$('share-panel');p.replaceChildren();p.hidden=false;p.append(el('strong',title));return p}
function validatedImport(parsed){if(parsed?.version!==1||!Array.isArray(parsed.queues)||!parsed.queues.length||parsed.queues.length>30)throw Error('Nieprawidłowe kolejki.');const items=readPresets(),added=[];for(const q of parsed.queues){if(typeof q?.name!=='string'||!q.name.trim()||q.name.length>80||!q.settings||typeof q.settings!=='object'||Array.isArray(q.settings))throw Error('Nieprawidłowa kolejka.');if(Object.keys(q.settings).some(k=>!presetFields.includes(k))||Object.values(q.settings).some(v=>typeof v!=='string'))throw Error('Nieprawidłowe kryteria.');const settings=normalizePreset(Object.fromEntries(presetFields.map(k=>[k,String(q.settings[k]??defaults[k]??'')])));for(const k of presetFields){const input=form.elements[k];if(settings[k].length>255||(k==='reason'&&settings[k].split(',').some(r=>r&&!Object.hasOwn(config.reasons,r)))||(k==='status'&&!['','none','reported','confirmed','unable'].includes(settings[k]))||(k==='tags'&&!validTags(settings[k]))||(input.tagName==='SELECT'&&![...input.options].some(o=>o.value===settings[k]))||(input.type==='number'&&(!/^\d+$/.test(settings[k])||Number(settings[k])>100000)))throw Error('Nieprawidłowe kryterium: '+k)}let name=q.name.trim(),i=2;while(items.some(p=>p.name===name))name=q.name.slice(0,70)+' ('+i+++')';const item={name,settings};items.push(item);added.push(item)}if(items.length>30)throw Error('Maksymalnie 30 kolejek.');return {items,added}}
function previewImport(parsed){const {added}=validatedImport(parsed);const panel=sharePanel('Podgląd importowanych kolejek');const list=el('ul');const titles={search:'Tytuł',category:'Kategoria',exclude:'Wyklucz',depth:'Głębokość',reason:'Problemy',min_age:'Minimum dni',size:'Rozmiar',min_skips:'Minimum pominięć',status:'Status',tags:'Znaczniki',quality:'Wyróżnienia',history:'Historia wycofań',similarity:'Podobieństwo do wycofanych zmian',new_history:'Historia nowych stron'};for(const q of added){const li=el('li');li.append(el('strong',q.name));const desc=presetFields.filter(k=>q.settings[k]!==String(defaults[k]??'')).map(k=>titles[k]+': '+(k==='reason'?q.settings[k].split(',').map(r=>config.reasons[r]).join(', '):k==='tags'?parseTags(q.settings[k]).map(t=>tagLabels[t]||t).join(', '):form.elements[k].tagName==='SELECT'?[...form.elements[k].options].find(o=>o.value===q.settings[k])?.textContent||q.settings[k]:q.settings[k]));li.append(el('div',desc.join(' · ')||'Wszystkie artykuły','small muted'));list.append(li)}panel.append(list,button('Zatwierdź import',async()=>{if(busy)return;try{const {items}=validatedImport(parsed);if(await writePresets(items)){closeShare();renderPresets();load(false,true);msg('Zaimportowano kolejki.')}}catch(e){msg(e.message,true)}}),button('Anuluj',closeShare));}
$('preset-export').onclick=async()=>{if(busy||!config)return;const items=readPresets().filter(p=>selected.includes(p.name));if(!items.length){msg('Zaznacz kolejki do udostępnienia.',true);return}try{const panel=sharePanel('Kod udostępniania');const t=el('textarea');t.rows=3;t.readOnly=true;t.setAttribute('aria-label','Kod udostępniania');t.value=await WRShare.encode(items);panel.append(t,button('Kopiuj kod',async()=>{try{await navigator.clipboard.writeText(t.value);msg('Skopiowano kod.')}catch(e){t.focus();t.select();msg('Skopiuj zaznaczony kod (Ctrl+C).')}}),button('Zamknij',closeShare))}catch(e){msg(e.message,true)}};
$('preset-import').onclick=()=>{if(busy||!config)return;const panel=sharePanel('Wklej kod WikiReview');const t=el('textarea');t.rows=3;t.setAttribute('aria-label','Kod do importu');panel.append(t,button('Pokaż podgląd',async()=>{try{previewImport(await WRShare.decode(t.value))}catch(e){msg(e.message,true)}}),button('Anuluj',closeShare));t.focus()};


$('preset-clear').onclick=()=>{if(busy)return;selected=[];applySelected()};
$('preset-save').onclick=async()=>{if(!config||busy)return;const name=$('preset-name').value.trim();if(!name){msg('Podaj nazwę filtra.',true);$('preset-name').focus();return}const items=readPresets();const index=items.findIndex(p=>p.name===name);if(index>=0&&!window.confirm('Nadpisać zapisany filtr „'+name+'”?'))return;const p={name,settings:capturePreset()};if(index>=0)items[index]=p;else {if(items.length>=30){msg('Maksymalnie 30 kolejek.',true);return}items.push(p)};if(await writePresets(items)){renderPresets();load(false,true);msg('Zapisano filtr: '+name)}};
// A draft is local to this tab, never an actual notification or a database event.
function closeAuthorDraft(){const panel=$('author-draft');panel.hidden=true;panel.replaceChildren()}
function showAuthorDraft(p,title,demo){const panel=$('author-draft');panel.replaceChildren();panel.hidden=false;panel.append(el('h2','Projekt wiadomości dla autora edycji'),el('p',demo?'Symulacja – fikcyjne wersje, nie wysyłaj tej wiadomości.':'To projekt do ręcznego wykorzystania. WikiReview nie ustala jeszcze odbiorcy ani nie wysyła wiadomości. Sprawdź, kto odpowiada za wskazaną zmianę.','small muted'));const draft=el('textarea');draft.rows=5;draft.setAttribute('aria-label','Treść wiadomości dla autora');const ref=demo?p.title:p.stable?`[[${p.title}]] ([https://pl.wikipedia.org/w/index.php?oldid=${p.stable}&diff=${p.rev} porównanie wersji])`:`[[${p.title}]] ([https://pl.wikipedia.org/w/index.php?oldid=${p.rev} wersja])`;draft.value=`Cześć! Podczas przeglądania zmian w artykule ${ref} pojawiła się kwestia do sprawdzenia: ${title}. Czy możesz pomóc ją wyjaśnić lub poprawić? Dziękuję za wkład w Wikipedię!`;panel.append(draft);const controls=el('div',null,'actions');controls.append(button('Kopiuj treść',async()=>{try{await navigator.clipboard.writeText(draft.value);msg('Skopiowano projekt wiadomości.')}catch(e){draft.focus();draft.select();msg('Zaznaczono tekst. Skopiuj go ręcznie (Ctrl+C).')}}));if(!demo)controls.append(link('Sprawdź autorów w historii ↗','https://pl.wikipedia.org/w/index.php?title='+encodeURIComponent(p.title.replaceAll(' ','_'))+'&action=history'));controls.append(button('Zamknij projekt',closeAuthorDraft));panel.append(controls);draft.focus();panel.scrollIntoView({block:'nearest'});}
function history(r){const d=el('details');const summary=el('summary',Array.isArray(r.events)?'Historia ('+r.events.length+')':'Historia');d.append(summary);const list=el('ul',null,'history');d.append(list);let loaded=false,loading=false;function fill(events){loaded=true;summary.textContent='Historia ('+events.length+')';list.replaceChildren();for(const e of events)list.append(el('li',`${e.actor} · ${stampPL(e.created)} – ${labels[e.action]||e.action}${e.detail?': '+e.detail:''}`))}if(Array.isArray(r.events))fill(r.events);else d.ontoggle=async()=>{if(!d.open||loaded||loading)return;loading=true;list.replaceChildren(el('li','Pobieranie historii…'));try{fill((await request('/api/report-events?'+new URLSearchParams({id:r.id}))).events)}catch(e){list.replaceChildren(el('li',e.message+' – zamknij i otwórz historię ponownie.'))}finally{loading=false}};return d}
function inviteDialog(r){
  const dialog=el('dialog',null,'wr-dialog');dialog.setAttribute('aria-label','Poproś o pomoc');
  const title=el('strong','Poproś redaktora o pomoc');const search=el('input');search.type='search';search.placeholder='Nazwa wikipedysty';search.maxLength=80;search.setAttribute('aria-label','Nazwa wikipedysty');
  const choices=el('select');choices.setAttribute('aria-label','Wybierz redaktora');const note=el('textarea');note.rows=2;note.maxLength=500;note.placeholder='Wiadomość (opcjonalnie)';note.setAttribute('aria-label','Wiadomość opcjonalna');
  const feedback=el('div','','small muted');feedback.setAttribute('role','status');let loading=false;
  const send=button('Poproś',async()=>{if(busy||loading||!choices.value)return;send.disabled=true;const ok=await action({action:'help_invite',id:r.id,recipient:choices.value,note:note.value},'Dodano prośbę do kolejki pomocy redaktora.');if(ok){if(dialog.open)dialog.close();dialog.remove()}else{send.disabled=false;feedback.textContent=$('message').textContent||'Nie udało się dodać prośby.'}},'primary');send.disabled=true;
  const find=button('Szukaj',async()=>{if(loading)return;loading=true;find.disabled=true;send.disabled=true;choices.replaceChildren();feedback.textContent='Wyszukiwanie…';try{const x=await request('/api/help-users?'+new URLSearchParams({actor:actor(),q:search.value,report:String(r.id)}));const placeholder=el('option','Wybierz redaktora');placeholder.value='';choices.append(placeholder);for(const user of x.users){const opt=el('option',(user.matches?.length?'★ ':'')+user.name+(user.topics?.length?' – '+user.topics.join(', '):''));opt.value=user.uid;choices.append(opt)}feedback.textContent=x.users.length?'★ = zadeklarowana specjalizacja pasująca do kategorii artykułu. Maks. 15 wyników.'+(x.users.some(u=>u.category_partial)?' Część powiązań kategorii jeszcze niesprawdzona.':''):'Brak pasujących redaktorów.'}catch(e){feedback.textContent=e.message}finally{loading=false;find.disabled=false}});
  choices.onchange=()=>{send.disabled=!choices.value};search.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();find.click()}};
  const searchRow=el('div',null,'help-search');searchRow.append(search,find);const actions=el('div',null,'actions');actions.append(send,button('Anuluj',()=>dialog.close()));dialog.append(title,searchRow,choices,feedback,el('p',config.public_help_notes?'Wiadomość będzie widoczna dla wszystkich zalogowanych uczestników. Nie wpisuj prywatnych danych.':'Wiadomość zobaczą tylko nadawca i odbiorca. Nie wpisuj prywatnych danych.','small muted'),note,actions);dialog.addEventListener('close',()=>dialog.remove(),{once:true});document.body.append(dialog);dialog.showModal();find.click();
}
function helpControls(r,side){
  const requests=r.help_requests||[];if(r.status!=='open')return;
  const strip=el('div',null,'help-strip');
  if(canReview())strip.append(button('@ Poproś o pomoc',()=>{if(!busy)inviteDialog(r)},'text-action'));
  if(requests.length){const d=el('details',null,'help-requests');const names=requests.map(x=>x.recipient).join(', ');const summary=el('summary','Poproszeni: '+names);summary.title=names;d.append(summary);for(const x of requests){const line=el('div',null,'help-request-line');line.append(el('span',`${x.recipient} · prosi: ${x.sender}`,'small'));if(x.can_cancel)line.append(button('Cofnij prośbę',()=>action({action:'help_cancel',id:r.id,recipient:x.recipient_id},'Cofnięto prośbę o pomoc.')));d.append(line);if(x.note)d.append(el('p',x.note,'small help-note'))}strip.append(d);}
  if((!personalHelp||authorScope)&&requests.some(x=>x.mine))strip.append(button('Wykreśl mnie',()=>action({action:'help_dismiss',id:r.id},'Usunięto prośbę z Twojej kolejki.')));
  if(strip.childNodes.length)side.append(strip);
}
function personalRequestStrip(p){const box=el('div',null,'personal-request-strip');for(const r of [...p.reports,...p.previous_reports]){const x=(r.help_requests||[]).find(x=>x.mine);if(!x)continue;const line=el('div',null,'help-request-line');const text=el('span',`O pomoc prosi ${x.sender} · ${config.reasons[r.reason]}${p.reports.includes(r)?'':' · wcześniejszy zakres wersji'}`,'small');line.append(text);if(x.note){const d=el('details',null,'request-note');d.append(el('summary','Wiadomość'),el('p',x.note,'small help-note'));line.append(d)}line.append(button('Wykreśl mnie',()=>action({action:'help_dismiss',id:r.id},'Usunięto prośbę z Twojej kolejki.')));box.append(line)}return box;}
function renderPersonalHelp(){
  if(!personalHelp)return;const bar=$('personal-help-bar');bar.hidden=!!authorScope;const missing=$('missing-help');missing.replaceChildren();if(authorScope)return;
  $('help-preference').checked=!!data.help_enabled;const n=data.my_help_count;$('personal-help-total').textContent=`Artykuły: ${n}`;
  for(const x of data.help_missing||[]){const line=el('div',null,'help-request-line');line.append(el('span',`Strona nr ${x.pageid} · ${config.reasons[x.reason]} · prosi: ${x.sender} · poza pobraną kolejką`,'small'));if(!data.demo)line.append(link('Otwórz na Wikipedii ↗','https://pl.wikipedia.org/w/index.php?curid='+x.pageid));if(x.note){const d=el('details');d.append(el('summary','Wiadomość'),el('p',x.note,'small help-note'));line.append(d)}line.append(button('Wykreśl mnie',()=>action({action:'help_dismiss',id:x.report_id},'Usunięto prośbę z Twojej kolejki.')));missing.append(line)}
  missing.hidden=!missing.childNodes.length;
}
function report(r){const box=el('div',null,'report '+r.status);const main=el('div',null,'report-main');const side=el('div',null,'report-side');box.append(main,side);const row=el('div',null,'row');row.append(el('strong',config.reasons[r.reason]));if(r.status!=='open')row.append(el('span',r.status==='obsolete'?'Nieaktualny (historyczny)':r.status==='resolved'?'Rozwiązany':r.status,'small muted'));main.append(row,el('p','Zgłosił: '+r.actor,'small muted'));if(r.legacy_reason==='verification')main.append(el('p','Dawniej: Weryfikacja informacji','small muted'));const counts=r.confirmation_counts;main.append(el('p',`Potwierdzam: ${counts.general} · Nie potrafię rozwiązać: ${counts.unable}`,'small muted'));if(r.status==='open'&&canReview()){const controls=el('div',null,'actions');if(r.actor!==actor()){const current=r.confirmation_kinds[actor()];for(const [kind,label,act] of [['general','Potwierdzam problem','confirm'],['unable','Nie potrafię rozwiązać','confirm_unable']]){const selected=current===kind;const b=button(label,()=>action({action:act,id:r.id},'Zapisano reakcję.'),selected?'reaction-selected':'');b.setAttribute('aria-pressed',String(selected));b.title=kind==='unable'?'Potwierdzasz problem, ale nie potrafisz go rozwiązać.':'Potwierdzasz problem, bez deklaracji możliwości jego rozwiązania.';controls.append(b)}if(current)controls.append(button('Cofnij reakcję',()=>action({action:'unconfirm',id:r.id},'Cofnięto reakcję.')))}else controls.append(button('Cofnij zgłoszenie',()=>action({action:'withdraw',id:r.id},'Wycofano zgłoszenie.')));controls.append(button('Problem rozwiązany',()=>action({action:'resolve',id:r.id},'Oznaczono problem jako rozwiązany (nie oznacza to przejrzenia wersji).')));main.append(controls);if(r.actor!==actor())main.append(el('p','Obie reakcje potwierdzają problem. Wybierz jedną; możesz ją zmienić lub cofnąć.','small muted'));const notes=el('details');const noteSummary=el('summary','Dodaj komentarz');noteSummary.title='Komentarz jest opcjonalny';notes.append(noteSummary);const t=el('textarea');t.maxLength=1000;t.rows=2;t.placeholder='Co należy sprawdzić?';notes.append(t,button('Zapisz komentarz',()=>{if(t.value.trim())action({action:'note',id:r.id,note:t.value},'Zapisano komentarz.')}));side.append(notes)}side.append(history(r));helpControls(r,side);return box}
// Live comparisons are loaded on demand, keyed to the exact revision pair.
const openComparisons=new Set();
const comparisonModes=new Map();const partialScopes=new Set();
function pref(k,d){try{return localStorage.getItem('wr.pref.'+k)??d}catch(e){return d}}
function setPref(k,v){try{localStorage.setItem('wr.pref.'+k,v)}catch(e){}}
function revertPrefix(count,stable){const phrase=!Number.isInteger(count)?'nieprzejrzane zmiany':count===1?'ostatnią zmianę':[2,3,4].includes(count%10)&&![12,13,14].includes(count%100)?`${count} ostatnie zmiany`:`${count} ostatnich zmian`;return `Wycofano ${phrase}, przywrócono wersję ${stable}. Powód: `}
// Allowlist again on the client. Never interpret revision text or HTML as markup.
const richTags=new Set('p div section h1 h2 h3 h4 h5 h6 ul ol li dl dt dd table tbody thead tfoot tr td th caption blockquote pre br hr figure figcaption b strong i em s strike u sup sub small span code cite abbr a img'.split(' '));
const richKinds=new Set('infobox wikitable thumb caption gallery reference references notice navbox heading image root'.split(' '));
function richNode(value,side){
  if(typeof value==='string')return document.createTextNode(value);
  if(!value||typeof value!=='object')return document.createTextNode('');
  if(Array.isArray(value.parts)){
    const fragment=document.createDocumentFragment();
    for(const part of value.parts)fragment.append(part.changed?el('span',part.text,'rich-change-'+side):document.createTextNode(part.text));
    return fragment;
  }
  if(typeof value.text==='string')return el('span',value.text,value.changed?'rich-change-'+side:'');
  if(!richTags.has(value.tag))return document.createTextNode('');
  const a=value.attrs||{};let node;
  if(value.tag==='img'){
    let url=null;try{const u=new URL(a.src);if(u.protocol==='https:'&&u.host==='upload.wikimedia.org'&&!u.username&&!u.password&&u.pathname.startsWith('/wikipedia/')&&!u.search&&!u.hash)url=u.href}catch(e){}
    if(url){node=el('img');node.alt=a.alt||'';node.loading='lazy';node.decoding='async';node.referrerPolicy='no-referrer';
      for(const k of ['width','height'])if(Number.isInteger(a[k])&&a[k]>0&&a[k]<=4000)node.setAttribute(k,String(a[k]));
      node.src=url;
    }else node=el('span',a.alt?'[Ilustracja: '+a.alt+']':'[Ilustracja niedostępna]','rich-media-placeholder');
  }else{
    let href=null;if(value.tag==='a'&&typeof a.href==='string'){try{const u=new URL(a.href);if(u.protocol==='https:'&&u.host==='pl.wikipedia.org'&&!u.username&&!u.password&&u.pathname.startsWith('/wiki/')&&!u.search&&!/[\\\r\n\t]/.test(a.href)&&!/^\s*:*(?:specjalna|special|mediawiki):/i.test(decodeURIComponent(u.pathname.slice(6)).replaceAll('_',' ')))href=u.href}catch(e){}}
    node=el(value.tag==='a'?(href?'a':'span'):value.tag);
    if(value.tag==='a'){node.classList.add('rich-link');if(href){node.href=href;node.target='_blank';node.rel='noopener noreferrer'}else if(typeof a.target==='string')node.title=a.target}
    if(value.tag==='abbr'&&typeof a.title==='string')node.title=a.title;
    for(const k of ['rowspan','colspan','start'])if(((k==='start'&&value.tag==='ol')||(['rowspan','colspan'].includes(k)&&['td','th'].includes(value.tag)))&&Number.isInteger(a[k])&&a[k]>0&&a[k]<=1000)node.setAttribute(k,String(a[k]));
    for(const child of value.children||[])node.append(richNode(child,side));
  }
  for(const kind of a.kinds||[])if(richKinds.has(kind))node.classList.add('rich-kind-'+kind);
  if(value.changed)node.classList.add('rich-change-'+side);
  return node;
}
function richComparison(blocks,scope,oldId,newId){
  const labels=[(scope==='individual'?'Przed edycją':'Wersja przejrzana')+' · '+oldId,(scope==='individual'?'Po edycji':'Wersja nieprzejrzana')+' · '+newId];
  const visible=blocks.map((b,i)=>scope==='full'||scope==='columns'||blocks.slice(Math.max(0,i-1),i+2).some(x=>x.changed));
  const content=(node,side)=>{const box=el('div',null,'rich-block');if(node!==null)box.append(richNode(node,side));return box};
  if(scope==='columns'){
    const view=el('div',null,'rich-columns');
    for(const [i,side] of ['old','new'].entries()){
      const column=el('section',null,'rich-column');column.append(el('div',labels[i],'diff-header'));
      const article=el('div',null,'rich-document');
      for(const b of blocks)if(b[side]!==null)article.append(richNode(b[side],side));
      column.append(article);view.append(column);
    }
    return view;
  }
  if(scope==='full'){
    const grid=el('div',null,'diff-grid rich-aligned');grid.append(...labels.map(x=>el('div',x,'diff-header')));
    for(const b of blocks){grid.append(content(b.old,'old'),content(b.new,'new'))}
    return grid;
  }
  const doc=el('div',null,'rich-document rich-fragments');
  if(!blocks.some(b=>b.changed)){doc.append(el('p','Brak różnic w obsługiwanej strukturze wizualnej. Sprawdź również wikikod.','notice'));return doc}
  blocks.forEach((b,i)=>{
    if(!visible[i]){if(i===0||visible[i-1])doc.append(el('p','…','muted'));return}
    if(!b.changed){if(b.new!==null)doc.append(content(b.new,'new'));return}
    for(const side of ['old','new'])if(b[side]!==null){
      const section=content(b[side],side);section.classList.add('rich-fragment-'+side);
      section.prepend(el('div',side==='old'?'Przed zmianą':'Po zmianie','rich-fragment-label'));doc.append(section);
    }
  });
  return doc;
}
// Keep the controls and article in independent, adjustable scroll areas.
function updateSplit(card){
  if(!card)return;
  const panel=card.querySelector('.comparison-scroll'), grip=card.querySelector('.article-splitter');
  const on=card.classList.contains('expanded')&&!!panel&&!panel.hidden;
  card.classList.toggle('split-active',on);if(grip){grip.hidden=!on;if(on){const v=Number(pref('review.top',''));if(v>=15&&v<=75){card.style.setProperty('--review-top',v+'%');grip.setAttribute('aria-valuenow',String(Math.round(v)))}else{card.style.removeProperty('--review-top');grip.setAttribute('aria-valuenow','30')}}}
}
function makeSplitter(card){
  const grip=el('div',null,'article-splitter');grip.tabIndex=0;grip.hidden=true;
  grip.setAttribute('role','separator');grip.setAttribute('aria-orientation','horizontal');grip.setAttribute('aria-label','Zmień wysokość informacji i porównania');grip.setAttribute('aria-valuemin','15');grip.setAttribute('aria-valuemax','75');
  const set=v=>{v=Math.max(15,Math.min(75,v));card.style.setProperty('--review-top',v+'%');grip.setAttribute('aria-valuenow',String(Math.round(v)));setPref('review.top',String(v))};
  const saved=Number(pref('review.top',''));if(saved>=15&&saved<=75)set(saved);else grip.setAttribute('aria-valuenow','30');
  const move=e=>{const r=card.getBoundingClientRect();set((e.clientY-r.top)*100/r.height)};
  grip.onpointerdown=e=>{if(e.button!==0)return;e.preventDefault();grip.setPointerCapture(e.pointerId);move(e)};
  grip.onpointermove=e=>{if(grip.hasPointerCapture(e.pointerId))move(e)};
  grip.onkeydown=e=>{if(!['ArrowUp','ArrowDown','Home','End'].includes(e.key))return;e.preventDefault();e.stopPropagation();const v=100*card.querySelector('.article-sticky').offsetHeight/card.offsetHeight;set(e.key==='Home'?15:e.key==='End'?75:v+(e.key==='ArrowUp'?-5:5))};
  grip.ondblclick=()=>{card.style.removeProperty('--review-top');setPref('review.top','');grip.setAttribute('aria-valuenow','30')};
  return grip;
}
const comparisonAnchorSelector='.rich-document p,.rich-document li,.rich-document td,.rich-document th,.rich-document h1,.rich-document h2,.rich-document h3,.rich-document h4,.rich-aligned .rich-block,.rich-document pre,.rich-document dt,.rich-document dd,.diff-text,.rendered-article p';
function anchorWords(t){return (String(t).toLocaleLowerCase('pl').match(/[\p{L}\p{N}]{3,}/gu)||[]).slice(0,100)}
function scrollAnchor(panel){
  const viewport=panel.getBoundingClientRect(),max=Math.max(1,panel.scrollHeight-panel.clientHeight),ratio=panel.scrollTop/max;
  let best=null;for(const node of panel.querySelectorAll(comparisonAnchorSelector)){const r=node.getBoundingClientRect();if(r.bottom<=viewport.top||r.top>=viewport.bottom)continue;const words=anchorWords(node.textContent);if(words.length>=3&&(!best||Math.abs(r.top-viewport.top)<Math.abs(best.offset)))best={words,offset:r.top-viewport.top}}
  return {...best,ratio};
}
function restoreAnchor(panel,anchor){
  if(!anchor)return;const top=panel.getBoundingClientRect().top,max=Math.max(0,panel.scrollHeight-panel.clientHeight);let best=null,score=0;
  if(anchor.words){const wanted=new Set(anchor.words);for(const node of panel.querySelectorAll(comparisonAnchorSelector)){const words=anchorWords(node.textContent);if(words.length<3)continue;const same=new Set(words.filter(w=>wanted.has(w))).size;const position=panel.scrollTop+node.getBoundingClientRect().top-top;const overlap=same/Math.max(3,Math.min(wanted.size,new Set(words).size));const weight=overlap-0.15*Math.abs(position/Math.max(1,max)-anchor.ratio);if(same>=3&&overlap>=0.35&&weight>score){best=position;score=weight}}}
  panel.scrollTop=best===null?anchor.ratio*max:Math.max(0,best-(anchor.offset||0));
}
function preferredScope(mode){const d=mode==='visual'?'columns':'fragments',s=pref('view.scope.'+mode,d);return ['fragments','full','individual',...(mode==='visual'?['columns']:[])].includes(s)?s:d}
function articleComparison(p){
  const key=`${p.pageid}:${p.stable}:${p.rev}`;
  const panel=el('section',null,'comparison comparison-scroll');panel.tabIndex=0;panel.setAttribute('aria-label','Przewijane porównanie artykułu');panel.hidden=expandedKey!==pageKey(p)||!openComparisons.has(key);const toolbar=el('div',null,'comparison-toolbar');toolbar.hidden=panel.hidden;
  const toggle=button(panel.hidden?'Porównaj wersje':'Ukryj porównanie',()=>{panel.hidden=!panel.hidden;toolbar.hidden=panel.hidden;if(panel.hidden){openComparisons.delete(key);if(!demo){comparison=null;stepView=null;chain=null;seq++;loading=false;stepLoading=false;chainLoading=false;viewTicket++;chainTicket++;body.replaceChildren()}}else openComparisons.add(key);toggle.textContent=panel.hidden?'Porównaj wersje':'Ukryj porównanie';toggle.setAttribute('aria-expanded',String(!panel.hidden));updateSplit(panel.closest('.article'));if(!panel.hidden)(scope==='individual'?ensureChain():ensure())});
  toggle.setAttribute('aria-expanded',String(!panel.hidden));panel.id='comparison-'+p.pageid;toolbar.id='comparison-toolbar-'+p.pageid;toggle.setAttribute('aria-controls',panel.id+' '+toolbar.id);
  const demo=data.demo;let comparison=p.comparison;let loading=false;let scope=partialScopes.has(key)?'individual':preferredScope(pref('view','visual')),pendingAnchor=null,chain=null,step=0,stepView=null,stepError='',stepLoading=false,chainLoading=false,seq=0,viewTicket=0,chainTicket=0;const query={pageid:p.pageid,rev:p.rev,stable:p.stable};
  toolbar.append(el('p',demo?'Fikcyjne fragmenty szkoleniowe – nie są treścią Wikipedii.':'Widok wizualny odtwarza bezpieczną strukturę MediaWiki. Szablony mogą pochodzić z aktualnych wersji; sprawdź też wikikod.','small muted'));
  if(!demo)toolbar.append(link('Pełne porównanie wizualne w Wikipedii ↗',`https://pl.wikipedia.org/w/index.php?oldid=${p.stable}&diff=${p.rev}&diffmode=visual`));
  const controls=el('div',null,'actions comparison-controls');const body=el('div');let mode=pref('view','visual');if(!['visual','code'].includes(mode)){mode='visual';setPref('view',mode)};
  const options=[['visual','Wizualny'],['code','Wikikod']];
  const buttons=options.map(([id,label])=>button(label,()=>{if(mode===id)return;pendingAnchor=scrollAnchor(panel);const individual=scope==='individual';mode=id;scope=individual?'individual':preferredScope(mode);setPref('view',id);schedulePrefetch();draw();if(scope==='individual'){if(!stepView?.[mode==='visual'?'visual_rows':'rows'])selectStep(step)}else ensure()}));buttons.forEach((b,i)=>b.dataset.view=options[i][0]);const articleUrl='https://pl.wikipedia.org/w/index.php?title='+encodeURIComponent(p.title.replaceAll(' ','_'))+(demo?'':'&oldid='+p.rev);const openArticle=link('Otwórz artykuł w nowej karcie ↗',articleUrl);openArticle.className='article-open-link';controls.append(...buttons,openArticle);const scopes=el('div',null,'actions comparison-scopes');const scopeOptions=[['fragments','Zmienione fragmenty'],['columns','Dwie kolumny'],['full','Cały artykuł'],['individual','Edycja po edycji']];const scopeButtons=scopeOptions.map(([id,label])=>button(label,()=>{scope=id;setPref('view.scope.'+mode,id);draw();if(id==='individual')ensureChain();else ensure()}));scopes.append(el('span','Zakres:','small muted'),...scopeButtons);toolbar.append(controls,scopes);panel.append(body);
  function cell(parts,line,side,changed){const c=el('div',null,'diff-cell '+(line===null?'diff-empty':changed?'diff-'+side:''));const number=el('span',line===null?'':String(line),'diff-num');number.setAttribute('aria-hidden','true');const text=el('div',null,'diff-text');for(const part of parts){if(part.changed){text.append(el(side==='old'?'del':'ins',part.text,'diff-mark'))}else{text.append(document.createTextNode(part.text))}}if(!parts.length&&line!==null)text.append(document.createTextNode(' '));c.append(number,text);return c}
  function visualLine(parts,side){const node=el('p',null,'visual-line');for(const part of parts)node.append(part.changed?el(side==='old'?'del':'ins',part.text,'visual-'+side):document.createTextNode(part.text));return node}
  function draw(){drawContent();if(pendingAnchor&&body.querySelector(comparisonAnchorSelector)){const a=pendingAnchor;pendingAnchor=null;requestAnimationFrame(()=>{if(panel.isConnected)restoreAnchor(panel,a)})}}
  function drawContent(){buttons.forEach((b,i)=>{const yes=options[i][0]===mode;b.classList.toggle('primary',yes);b.setAttribute('aria-pressed',String(yes))});scopeButtons.forEach((b,i)=>{b.hidden=scopeOptions[i][0]==='columns'&&mode!=='visual';const yes=scopeOptions[i][0]===scope;b.classList.toggle('primary',yes);b.setAttribute('aria-pressed',String(yes))});body.replaceChildren();let view=comparison,oldId=p.stable,newId=p.rev;
    if(scope==='individual'){
      if(!chain){body.append(el('p',chainLoading?'Pobieranie historii edycji…':stepError||'Wczytaj historię edycji.','muted'));if(!chainLoading)body.append(button('Pobierz historię',ensureChain));return}
      const item=chain[step];oldId=item.old;newId=item.new;const nav=el('div',null,'actions revision-nav');const prev=button('← Poprzednia edycja',()=>selectStep(step-1));prev.disabled=step===0;const next=button('Następna edycja →',()=>selectStep(step+1));next.disabled=step===chain.length-1;nav.append(prev,el('strong',`Edycja ${step+1} z ${chain.length}`),next);const remaining=chain.length-step-1;if(remaining&&canReview()){const part=el('div',null,'partial-review');const b=button('Przejrzyj tę i wcześniejsze edycje',async()=>{if(busy||!demo||!stepView)return;if(!window.confirm('Przejrzeć w demo do wersji '+newId+'? Pozostałe edycje nadal będą oczekiwać.'))return;const r=await pageAction(p,'accept_partial','Częściowo przejrzano w demo. Pozostałe edycje nadal oczekują.',{target_rev:newId});if(r&&data){const nextPage=data.pages.find(x=>x.pageid===p.pageid&&x.stable===r.stable);if(nextPage){const ck=`${nextPage.pageid}:${nextPage.stable}:${nextPage.rev}`;partialScopes.add(ck);expandedKey=pageKey(nextPage);currentKey=expandedKey;openComparisons.clear();openComparisons.add(ck);pageIndex=Math.floor(ordered.indexOf(expandedKey)/PAGE_SIZE);render();focusArticle(expandedKey)}}},'accept-action');b.disabled=!demo||!stepView;part.append(b,el('span',`Pozostałe edycje: ${remaining} (nadal nieprzejrzane).`+(demo?'':' Funkcja dostępna w demo.'),'small muted'));nav.append(part)}body.append(nav,el('p',`${item.author??'Autor niedostępny'} · ${stampPL(item.timestamp)} · ${item.delta==null?'Rozmiar niedostępny':(item.delta>0?'+':'')+item.delta+' B'}`,'small muted'),el('p',item.comment??'Opis edycji niedostępny','small'),el('p',`Wersje ${oldId} → ${newId}. Przyciski przejrzenia i wycofania dotyczą całego zakresu ${p.stable} → ${p.rev}.`,'small muted'));if(!demo)body.append(link('Porównaj tę edycję w Wikipedii ↗',`https://pl.wikipedia.org/w/index.php?oldid=${oldId}&diff=${newId}`));view=stepView;if(!view){body.append(el('p',stepLoading?'Pobieranie edycji…':stepError||'Porównanie nie zostało pobrane.','muted'));if(!stepLoading)body.append(button('Spróbuj ponownie',()=>selectStep(step)));return}
    }
    if(!view){body.append(el('p',loading?'Wczytywanie porównania…':'Porównanie nie zostało jeszcze pobrane.','muted'));return}
    if(mode==='visual'&&Array.isArray(view.visual_blocks)){
      const legend=el('p',null,'small diff-legend');legend.append(el('span','− usunięto / przed zmianą','legend-old'),el('span','+ dodano / po zmianie','legend-new'));body.append(legend,richComparison(view.visual_blocks,scope,oldId,newId));return;
    }
    const rows=mode==='visual'?view.visual_rows:view.rows;if(!rows){body.append(el('p','Pobieranie wybranego formatu…','muted'));return}const visible=rows.map((r,i)=>(scope==='full'||scope==='columns')||rows.slice(Math.max(0,i-2),i+3).some(x=>x.changed));
    const legend=el('p',null,'small diff-legend');legend.append(el('span','− usunięto','legend-old'),el('span','+ dodano','legend-new'));body.append(legend);
    if(mode==='visual'&&scope!=='full'&&scope!=='columns'){const art=el('div',null,'rendered-article');rows.forEach((r,i)=>{if(!visible[i]){if(i===0||visible[i-1])art.append(el('p','…','muted'));return}if(!r.changed){const t=r.new.map(x=>x.text).join('');if(t)art.append(el('p',t));return}if(r.old_line!==null&&r.old.some(x=>x.changed))art.append(visualLine(r.old,'old'));if(r.new_line!==null)art.append(visualLine(r.new,'new'))});body.append(art);return}
    const grid=el('div',null,'diff-grid'+(mode==='visual'?' full-visual':''));grid.append(el('div',`${scope==='individual'?'Przed edycją':'Wersja przejrzana'} · ${oldId}`,'diff-header'),el('div',`${scope==='individual'?'Po edycji':'Wersja nieprzejrzana'} · ${newId}`,'diff-header'));
    rows.forEach((r,i)=>{if(visible[i])grid.append(cell(r.old,r.old_line,'old',r.changed),cell(r.new,r.new_line,'new',r.changed));else if(i===0||visible[i-1])grid.append(el('div','…','diff-cell'),el('div','…','diff-cell'))});body.append(grid)
  }
  async function ensure(){const wanted=mode==='visual'?'visual_rows':'rows';if(comparison?.[wanted]||loading)return;loading=true;const requested=mode,ticket=++viewTicket;draw();try{const result=await request('/api/comparison?'+new URLSearchParams({...query,mode:requested}));if(ticket!==viewTicket)return;comparison={...comparison,...result};loading=false;draw();if(mode!==requested)ensure()}catch(e){if(ticket!==viewTicket)return;loading=false;if(scope!=='individual')body.replaceChildren(el('p',e.message,'notice error'),button('Spróbuj ponownie',ensure))}}
  async function ensureChain(){if(chainLoading)return;if(chain){if(!stepView&&!stepLoading)selectStep(step);return}chainLoading=true;stepError='';const ticket=++chainTicket;draw();try{const result=await request('/api/revisions?'+new URLSearchParams(query));if(ticket!==chainTicket)return;chain=result.revisions;if(!Array.isArray(chain)||!chain.length){chain=null;throw Error('Brak historii edycji.')}chainLoading=false;if(scope==='individual')selectStep(0)}catch(e){if(ticket!==chainTicket)return;chainLoading=false;stepError=e.message;if(scope==='individual')draw()}}
  async function selectStep(i){if(!chain||i<0||i>=chain.length)return;step=i;stepView=null;stepError='';stepLoading=true;const ticket=++seq;draw();try{const result=await request('/api/comparison?'+new URLSearchParams({...query,step:String(i),mode}));if(ticket!==seq)return;stepView=result}catch(e){if(ticket!==seq)return;stepError=e.message}finally{if(ticket===seq){stepLoading=false;if(scope==='individual')draw()}}}
  panel.isLoading=()=>loading||chainLoading||stepLoading;draw();if(!panel.hidden)(scope==='individual'?ensureChain():ensure());return {toggle,panel,toolbar}
}
const profileSkips=new Map();let skippedThisView=new Map();const changedPages=new Set();const randomRanks=new Map();
function pageKey(p){return `${p.pageid}:${p.rev}:${p.stable}`}
let currentKey=null,expandedKey=null,ordered=[],pageIndex=0;const PAGE_SIZE=40;
// Warm only the next 20 currently displayed comparisons, one request at a time.
let warmTimer=null,warmRun=0,warmSignature='',warmAbort=null;
function cancelPrefetch(){warmRun++;clearTimeout(warmTimer);warmAbort?.abort();warmAbort=null;warmSignature=''}
function schedulePrefetch(){
  if(!config?.server||data?.demo||!data?.pages||document.hidden)return;
  const cards=[...document.querySelectorAll('#pages .article')].map(c=>c.dataset.key),i=cards.indexOf(currentKey);
  const keys=cards.slice(Math.max(0,i+1),Math.max(0,i+1)+20),mode=pref('view','visual');
  const signature=JSON.stringify([currentKey,mode,keys]);if(signature===warmSignature)return;
  cancelPrefetch();warmSignature=signature;const run=warmRun;let index=0,attempt=0;
  function later(ms){if(run===warmRun)warmTimer=setTimeout(tick,ms)}
  async function tick(){
    if(run!==warmRun||index>=keys.length)return;
    if(document.hidden||busy||document.querySelector('dialog[open]')||cardFor(currentKey)?.querySelector('.comparison')?.isLoading?.()){later(2000);return}
    const p=data.pages.find(x=>pageKey(x)===keys[index]);if(!p){index++;later(100);return}
    const controller=new AbortController();warmAbort=controller;
    try{
      const x=await request('/api/prefetch',{method:'POST',headers:{'Content-Type':'application/json','X-WikiReview-Token':config.token},body:JSON.stringify({pageid:p.pageid,rev:p.rev,stable:p.stable,mode:p.kind==='redirect'?'code':mode}),signal:controller.signal});
      if(run!==warmRun)return;
      if(x.status==='busy'&&attempt++<2){later(3500);return}
    }catch(e){if(run!==warmRun)return}
    finally{if(warmAbort===controller)warmAbort=null}
    if(run===warmRun){index++;attempt=0;later(index<3?1200:5000)}
  }
  later(1600);
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)cancelPrefetch();else schedulePrefetch()});
function cardFor(key){return [...document.querySelectorAll('.article')].find(c=>c.dataset.key===key)}
// The rail only selects a card. It never submits a review decision.
function syncRail(rebuild=false){
  const rail=$('rail'), items=$('rail-items'), card=cardFor(expandedKey);
  rail.hidden=!card;
  if(rebuild){
    const rows=[...$('pages').querySelectorAll('.article')].map(entry=>{
      const key=entry.dataset.key;
      const row=button('',()=>{
        if(busy)return;
        focusArticle(key);
      },'rail-row');
      row.dataset.key=key;
      row.append(el('strong',entry.querySelector('.article-title').textContent));
      const info=[...entry.querySelectorAll('.summary-age,.summary-delta,.problem-warning')];
      row.append(el('small',info.map(x=>x.textContent).join(' · ')));
      return row;
    });
    items.replaceChildren(...rows);
    $('rail-title').textContent=newQueue?'Nowe strony':'Kolejka zmian';
  }
  if(!card)return;
  for(const row of items.children){
    if(row.dataset.key===expandedKey){
      row.setAttribute('aria-current','true');
      const y=row.getBoundingClientRect().top-items.getBoundingClientRect().top;
      if(y<0||y+row.offsetHeight>items.clientHeight)items.scrollTop+=y-12;
      if(items.scrollWidth>items.clientWidth){
        const x=row.getBoundingClientRect().left-items.getBoundingClientRect().left;
        if(x<0||x+row.offsetWidth>items.clientWidth)items.scrollLeft+=x;
      }
    }else row.removeAttribute('aria-current');
  }
}
function returnToList(){
  const card=cardFor(expandedKey);
  setExpanded(null);
  card?.querySelector('.article-toggle').focus({preventScroll:true});
  card?.scrollIntoView({block:'center'});
}
$('back-list').onclick=returnToList;
function setExpanded(key){
  const previous=expandedKey;expandedKey=key;
  for(const card of document.querySelectorAll('.article')){
    const open=card.dataset.key===key;const body=card.querySelector('.article-content');const tool=card.querySelector('.article-toolbar');const head=card.querySelector('.article-toggle');
    body.hidden=!open;tool.hidden=!open;card.querySelector('.review-actions').hidden=!open;head.setAttribute('aria-expanded',String(open));card.classList.toggle('expanded',open);updateSplit(card);
    if(open&&previous!==key){if(personalHelp&&!authorScope||focusedArticle){const reports=card.querySelector('.report-group');if(reports)reports.open=true}card.querySelector('.similarity-panel')?.start();const compare=card.querySelector('.comparison-toggle');if(compare?.getAttribute('aria-expanded')==='false')compare.click()}
    if(!open){card.querySelector('.similarity-panel')?.cancel();const compare=card.querySelector('.comparison-toggle');if(compare?.getAttribute('aria-expanded')==='true')compare.click();for(const d of card.querySelectorAll('details[open]'))d.open=false;for(const panel of card.querySelectorAll('.menu,.problem-prompt,.revert-panel'))panel.hidden=true;for(const b of card.querySelectorAll('[data-act=add],[data-act=revert]'))b.setAttribute('aria-expanded','false');}
  }
  for(const k of openComparisons){const [id,stable,rev]=k.split(':');if(`${id}:${rev}:${stable}`!==key)openComparisons.delete(k)}
  syncRail();
  collabExpanded(key);
}
function focusArticle(key,scroll=true){let card=cardFor(key);if(!card&&ordered.includes(key)){currentKey=key;expandedKey=key;const [id,rev,stable]=key.split(':');openComparisons.add(`${id}:${stable}:${rev}`);pageIndex=Math.floor(ordered.indexOf(key)/PAGE_SIZE);render();card=cardFor(key)}if(!card)return;currentKey=key;schedulePrefetch();document.querySelectorAll('.article').forEach(c=>c.classList.toggle('current',c===card));if(scroll){setExpanded(key);const toggle=card.querySelector('.comparison-toggle');if(toggle&&toggle.getAttribute('aria-expanded')==='false')toggle.click();card.focus({preventScroll:true});$('desk').scrollIntoView({block:'start'})}}
async function goGroup(page,last=false){if(busy||page<1)return;currentKey=null;expandedKey=null;openComparisons.clear();await load(false,false,{page,anchor:null});if(data&&ordered.length)focusArticle(ordered[last?ordered.length-1:0])}
function navigate(step){if(!ordered.length)return;const i=ordered.indexOf(currentKey);const j=i<0?0:i+step;if(j>=0&&j<ordered.length)focusArticle(ordered[j]);else if(data?.page_size){if(j<0&&data.offset>0)goGroup(serverPage-1,true);else if(j>=ordered.length&&data.offset+ordered.length<data.total)goGroup(serverPage+1)}}
async function pageAction(p,kind,success,extra={}){const key=pageKey(p),i=ordered.indexOf(key),next=ordered[i+1]||ordered[0];const advances=['accept','revert','skip','draft','ek','dnu','delete'].includes(kind)&&$('auto-next').checked;const paged=!!data?.page_size;const oldPage=serverPage;const after=ordered[i+1];const opts=paged&&advances?{page:oldPage,anchor:after||null}:{};const ok=await action({action:kind,pageid:p.pageid,rev:p.rev,stable:p.stable,...extra},success,opts);if(ok&&advances){if(paged){const target=after&&ordered.includes(after)?after:ordered[Math.min(Math.max(i,0),ordered.length-1)];if(target&&target!==key)focusArticle(target);else if(data?.offset+ordered.length<data?.total)await goGroup(serverPage+1);else if(ordered[0]&&ordered[0]!==key)focusArticle(ordered[0])}else if(next!==key)focusArticle(ordered.includes(next)?next:ordered[0])}return ok}
function renderStats(){for(const [id,path] of [['stats-link','/stats'],['help-link','/help'],['my-help-link','/my-help'],['about-link','/about'],['new-link','/new'],['later-link','/later'],['reports-link','/my-reports']]){const q=new URLSearchParams({limit:form.elements.limit.value});if(!config.server)q.set('actor',actor());$(id).href=path+'#'+q;}if(!config.server){$('home-link').href='/#'+new URLSearchParams({actor:actor()})}const n=data?.my_help_count;$('my-help-count').textContent=Number.isInteger(n)?' ('+n+')':'';collabNav();}

// Optional analysis, independent of basic reviewing. Only expanded cards request it.
function similarityPanel(p){
  const panel=el('div',null,'similarity-panel');panel.setAttribute('aria-live','polite');
  const content=el('div',null,'similarity-line small');panel.append(content);let timer=null,running=false,done=false;
  const show=(text,retry=false)=>{panel.classList.remove('similarity-match');content.replaceChildren(el('span',text,'muted'));if(retry)content.append(button(text.includes('nie analizowano')?'Sprawdź':'Ponów',()=>panel.start(true),'similarity-retry'))};
  show('Podobieństwo: nie analizowano',!$('auto-similarity').checked);
  panel.cancel=()=>{clearTimeout(timer);timer=null;done=false;show('Podobieństwo: nie analizowano',!$('auto-similarity').checked)};
  function details(x){const d=el('dialog',null,'wr-dialog similarity-dialog');d.setAttribute('aria-label','Szczegóły podobieństwa');d.append(el('strong',x.match?(x.match.exact?'Zgodny fragment wcześniejszej zmiany':'Podobieństwo do wycofanej zmiany'):'Wynik analizy podobieństwa'));
    if(x.match){d.append(el('p',`${x.match.direction==='removed'?'Ponowne usunięcie':'Ponowne dodanie'} fragmentu · ${x.match.exact?'zgodność tekstu po uproszczeniu zapisu':x.match.score+'% podobieństwa tekstowego'} · ${datePL(x.match.timestamp)}`,'small'));if(!data.demo){const links=el('div',null,'actions');links.append(link('Zobacz wcześniejsze wycofanie ↗',`https://pl.wikipedia.org/w/index.php?oldid=${x.match.parent}&diff=${x.match.revert}`),link('Zobacz obecne zmiany ↗',`https://pl.wikipedia.org/w/index.php?oldid=${p.stable}&diff=${p.rev}`));d.append(links)}else d.append(el('p','Fikcyjne dane demonstracyjne – bez odnośników do wersji.','small muted'));const fragments=el('div',null,'similarity-fragments');fragments.append(el('p','Obecna zmiana:','muted'),el('pre',x.match.current_fragment),el('p','Wcześniejsza wycofana zmiana:','muted'),el('pre',x.match.previous_fragment),el('p','Uproszczony zapis wikikodu; odstępy mogą różnić się od oryginału.','small muted'));d.append(fragments)}
    d.append(el('p','Sygnał automatyczny, nie zgłoszenie problemu ani dowód błędu.','small muted'),el('p',`Sprawdzono: ${x.checked} wcześniejszych oznaczonych wycofań z ostatnich 90 dni${x.complete?'':' · zakres niepełny'}.`,'small muted'),button('Zamknij',()=>d.close()));d.addEventListener('close',()=>d.remove(),{once:true});document.body.append(d);d.showModal();}
  panel.start=(force=false)=>{if(running||done&&!force)return;if(!force&&!$('auto-similarity').checked){show('Podobieństwo: nie analizowano',true);return}clearTimeout(timer);timer=setTimeout(async()=>{
    if(!panel.isConnected||expandedKey!==pageKey(p)||document.hidden)return;if(!force&&!$('auto-similarity').checked){show('Podobieństwo: nie analizowano',true);return}
    if(panel.closest('.article')?.querySelector('.comparison')?.isLoading?.()){panel.start(force);return}
    running=true;show('Sprawdzanie podobieństwa…');try{
      const x=await request('/api/similarity?'+new URLSearchParams({pageid:p.pageid,rev:p.rev,stable:p.stable}));if(!panel.isConnected||expandedKey!==pageKey(p))return;
      if(x.status==='busy'){show('Analiza chwilowo zajęta',true);return}
      if(x.match){panel.classList.add('similarity-match');content.replaceChildren(el('strong',x.match.exact?'⚠ Zgodny wycofany fragment':'⚠ Podobna wycofana zmiana'));}
      else show(x.status==='none'?'Brak dopasowań w próbce':'Analiza niepełna lub niedostępna',x.status!=='none');
      content.append(button('Szczegóły',()=>details(x),'similarity-details'));done=x.status!=='partial';
    }catch(e){if(panel.isConnected&&expandedKey===pageKey(p))show('Analiza niedostępna',true)}finally{running=false}
  },450)};return panel;
}
function newArticleView(p){
  const key=`${p.pageid}:${p.stable}:${p.rev}`,panel=el('section',null,'comparison comparison-scroll');panel.tabIndex=0;panel.setAttribute('aria-label','Przewijany podgląd artykułu');panel.hidden=expandedKey!==pageKey(p)||!openComparisons.has(key);panel.id='comparison-'+p.pageid;let mode=p.kind==='redirect'?'code':pref('view','visual'),loading=false,seq=0;const controls=el('div',null,'actions'),body=el('div');const toggle=button(panel.hidden?'Pokaż treść':'Ukryj podgląd',()=>{panel.hidden=!panel.hidden;toggle.textContent=panel.hidden?'Pokaż treść':'Ukryj podgląd';toggle.setAttribute('aria-expanded',String(!panel.hidden));updateSplit(panel.closest('.article'));if(panel.hidden){openComparisons.delete(key);seq++;loading=false;body.replaceChildren()}else{openComparisons.add(key);loadView()}});toggle.setAttribute('aria-expanded',String(!panel.hidden));toggle.setAttribute('aria-controls',panel.id);
  for(const [id,title] of [['visual','Wizualny'],['code','Wikikod']]){if(p.kind==='redirect')continue;const b=button(title,()=>{mode=id;setPref('view',id);schedulePrefetch();loadView()});b.dataset.view=id;controls.append(b)}
  panel.append(controls,body);if(data.demo)panel.prepend(el('p','Fikcyjne dane demonstracyjne.','small muted'));
  async function loadView(){const t=++seq;loading=true;body.replaceChildren(el('p','Pobieranie treści…','small muted'));for(const b of controls.querySelectorAll('button'))b.classList.toggle('primary',b.dataset.view===mode);try{const x=await request('/api/comparison?'+new URLSearchParams({pageid:p.pageid,rev:p.rev,stable:0,mode}));if(t!==seq)return;body.replaceChildren();if(x.redirect){const line=el('div',null,'actions');const target=x.redirect.target;line.append(el('span','→'));if(target)line.append(link(target,'https://pl.wikipedia.org/wiki/'+encodeURIComponent(target.split('#')[0])+(target.includes('#')?'#'+encodeURIComponent(target.split('#').slice(1).join('#')):'')));const status={exists:'Cel istnieje',missing:'Cel nie istnieje',double:'Podwójne przekierowanie',loop:'Pętla przekierowań',unknown:'Cel niezweryfikowany'};line.append(el('span',status[x.redirect.status]||'Nieznany stan',x.redirect.status==='exists'?'small muted':'problem-warning'));body.append(line);if(x.redirect.section_unchecked)body.append(el('p','Sekcja niezweryfikowana.','small muted'));const d=el('details');d.append(el('summary','Wikikod przekierowania'),el('pre',x.text,'new-code'));body.append(d)}else if(mode==='code')body.append(el('pre',x.text,'new-code'));else{const art=el('div',null,'rich-document rendered-article');if(Array.isArray(x.visual_tree)){for(const node of x.visual_tree)art.append(richNode(node,'new'))}else for(const line of String(x.visual||'').split('\n'))if(line)art.append(el('p',line));body.append(art)}}catch(e){if(t===seq)body.replaceChildren(el('p',e.message,'notice error'),button('Ponów',loadView))}finally{if(t===seq)loading=false}}
  panel.isLoading=()=>loading;if(!panel.hidden)loadView();return {toggle,panel};
}
function newHistoryPanel(p){const box=el('div',null,'similarity-panel');const line=el('div',null,'similarity-line small');box.append(line);let result=null,running=false;const labels={deleted:'Usuwany',draft:'W brudnopisie',returned:'Powrót z brudnopisu',restored:'Odtworzony'};const trigger=button('Sprawdź historię',()=>box.start(true),'similarity-details');line.append(el('span','Historia: nie sprawdzano','muted'),trigger);box.cancel=()=>{};box.start=async(force=false)=>{if(running||result&&!force)return;running=true;try{const x=await request('/api/new-history?'+new URLSearchParams({pageid:p.pageid,rev:p.rev,stable:0,refresh:force?'1':'0'}));if(!box.isConnected||expandedKey!==pageKey(p))return;result=x;line.replaceChildren(el('span',x.flags.length?'⚠ '+x.flags.map(k=>labels[k]+': '+x.events.filter(e=>e.kind===k).length).join(' · '):x.complete?'Brak znalezionych zdarzeń':'Brak zdarzeń w sprawdzonym zakresie',x.flags.length?'problem-warning':'muted'),button('Szczegóły',async()=>{const d=el('dialog',null,'wr-dialog');d.append(el('strong','Historia strony i tytułu'));let details=x;if(!data.demo){try{details=await request('/api/new-history?'+new URLSearchParams({pageid:p.pageid,rev:p.rev,stable:0,refresh:'1'}))}catch(e){d.append(el('p','Nie można zweryfikować opisów zdarzeń.','small muted'))}}for(const e of details.events){const r=el('p',`${datePL(e.date)} · ${labels[e.kind]} · ${e.comment||''}`,'small');if(e.id)r.append(document.createTextNode(' '),link('Rejestr ↗','https://pl.wikipedia.org/wiki/Specjalna:Rejestr?logid='+encodeURIComponent(e.id)));d.append(r)}d.append(el('p','Wynik nie dowodzi identyczności treści. '+(!x.complete?'Historia może być niepełna, zwłaszcza przenosiny pod innym tytułem.':''),'small muted'),button('Zamknij',()=>d.close()));d.addEventListener('close',()=>d.remove());document.body.append(d);d.showModal()},'similarity-details'))}catch(e){line.replaceChildren(el('span','Historia niedostępna','muted'),trigger)}finally{running=false}};return box}
// Workflow inspired by move-to-sandbox 9.1; independent implementation. See DRAFT_MOVE.md.
const draftTips={refs:"Uzupełnij źródła informacji w postaci [[Pomoc:Przypisy|przypisów]].",format:"Dostosuj zapis do [[Pomoc:Formatowanie tekstu|formatowania Wikipedii]].",categories:"Przyporządkuj hasło do odpowiednich [[Pomoc:Kategorie|kategorii]].",links:"Uzupełnij [[Wikipedia:Linki|linkowanie wewnętrzne]].",ency:"Uzasadnij encyklopedyczność zgodnie z [[WP:ENCY]].",translation:"Sprawdź i popraw jakość przekładu.",expand:"Uzupełnij brakujące informacje na podstawie źródeł.",style:"Dostosuj język do encyklopedycznego [[Pomoc:Styl – poradnik dla autorów|stylu]].",npov:"Zadbaj o [[WP:NPOV|neutralność]] opisu.",ai:"Sprawdź wszystkie informacje i źródła w związku z podejrzeniem użycia generatywnej SI."};
function draftQuickOptions(labels){return labels.map(([id,label])=>[id,label,draftTips[id]])}
function draftDecisionButton(p,title,key){
  const b=keyButton(title,key,()=>{
    const draftQuick=draftQuickOptions(config.draft_quick_labels);
    const d=el('dialog',null,'wr-dialog draft-move-dialog');d.setAttribute('aria-label','Przenieś do brudnopisu – symulacja');
    const author=p.authors?.length===1?p.authors[0]:'';
    const target=el('input');target.type='text';target.maxLength=255;target.value=`Wikipedysta:${author||'Brudnopis gościnny'}/${p.title}`;
    const summary=el('input');summary.type='text';summary.maxLength=500;summary.value='Artykuł należy dopracować';
    const advice=el('textarea');advice.rows=3;advice.maxLength=2000;advice.placeholder='Wskaż, co autor powinien poprawić';
    const message=el('textarea');message.rows=8;message.maxLength=4000;
    const label=(title,field)=>{const l=el('label',title);l.append(field);return l};
    const choices=el('div',null,'draft-quick');const selected=new Set();
    const err=el('p','','small');err.setAttribute('role','status');
    const confirm=button('Przenieś (symulacja)',async()=>{
      if(busy||confirm.disabled)return;confirm.disabled=true;err.textContent='';
      const ok=await pageAction(p,'draft','Zasymulowano przeniesienie do brudnopisu. Nie zmieniono Wikipedii ani nie wysłano wiadomości.',{reason:[...selected][0]||'custom',reasons:[...selected,...(advice.value.split('\n').some(line=>line.trim()&&!draftQuick.some(x=>line==='* '+x[2]))?['custom']:[])].filter((x,i,a)=>a.indexOf(x)===i),summary:summary.value.trim(),target:target.value.trim(),message:message.value.trim(),advice:advice.value.trim()});
      if(ok)d.close();else{err.textContent=$('message').textContent||'Nie zapisano decyzji.';validate()}
    },'primary');
    function template(){return `Cześć! Dziękuję za wkład w Wikipedię. Artykuł wymaga jeszcze dopracowania, dlatego został przeniesiony do [[${target.value.trim()}|brudnopisu]].

Przed ponowną publikacją proszę:
${advice.value.trim()}

W razie wątpliwości zajrzyj do [[Pomoc:Jak napisać nowy artykuł|poradnika]], [[Pomoc:Pytania nowicjuszy|pytań nowicjuszy]] lub skontaktuj się z [[Pomoc:Przewodnicy|przewodnikami]]. Po poprawkach możesz ponownie opublikować stronę, korzystając z [[Pomoc:Zmiana nazwy strony|przenoszenia]].

Pozdrawiam, ~~~~`}
    let lastGenerated='';
    function updateMessage(force=false){if(force||message.value===lastGenerated){lastGenerated=template();message.value=lastGenerated}validate()}
    function validate(){confirm.disabled=!(target.value.trim()&&summary.value.trim()&&advice.value.trim()&&message.value.includes(advice.value.trim())&&message.value.includes(target.value.trim()));}
    for(const [i,[id,t,tip]] of draftQuick.entries()){
      const c=keyButton(t,'ASDFGZXCVB'[i],()=>{const line='* '+tip;if(!advice.value.split('\n').includes(line)){advice.value+=(advice.value.trim()?'\n':'')+line;selected.add(id);c.classList.add('primary');updateMessage()}},'draft-quick-button');c.title=tip;choices.append(c);
    }
    advice.oninput=()=>{for(const [i,[id,,tip]] of draftQuick.entries()){const on=advice.value.split('\n').includes('* '+tip);choices.children[i].classList.toggle('primary',on);if(on)selected.add(id);else selected.delete(id)}updateMessage()};
    target.oninput=()=>updateMessage();summary.oninput=validate;message.oninput=validate;
    const rules=el('p',null,'small muted');rules.append('Sprawdź ',link('zasady przenoszenia do brudnopisu ↗','https://pl.wikipedia.org/wiki/Wikipedia:Zasady_przenoszenia_do_brudnopisu'),'.');
    const actions=el('div',null,'actions');actions.append(button('Anuluj',()=>d.close()),confirm);
    d.append(el('strong','Przenieś do brudnopisu – symulacja'),el('p','Autor artykułu: '+(author||'nieustalony (brudnopis gościnny)'),'small'),label('Docelowa nazwa artykułu',target),label('Krótkie uzasadnienie (opis przeniesienia)',summary),rules,choices,label('Zalecenia dla autora',advice),label('Wiadomość dla autora (edytowalna)',message),button('Odtwórz wiadomość z zaleceń',()=>{if(message.value===lastGenerated||window.confirm('Zastąpić ręcznie zmienioną wiadomość?'))updateMessage(true)}),el('p','Demo sprawdza kolizje z wcześniejszymi symulacjami. Docelowo: przeniesienie, uporządkowanie kategorii i szablonów, obsługa przekierowania oraz wiadomość na stronie dyskusji. Żadna z tych operacji nie jest wykonywana na Wikipedii.','small muted'),err,actions);
    d.addEventListener('keydown',e=>{if(!$('shortcuts').checked||e.repeat||e.isComposing||e.ctrlKey||e.altKey||e.metaKey||e.shiftKey||e.target.closest('textarea,input,select,[contenteditable]'))return;const c=[...choices.children].find(x=>x.dataset.shortcut===e.key.toLowerCase());if(c){e.preventDefault();c.click()}});
    d.addEventListener('close',()=>d.remove());document.body.append(d);d.showModal();updateMessage(true);
  },'revert-action');b.dataset.act='revert';b.disabled=!data.demo||p.demo_triage==='dnu';if(p.demo_triage==='dnu')b.title='Artykuł zgłoszono do DNU – decyzję podejmij w dyskusji.';return b;
}
// AjaxQuickDelete-inspired form; independent implementation, see DELETION.md.
function newDecisionButton(p,kind,title,key){
  if(kind==='draft')return draftDecisionButton(p,title,key);
  const b=keyButton(title,key,async()=>{
    const d=el('dialog',null,'wr-dialog draft-move-dialog');d.setAttribute('aria-label','Zgłaszanie do usunięcia – symulacja');
    const choices=el('div',null,'actions'),body=el('div'),status=el('p','','small muted');
    const opts=[...(p.demo_triage?[]:[['ek','Ekspresowe kasowanie','A'],['dnu','Dyskusja nad usunięciem','S']]),...(actor()==='Administrator demo'?[['delete','Usuń','D']]:[])];
    let selected='',info=null,ekReason='other';const note=el('textarea');note.rows=4;note.placeholder='Uzasadnienie (wymagane)';
    const typ=el('select');for(const [v,t] of [['article','Artykuł'],['bio','Biografia'],['technical','Technikalia']]){const o=el('option',t);o.value=v;typ.append(o)}
    const source=el('input');source.type='url';source.maxLength=1500;source.placeholder='https://…';const selectedProjects=new Set();
    const label=(title,field)=>{const l=el('label',title);l.append(field);return l};
    const confirm=button('Zatwierdź (symulacja)',async()=>{
      if(!selected||!note.value.trim()||busy)return;
      if(selected==='ek'&&source.value&&!source.checkValidity()){status.textContent='Podaj poprawny URL źródła.';return}
      if(selected==='delete'&&!window.confirm('Zasymulować bezpośrednie usunięcie?'))return;
      const ok=await pageAction(p,selected,'Zapisano decyzję w demo. Wikipedia nie została zmieniona.',{reason:selected,summary:note.value.trim(),ek_reason:ekReason,copyvio:source.value.trim(),request_type:typ.value,projects:[...selectedProjects]});if(ok)d.close();else status.textContent=$('message').textContent;
    },'revert-action');
    const validate=()=>{confirm.disabled=!selected||!note.value.trim()||note.value.length>note.maxLength};note.oninput=()=>{if(selected==='ek'&&ekReason!=='other'&&!note.value.toLowerCase().startsWith(ekReason))ekReason='other';validate()};
    function draw(){body.replaceChildren();if(!selected){validate();return}note.maxLength=selected==='dnu'?4000:500;
      if(selected==='ek'){
        const quick=el('div',null,'draft-quick');for(const r of info?.presets||[]){const c=button(r,()=>{ekReason=r;note.value=r;validate()});quick.append(c)}body.append(quick,label('Uzasadnienie EK',note),label('Źródło naruszenia praw autorskich (opcjonalnie)',source));
      }else if(selected==='dnu'){
        const insert=button('Wstaw „Sprawdź w źródłach”',()=>{const t='{{Sprawdź w źródłach|'+p.title+'}}';if(!note.value.includes(t))note.value+=(note.value?'\n':'')+t;validate()});const updateType=()=>{insert.hidden=typ.value==='technical'};typ.onchange=updateType;updateType();body.append(label('Uzasadnienie zgłoszenia',note),insert,el('p','Podpis i powiadomienie autora: symulacja.','small muted'),label('Rodzaj zgłoszenia',typ));
        const projects=el('div',null,'draft-quick');for(const t of info?.projects||[]){const c=button(t,()=>{if(selectedProjects.has(t))selectedProjects.delete(t);else selectedProjects.add(t);c.classList.toggle('primary',selectedProjects.has(t))});c.classList.toggle('primary',selectedProjects.has(t));projects.append(c)}body.append(el('p','Wikiprojekty do powiadomienia (demo)','small'),projects);
        const prev=el('details');prev.append(el('summary',info?'Poprzednie zgłoszenia ('+info.previous.length+')':'Poprzednie zgłoszenia – pobieranie'));for(const t of info?.previous||[]){prev.append(info.demo?el('span',t+' (fikcyjne)','small'):link(t,'https://pl.wikipedia.org/wiki/'+encodeURIComponent(t)),el('br'))}if(info?.previous.length)prev.append(button('Dodaj odnośniki do uzasadnienia',()=>{const text=': Poprzednie dyskusje: '+info.previous.map(t=>'[['+t+']]').join(', ');if(!note.value.includes(text))note.value=text+'\n'+note.value;validate()}));if(info&&!info.complete)prev.append(el('p','Wyniki niepełne.','small muted'));body.append(prev);
      }else body.append(label('Powód usunięcia',note));const plan=el('details');plan.append(el('summary','Plan operacji (bez zapisu w Wikipedii)'));const lines=selected==='dnu'?['Utworzenie podstrony w odpowiedniej części Poczekalni','Oznaczenie artykułu szablonem DNU','Dołączenie zgłoszenia do listy dyskusji','Powiadomienie autora i wybranych wikiprojektów']:selected==='ek'?['Wstawienie szablonu EK z powodem i opcjonalnym adresem źródła']:['Usunięcie strony po sprawdzeniu uprawnień i aktualnej wersji'];for(const line of lines)plan.append(el('p',line,'small'));body.append(plan);validate();
    }
    function select(id){selected=id;for(const c of choices.children)c.classList.toggle('primary',c.dataset.procedure===id);draw()}
    for(const [id,t,k] of opts){const c=keyButton(t,k,()=>select(id));c.dataset.procedure=id;choices.append(c)}
    const resolution=el('div',null,'actions');if(p.demo_triage&&actor()==='Administrator demo'){
      const sel=el('select');for(const [id,t] of (p.demo_triage==='ek'?[['untagged','Zdjęto EK'],['deleted','Usunięto'],['draft','Przeniesiono do brudnopisu'],['dnu','Przekazano do DNU'],['other','Inne'],['unknown','Nieustalone']]:[['left','Pozostawiono'],['deleted','Usunięto'],['draft','Przeniesiono do brudnopisu'],['other','Inne'],['unknown','Nieustalone']])){if(id==='draft'&&p.kind==='redirect')continue;const o=el('option',t);o.value=id;sel.append(o)}
      resolution.append(label('Symuluj rozstrzygnięcie poza WikiReview',sel),button('Zapisz wynik',async()=>{if(!window.confirm('Zasymulować rozstrzygnięcie?'))return;const ok=await action({action:'resolve_triage',pageid:p.pageid,rev:p.rev,stable:0,procedure:p.demo_triage,outcome:sel.value},'Zapisano wynik symulacji.');if(ok)d.close()}));
    }
    const rules=el('p',null,'small muted');rules.append(link('Zasady EK ↗','https://pl.wikipedia.org/wiki/Wikipedia:Ekspresowe_kasowanie'),' · ',link('Poczekalnia ↗','https://pl.wikipedia.org/wiki/Wikipedia:Poczekalnia'));
    d.append(el('strong','Zgłaszanie do usunięcia – symulacja'),choices,body,resolution,rules,status,el('p','Żadna operacja nie jest wykonywana na Wikipedii.','small muted'),confirm,button('Anuluj',()=>d.close()));
    d.addEventListener('keydown',e=>{if(!$('shortcuts').checked||e.repeat||e.isComposing||e.ctrlKey||e.altKey||e.metaKey||e.shiftKey||e.target.closest('textarea,input,select,[contenteditable]'))return;const c=[...choices.children].find(x=>x.dataset.shortcut===e.key.toLowerCase());if(c){e.preventDefault();c.click()}});d.addEventListener('close',()=>d.remove());document.body.append(d);d.showModal();validate();
    if(opts.length)select(opts[0][0]);try{info=await request('/api/deletion-form?'+new URLSearchParams({pageid:p.pageid,rev:p.rev,stable:0}));typ.value=info.type;if(d.isConnected)draw()}catch(e){status.textContent='Nie udało się pobrać danych formularza.'}
  },'revert-action');b.dataset.act='delete';b.disabled=!data.demo||(kind==='delete'&&p.demo_triage&&actor()!=='Administrator demo');return b;
}
function historySignals(p){const d=el('details',null,'history-signals');d.append(el('summary','Historia wycofań i znaczniki edycji'));const content=el('div');d.append(content);let loaded=false;d.ontoggle=async()=>{if(!d.open||loaded)return;loaded=true;content.replaceChildren(el('p','Pobieranie informacji…','small muted'));const q={pageid:p.pageid,rev:p.rev,stable:p.stable};try{const [h,t]=await Promise.allSettled([request('/api/signals?'+new URLSearchParams({...q,kind:'history'})),request('/api/signals?'+new URLSearchParams({...q,kind:'tags'}))]);content.replaceChildren();if(h.status==='fulfilled'){const x=h.value.history;content.append(el('p',`Ostatnie 30 dni: operacje wycofania: ${x.counts['30']} · edycje oznaczone jako wycofane: ${x.reverted30} · wycofania z opisem wskazującym wandalizm: ${x.vandalism30}.`,'small'),el('p',`Operacje wycofania: 7 dni: ${x.counts['7']} · 90 dni: ${x.counts['90']}.`,'small'));if(!x.complete)content.append(el('p','Historia częściowa (limit zapytań).','small muted'));if(data.demo)content.append(el('p','Fikcyjne dane demonstracyjne.','small muted'));else{for(const r of x.entries)content.append(link(`${datePL(r.timestamp)} · wycofanie${r.vandalism?' (opis wskazuje wandalizm)':''} ↗`,`https://pl.wikipedia.org/w/index.php?diff=${r.rev}`),document.createTextNode(' '));content.append(link('Pełna historia ↗','https://pl.wikipedia.org/w/index.php?title='+encodeURIComponent(p.title)+'&action=history'))}}else content.append(el('p','Historia niedostępna: '+h.reason.message,'small muted'));if(t.status==='fulfilled')content.append(el('p','Znaczniki nieprzejrzanych edycji: '+(t.value.tags.map(x=>tagLabels[x]||x).join(', ')||'brak'),'small'));else content.append(el('p','Znaczniki niedostępne: '+t.reason.message,'small muted'));content.append(el('p','Wycofanie nie oznacza automatycznie wandalizmu.','small muted'));if(h.status!=='fulfilled'||t.status!=='fulfilled')loaded=false}catch(e){content.replaceChildren(el('p',e.message,'small muted'));loaded=false}};return d}
function renderAuthorScope(){const panel=$('author-scope');panel.replaceChildren();panel.hidden=!authorScope;if(!authorScope)return;const back=button('← Wróć do poprzedniej kolejki',()=>{if(busy)return;const prev=authorScope;authorScope=null;currentKey=prev.key;expandedKey=prev.key;openComparisons.clear();const [id,rev,stable]=prev.key.split(':');openComparisons.add(`${id}:${stable}:${rev}`);renderAuthorScope();load()});panel.append(el('strong','Pozostałe artykuły autora: '+authorScope.name),back);if(data&&!data.author_complete)panel.append(el('p','Wyniki częściowe: osiągnięto limit zapytań lub historia wersji jest niepełna.','small muted'));if(data&&!data.full_queue&&!data.demo)panel.append(el('p','Wyniki obejmują tylko pobraną próbkę. Aby sprawdzić pełną kolejkę, wybierz zakres „Cała kolejka”.','small muted'))}
function startAuthorScope(name,p){if(busy)return;serverPage=1;const prev=authorScope;authorScope={name,pageid:p.pageid,key:prev?.key||pageKey(p)};currentKey=null;expandedKey=null;openComparisons.clear();renderAuthorScope();load()}
function authorControl(p){const box=el('div',null,'author-control');const choices=el('div',null,'author-choices');choices.hidden=true;const trigger=button('Pozostałe zmiany tego autora',async()=>{if(busy||trigger.disabled)return;if(!choices.hidden){choices.hidden=true;trigger.setAttribute('aria-expanded','false');return}trigger.disabled=true;try{const m=data.demo?p:await request('/api/details?'+new URLSearchParams({pageid:p.pageid,rev:p.rev,stable:p.stable}));if(!box.isConnected||expandedKey!==pageKey(p))return;const authors=m.authors||[];if(authors.length===1&&m.complete&&!m.authors_hidden){startAuthorScope(authors[0],p);return}choices.replaceChildren(el('p',authors.length?'Wybierz autora nieprzejrzanych edycji:':'Brak dostępnych publicznych nazw autorów.','small muted'));for(const name of authors)choices.append(button(name,()=>startAuthorScope(name,p)));if(!m.complete||m.authors_hidden)choices.append(el('p','Lista autorów może być niepełna.','small muted'));choices.hidden=false;trigger.setAttribute('aria-expanded','true')}catch(e){msg(e.message,true)}finally{trigger.disabled=false}},'author-search');trigger.setAttribute('aria-expanded','false');box.append(trigger,choices);return box}
function render(){
  const list=[...data.pages];
  $('start-review').hidden=!list.length;
  const count=[...$('advanced').querySelectorAll('[name]')].filter(x=>x.value!==(x.tagName==='SELECT'?[...x.options].find(o=>o.defaultSelected)?.value??x.options[0].value:x.defaultValue)).length;
  $('extra-count').textContent=count?' ('+count+')':'';
const n=p=>p.reports.filter(r=>r.status==='open').reduce((s,r)=>s+r.confirmations.length,0);const sort=$('sort').value;if(sort==='random')for(const p of list)if(!randomRanks.has(pageKey(p)))randomRanks.set(pageKey(p),Math.random());
  if(!data.page_size)list.sort((a,b)=>Number(skippedThisView.has(pageKey(a)))-Number(skippedThisView.has(pageKey(b)))||(sort==='random'?randomRanks.get(pageKey(a))-randomRanks.get(pageKey(b)):sort==='alpha'?a.title.localeCompare(b.title,'pl'):sort==='category'?(a.categories[0]||'').localeCompare(b.categories[0]||'','pl'):sort==='skipped'?(b.skip_count||0)-(a.skip_count||0)||a.since.localeCompare(b.since):sort==='confirmed'?n(b)-n(a)||a.since.localeCompare(b.since):sort==='new'?b.since.localeCompare(a.since):a.since.localeCompare(b.since)));
  $('summary').textContent=(customHelpActive?'Problem: '+(config.reasons[helpQueue[2].reason]||helpQueue[2].reason)+' · min. potwierdzeń: '+(helpParams.get('confirm')||'0')+' · ':'')+`Pasuje ${data.total??list.length} z ${data.loaded} pobranych artykułów${data.demo?' · fikcyjne dane':data.full_queue?' · pełna kolejka':' · próbka'}${data.snapshot_at?' · stan z '+stampPL(data.snapshot_at*1000):''}`;
  $('demo-controls').hidden=!data.demo||!canReview();
  if(data.demo){const d=data.demo_decisions;$('demo-summary').textContent=`Demo: przejrzano ${d.accept} · wycofano ${d.revert} · inne decyzje ${data.demo_triaged||0}`;$('reset-demo').disabled=!(d.accept+d.revert+(data.demo_triaged||0))}
  ordered=list.map(pageKey);if(!ordered.includes(expandedKey)){expandedKey=null;openComparisons.clear()}if(!ordered.includes(currentKey))currentKey=ordered[0]||null;const target=$('pages');const reportsOpen=!!cardFor(expandedKey)?.querySelector('.report-group[open]');target.replaceChildren();if(!list.length)target.append(el('p',focusedArticle?'Artykuł nie znajduje się w dostępnej kolejce. Wróć do pełnej kolejki lub sprawdź Wikipedię.':personalLater?'Brak zapisanych stron w pobranej kolejce.':personalHelp&&!authorScope?(data.my_help_count?'Żaden z oczekujących artykułów nie znajduje się w pobranej kolejce.':'Nie ma artykułów czekających na Twoją pomoc.'):authorScope?'Nie znaleziono pozostałych artykułów autora w dostępnych wynikach.':'Brak wyników w kolejce. Zmień filtry lub przywróć artykuły demo.'));
  const paged=!!data.page_size;pageIndex=paged?Math.floor(data.offset/PAGE_SIZE):currentKey?Math.floor(ordered.indexOf(currentKey)/PAGE_SIZE):0;const start=pageIndex*PAGE_SIZE;const visible=paged?list:list.slice(start,start+PAGE_SIZE);if(expandedKey&&!visible.some(p=>pageKey(p)===expandedKey)){expandedKey=null;openComparisons.clear()}const pagination=$('pagination');pagination.replaceChildren();const total=data.total??list.length;if(total>PAGE_SIZE){const prev=button('Poprzednia grupa',()=>paged?goGroup(serverPage-1):focusArticle(ordered[Math.max(0,start-PAGE_SIZE)]));prev.disabled=start===0;const next=button('Następna grupa',()=>{if(window.confirm('Przejść do kolejnej grupy bez rejestrowania pominięć? To przegląd listy, nie decyzja redaktora.')){if(paged)goGroup(serverPage+1);else focusArticle(ordered[start+PAGE_SIZE])}});next.disabled=start+PAGE_SIZE>=total;pagination.append(prev,el('span',`${start+1}–${Math.min(start+PAGE_SIZE,total)} z ${total}`,'small muted'),next)}
  for(const p of visible){
    const card=el('article',null,'article');card.tabIndex=-1;card.dataset.key=pageKey(p);card.classList.toggle('current',currentKey===pageKey(p));card.addEventListener('pointerdown',()=>focusArticle(pageKey(p),false));card.addEventListener('focusin',()=>focusArticle(pageKey(p),false));const keyForCard=pageKey(p);const open=expandedKey===keyForCard;card.classList.toggle('expanded',open);
    const problems=p.reports.filter(r=>r.status==='open');const days=Math.max(0,Math.floor((Date.now()-new Date(p.since))/86400000));
    const h=el('h2',null,'article-heading');const head=button('',e=>{focusArticle(keyForCard,false);setExpanded(expandedKey===keyForCard?null:keyForCard);if(expandedKey===keyForCard){
      card.focus({preventScroll:true});$('desk').scrollIntoView({block:'start'});
    }else head.scrollIntoView({block:'center'})},'article-toggle');head.setAttribute('aria-expanded',String(open));head.setAttribute('aria-controls','article-body-'+p.pageid+' article-toolbar-'+p.pageid);
    const title=el('span',p.title,'article-title');if(p.quality){const a=el('span',p.quality==='anm'?'★ AnM':'★ DA','award '+p.quality);a.title=p.quality==='anm'?'Artykuł na Medal':'Dobry Artykuł';title.append(a)}head.append(title);const summary=el('span',null,'article-summary');const delta=el('span',p.delta==null?'Zmiana: –':`${p.delta>0?'+':''}${p.delta} B`,'summary-delta');summary.append(el('span',`${days} dni`,'summary-age'),delta);summary.firstChild.title=(p.age_proxy?'Od ostatniej edycji (nie od utworzenia): ':'Od ')+datePL(p.since);if(!p.stable){delta.textContent=`${p.length} B`;if(p.age_proxy)summary.firstChild.textContent=`≥ ${days} dni`;} 
    if(p.skip_count)summary.append(el('span',`Pominięcia: ${p.skip_count}`,'summary-skips'));
    if(problems.length){const warning=el('span',null,'problem-warning');const icon=el('span','!','warning-icon');icon.setAttribute('aria-hidden','true');warning.append(icon,el('span',`Problemy: ${problems.length}`));warning.title=problems.map(r=>config.reasons[r.reason]).join(' · ');summary.append(warning)}
    const own=personalHelp&&!authorScope?[...p.reports,...p.previous_reports].filter(r=>(r.help_requests||[]).some(x=>x.mine)):[];if(own.length)summary.append(el('span',`Pomoc: ${own.length}`,'summary-help'))
    if(p.demo_triage)summary.append(el('span',p.demo_triage==='ek'?'EK (demo)':'DNU (demo)','problem-warning'));if(changedPages.has(keyForCard))summary.append(el('span','Nowa wersja','problem-warning'));
    summary.append(el('span',p.saved_later?'Na później':'','later-mark'),el('span','','presence-mark'));if(p.later_changed&&personalLater)summary.append(el('span','Nowa wersja od zapisania','problem-warning'));const arrow=el('span','', 'article-chevron');arrow.setAttribute('aria-hidden','true');head.append(summary,el('span','Sprawdź','inspect'),arrow);h.append(head);if(own.length){const dismiss=button('Wykreśl mnie',()=>{if(own.length>1&&!window.confirm('Wykreślić się ze wszystkich '+own.length+' próśb przy tym artykule?'))return;action({action:'help_dismiss_page',pageid:p.pageid},'Usunięto prośby przy tym artykule z Twojej kolejki.')},'dismiss-page');dismiss.title='Wykreśl się ze wszystkich próśb przy tym artykule';h.append(dismiss)}const sticky=el('div',null,'article-sticky');sticky.append(h);card.append(sticky);
    const tool=el('div',null,'article-body article-toolbar');tool.id='article-toolbar-'+p.pageid;tool.hidden=!open;sticky.append(tool);card.append(makeSplitter(card));
    const body=el('div',null,'article-body article-content');body.id='article-body-'+p.pageid;body.hidden=!open;card.append(body);
    const top=el('div',null,'article-top');const info=el('div',null,'article-info');const aside=el('div',null,'article-aside');aside.append(authorControl(p));top.append(info,aside);tool.append(top);const cats=el('div',null,'chips');for(const c of p.categories)cats.append(personalHelp?el('span',c.replace('Kategoria:',''),'chip'):button(c.replace('Kategoria:',''),()=>{form.elements.category.value=c;manual()},'chip'));info.append(cats);
    const metrics=el('div',null,'article-metrics');function fillMeta(m){delta.textContent=!p.stable?`${p.length} B`:m.delta==null?'Zmiana: –':`${m.delta>0?'+':''}${m.delta} B`;metrics.replaceChildren(el('span',!p.stable?`Rozmiar: ${p.length} B`:m.delta==null?'Rozmiar zmiany: –':`Zmiana: ${m.delta>0?'+':''}${m.delta} B`),el('span',`Edycje: ${m.edit_count??'–'}`),el('span',`Autorzy: ${m.author_count??'–'}`),el('span',`${p.age_proxy?'Ostatnia edycja':'Oczekuje od'}: ${datePL(p.since)}`));}fillMeta(p);if(!data.demo){const details=button('Pobierz szczegóły',async()=>{details.disabled=true;try{const m=await request('/api/details?'+new URLSearchParams({pageid:p.pageid,rev:p.rev,stable:p.stable}));fillMeta(m);if(m.created)metrics.append(el('span','Pierwsza dostępna edycja: '+datePL(m.created),'small muted'));if(m.authors?.length)metrics.append(el('span','Autorzy zmian: '+m.authors.join(', ')+(m.authors_hidden?' (część ukryta)':'')+(!m.complete?' (lista niepełna)':''),'small muted'))}catch(e){msg(e.message,true);details.disabled=false}});metrics.append(details)}info.append(metrics);if(!p.stable){metrics.append(el('span',p.age_proxy?'Wiek od ostatniej edycji (minimum)':'Brak wersji przejrzanej','small muted'));}const actions=el('div',null,'actions review-actions');
    const wiki='https://pl.wikipedia.org/w/index.php?title='+encodeURIComponent(p.title.replaceAll(' ','_'));const nav=el('div',null,'actions article-links');nav.append(link('Artykuł ↗',data.demo?wiki:wiki+'&oldid='+p.rev),link('Popraw artykuł ↗',wiki+'&action=edit'));if(data.demo)nav.append(el('span','Odnośniki do prawdziwego artykułu, nie do fikcyjnych wersji.','small muted'));info.append(nav);if(p.stable)info.append(historySignals(p));const similarity=p.stable?similarityPanel(p):newHistoryPanel(p);aside.append(similarity);if(p.stable)aside.append(structurePanel(p));if(personalHelp&&!authorScope)tool.append(personalRequestStrip(p));
    if(!data.demo&&p.stable)actions.append(link('Porównaj wersje ↗',`https://pl.wikipedia.org/w/index.php?oldid=${p.stable}&diff=${p.rev}`));
    const demoDiff=p.stable?articleComparison(p):newArticleView(p);if(demoDiff){demoDiff.toggle.classList.add('comparison-toggle');actions.append(demoDiff.toggle)}
    const menu=el('div',null,'menu');menu.hidden=true;const problemPrompt=el('div',null,'problem-prompt');problemPrompt.hidden=true;const revertPanel=el('div',null,'revert-panel');revertPanel.hidden=true;
    const accept=keyButton('Przejrzyj','A',()=>pageAction(p,'accept','Przejrzano wersję w demo. Wikipedia nie została zmieniona.'),'accept-action');
    const acceptOpen=keyButton('Przejrzyj i przejdź do artykułu','S',async()=>{
      if(busy||!data?.demo)return;
      // Reserve a tab during the click to avoid popup blocking; navigate only after success.
      let tab=null;try{tab=window.open('about:blank','_blank');if(tab)tab.opener=null}catch(e){}
      const ok=await pageAction(p,'accept','Przejrzano wersję w demo. Wikipedia nie została zmieniona.');
      if(!ok){if(tab&&!tab.closed)tab.close();return}
      if(tab&&!tab.closed){try{tab.location.href=wiki;return}catch(e){tab.close()}}
      // A blocked or manually closed tab must not cause another review operation.
      if(data)msg('Przejrzano wersję w demo. Otwórz artykuł za pomocą odnośnika.');
      $('message').append(link('Przejdź do artykułu ↗',wiki));
    },'accept-action');acceptOpen.dataset.act='accept-open';
    const revert=keyButton('Wycofaj','D',()=>{revertPanel.hidden=!revertPanel.hidden;resetRevertReason();menu.hidden=true;problemPrompt.hidden=true;add.setAttribute('aria-expanded','false');revert.setAttribute('aria-expanded',String(!revertPanel.hidden))},'revert-action');revert.setAttribute('aria-expanded','false');
    if(!data.demo){accept.disabled=true;acceptOpen.disabled=true;revert.disabled=true;accept.title=acceptOpen.title=revert.title='Dostępne tylko w demo. W trybie rzeczywistym użyj porównania wersji w Wikipedii.'}
    const add=keyButton('Zgłoś problem','F',()=>{menu.hidden=!(menu.hidden&&problemPrompt.hidden);problemPrompt.hidden=true;revertPanel.hidden=true;revert.setAttribute('aria-expanded','false');add.setAttribute('aria-expanded',String(!menu.hidden))},'add-problem');add.setAttribute('aria-expanded','false');
    const key=pageKey(p);const skip=keyButton(skippedThisView.has(key)?'Pominięto':'Pomiń','Spacja',async()=>{if(busy||skippedThisView.has(key))return;skippedThisView.set(key,null);const ok=await pageAction(p,'skip','Pominięto bez nowego zgłoszenia. Zwiększono zbiorczy licznik.');if(!ok){skippedThisView.delete(key);if(data)render()}});skip.disabled=skippedThisView.has(key);
    accept.dataset.act='accept';revert.dataset.act='revert';add.dataset.act='add';skip.dataset.act='skip';if(canReview()){if(p.stable)actions.append(accept,acceptOpen,revert,add,skip);else{actions.append(accept,acceptOpen);if(p.kind!=='redirect')actions.append(newDecisionButton(p,'draft','Do brudnopisu','D'));actions.append(newDecisionButton(p,'delete','Do usunięcia','G'),add,skip);}}if(canReview()&&skippedThisView.get(key))actions.append(button('Cofnij pominięcie',async()=>{if(busy)return;const ok=await pageAction(p,'undo_skip','Cofnięto pominięcie.',{undo_token:skippedThisView.get(key)});}));if(!data.demo)for(const b of [accept,acceptOpen,revert,...actions.querySelectorAll('[data-act=delete],[data-act=revert]')])b.hidden=true;
    const more=el('details',null,'more-actions');more.append(el('summary','Więcej'));
    if(data.demo&&acceptOpen.parentNode===actions)more.append(acceptOpen);
    actions.append(laterButton(p));
    if(canReview())actions.append(add);
    if(more.childElementCount>1)actions.append(more);
    actions.hidden=!open;
    card.append(actions);
    if(!canReview())tool.append(el('p','Tryb odczytu – działania na zgłoszeniach tylko dla redaktorów.','small muted'));else if(!data.demo)tool.append(el('p','Aby oznaczyć wersję jako przejrzaną lub wycofać edycję, otwórz Wikipedię.','small muted'));
    menu.append(el('p','Co wymaga sprawdzenia? Inni redaktorzy zobaczą zgłoszenie w WikiReview. Treść artykułu pozostanie bez zmian.','problem-guide'));
    for(const [id,title] of Object.entries(config.reasons)){const existing=p.reports.find(r=>r.reason===id&&r.status==='open');const b=keyButton(title,problemKeys[id],()=>{if(busy)return;menu.hidden=true;problemPrompt.hidden=false;problemPrompt.replaceChildren(el('p','Wybrano: '+title,'small muted'),el('strong','Czy chcesz poinformować autora edycji?'));const choices=el('div',null,'actions');async function save(notify){if(busy)return;const demo=data.demo;const ok=await pageAction(p,'report','Zapisano: '+title,{reason:id});if(ok){closeAuthorDraft();if(notify)showAuthorDraft(p,title,demo)}}choices.append(button('Tak',()=>save(true),'add-problem'),button('Nie',()=>save(false)),button('Anuluj',()=>{problemPrompt.hidden=true;add.setAttribute('aria-expanded','false');add.focus()}));problemPrompt.append(choices);choices.firstChild.focus()});b.disabled=existing?.status==='open';menu.append(b)}
    revertPanel.append(el('strong','Powód wycofania (symulacja)'));
    const reasonTiles=el('div',null,'reason-tiles');reasonTiles.setAttribute('role','group');reasonTiles.setAttribute('aria-label','Powód wycofania');let selectedReason='';const reasonButtons=[];const prefix=revertPrefix(p.edit_count,p.stable);const summaryBox=el('div',null,'revert-summary');summaryBox.hidden=true;const summaryLabel=el('label','Opis edycji (możesz go zmienić)');const summaryInput=el('textarea');summaryInput.rows=2;summaryInput.maxLength=500;summaryInput.id='revert-summary-'+p.pageid;summaryLabel.htmlFor=summaryInput.id;const summaryCount=el('span',null,'small muted');summaryBox.append(summaryLabel,summaryInput,summaryCount);
    const confirm=button('Potwierdź wycofanie',()=>{if(confirm.disabled||busy)return;return pageAction(p,'revert','Wycofano wersję w demo. Wikipedia nie została zmieniona.',{reason:selectedReason,summary:summaryInput.value.trim()})},'revert-action');confirm.disabled=true;
    function validateSummary(){const value=summaryInput.value.trim();confirm.disabled=!selectedReason||!value||value===prefix.trim()||value.length>500;summaryCount.textContent=`${summaryInput.value.length}/500 znaków`};summaryInput.oninput=validateSummary;
    function resetRevertReason(){selectedReason='';summaryInput.value='';summaryBox.hidden=true;confirm.disabled=true;for(const b of reasonButtons){b.classList.remove('reason-selected');b.setAttribute('aria-pressed','false')}}
    for(const [id,title] of Object.entries(config.revert_reasons||{})){const b=keyButton(title,revertKeys[id],()=>{selectedReason=id;for(const tile of reasonButtons){const selected=tile.dataset.reason===id;tile.classList.toggle('reason-selected',selected);tile.setAttribute('aria-pressed',String(selected))}summaryBox.hidden=false;summaryInput.value=prefix+(id==='other'?'':(id==='gen_si'?'Gen SI':title.toLocaleLowerCase('pl'))+'.');validateSummary()});b.dataset.reason=id;b.setAttribute('aria-pressed','false');reasonButtons.push(b);reasonTiles.append(b)}
    const revertControls=el('div',null,'actions');revertControls.append(confirm,button('Anuluj',()=>{revertPanel.hidden=true;resetRevertReason();revert.setAttribute('aria-expanded','false');revert.focus()}));
    revertPanel.append(reasonTiles,summaryBox,el('p',`Symulowane wycofanie: wersja ${p.rev} → ${p.stable}. Nie edytuje Wikipedii.`,'small muted'),revertControls);
    const drawer=el('aside',null,'report-drawer');
    drawer.append(button('Zamknij ×',()=>{
      menu.hidden=problemPrompt.hidden=true;
      add.setAttribute('aria-expanded','false');add.focus();
    }),el('strong','Zgłoś problem'),menu,problemPrompt);
    card.append(drawer);
    tool.append(revertPanel);if(demoDiff){if(demoDiff.toolbar)tool.append(demoDiff.toolbar);body.append(demoDiff.panel)}
    if(p.reports.length||p.previous_reports.length){const reports=el('details',null,'reports report-group');const title=problems.length?`Aktywne problemy: ${problems.length} · ${problems.map(r=>config.reasons[r.reason]).join(', ')}`:'Historia zgłoszeń';reports.open=open&&(reportsOpen||personalHelp&&!authorScope);reports.append(el('summary',title));for(const r of p.reports)reports.append(report(r));if(p.previous_reports.length){const d=el('details');d.append(el('summary',`Zgłoszenia dotyczące innych wersji (${p.previous_reports.length})`));for(const r of p.previous_reports){d.append(el('p',`${config.reasons[r.reason]} · wersje ${r.stable} → ${r.rev} · nie przeniesiono automatycznie`));if(personalHelp&&(r.help_requests||[]).some(x=>x.mine)){d.open=true;d.append(report(r))}else d.append(history(r))}reports.append(d)}tool.append(reports)}target.append(card);updateSplit(card);if(open){similarity.start?.();card.querySelector('.structure-panel')?.start?.()}
  }
  syncRail(true);
  schedulePrefetch();
}
for(const [id,d] of [['auto-next','1'],['shortcuts','0'],['dark','0'],['auto-sync','1'],['auto-similarity','1']]){const c=$(id);c.checked=pref(id,d)==='1';c.onchange=()=>{setPref(id,c.checked?'1':'0');document.body.classList.toggle('dark',$('dark').checked);$('keyboard-help').hidden=!$('shortcuts').checked;if(id==='auto-similarity'){const panel=cardFor(expandedKey)?.querySelector('.similarity-panel');if(c.checked)panel?.start();else panel?.cancel()}}}document.body.classList.toggle('dark',$('dark').checked);$('keyboard-help').hidden=!$('shortcuts').checked;
if(newQueue){$('new-link').setAttribute('aria-current','page');form.elements.size.parentElement.firstChild.textContent='Rozmiar strony';$('main-title').textContent='Nowe artykuły';$('main-intro').textContent='Strony bez wersji przejrzanej. W trybie rzeczywistym wiek oznacza co najmniej czas od ostatniej edycji; działania edycyjne tylko w demo.';$('new-tabs').hidden=false;function chooseNew(kind){if(busy)return;newKind=kind;serverPage=1;currentKey=null;expandedKey=null;openComparisons.clear();$('new-articles').classList.toggle('primary',kind==='new');$('new-redirects').classList.toggle('primary',kind==='redirect');load(false,false,{page:1,anchor:null})} $('new-articles').classList.toggle('primary',newKind==='new');$('new-redirects').classList.toggle('primary',newKind==='redirect');$('new-articles').onclick=()=>chooseNew('new');$('new-redirects').onclick=()=>chooseNew('redirect');$('auto-similarity').closest('label').hidden=true;for(const k of ['history','similarity'])form.elements[k].closest('label').hidden=true; $('keyboard-help').textContent='A – przejrzyj, S – przejrzyj i przejdź do artykułu, D – do brudnopisu, G – do usunięcia, F – dodaj problem, Spacja – pomiń, V/K – wizualny/wikikod, Esc – zamknij.';}
if(personalHelp){document.body.classList.add('personal-help');$('main-title').textContent='Czekające na Twoją pomoc';$('main-intro').textContent='Dobrowolne prośby przy aktywnych zgłoszeniach. Otwarcie lub pominięcie artykułu nie usuwa prośby.';$('personal-help-bar').hidden=false;const controls=$('personal-help-bar').firstElementChild;const limitField=form.elements.limit;limitField.setAttribute('form','filters');controls.insertBefore(limitField.parentElement,$('personal-help-refresh'));controls.insertBefore($('sort').parentElement,$('personal-help-refresh'));limitField.onchange=()=>{serverPage=1;currentKey=null;expandedKey=null;load(false,false,{page:1,anchor:null})};$('personal-help-refresh').onclick=()=>load(true);$('help-preference').onchange=async()=>{const enabled=$('help-preference').checked;if(!enabled&&!window.confirm('Wyłączyć nowe prośby i wykreślić się ze wszystkich dotychczasowych?')){$('help-preference').checked=true;return}const ok=await action({action:'help_preference',enabled},'Zapisano ustawienie próśb o pomoc.');if(!ok)$('help-preference').checked=!enabled};}
$('previous').onclick=()=>navigate(-1);
// Contextual shortcuts: panel choices take precedence over article actions.
document.addEventListener('keydown',e=>{
  if(e.defaultPrevented||document.querySelector('dialog[open]')||!$('shortcuts').checked||busy||e.repeat||e.isComposing||e.ctrlKey||e.altKey||e.metaKey||e.shiftKey)return;
  const c=cardFor(currentKey);if(!c)return;const k=e.key.toLowerCase();const target=e.target;
  if(k==='escape'){
    const panels=[...c.querySelectorAll('.menu,.problem-prompt,.revert-panel')];if(!panels.some(x=>!x.hidden))return;
    e.preventDefault();for(const x of panels)x.hidden=true;for(const b of c.querySelectorAll('[data-act=add],[data-act=revert]'))b.setAttribute('aria-expanded','false');c.focus({preventScroll:true});return;
  }
  if(target.closest?.('input,textarea,select,[contenteditable]:not([contenteditable=false]),[role=textbox],a,.comparison-scroll'))return;
  if(!c.contains(target)&&target!==document.body&&target!==document.documentElement)return;
  const open=c.classList.contains('expanded');
  if(open){
    const panel=[...c.querySelectorAll('.menu,.revert-panel')].find(x=>!x.hidden);
    if(panel){const b=[...panel.querySelectorAll('button[data-shortcut]')].find(x=>x.dataset.shortcut===k);if(b){e.preventDefault();if(!b.disabled)b.click()}return;}
    if(!c.querySelector('.problem-prompt').hidden)return;
  }
  // Space/arrow on focused native controls retain their normal keyboard behavior.
  if((k===' '||k.startsWith('arrow'))&&target.closest?.('button,summary'))return;
  if(k==='arrowleft'||k==='arrowright'){e.preventDefault();if(k==='arrowleft')navigate(-1);else if(open){const b=c.querySelector('[data-act=skip]');if(b&&!b.disabled&&window.confirm('Pominąć artykuł i zwiększyć licznik pominięć?'))b.click()}return;}
  if(!open)return;
  const act={a:'accept',s:'accept-open',d:'revert',g:'delete',e:'later',f:'add',' ':'skip'}[k];
  if(act){const b=c.querySelector('[data-act="'+act+'"]');if(!b||b.disabled)return;e.preventDefault();if((act==='accept'||act==='accept-open')&&!window.confirm('Przejrzeć tę wersję w demo?'))return;b.click();if(act==='add'||act==='revert'||act==='delete')c.focus({preventScroll:true});}
  else if(k==='v'||k==='k'){e.preventDefault();const t=c.querySelector('.comparison-toggle');if(t&&t.getAttribute('aria-expanded')==='false')t.click();c.querySelector('[data-view="'+(k==='v'?'visual':'code')+'"]')?.click()}
});
$('reset-demo').onclick=()=>{if(busy)return;action({action:'reset_demo_decisions'},'Przywrócono obsłużone artykuły demo. Zgłoszenia i pominięcia zachowano.')};
form.onsubmit=e=>{e.preventDefault();manual()};$('refresh').onclick=()=>load(true);$('sort').onchange=()=>{randomRanks.clear();sortSeed=String(Math.random());if(data?.page_size){serverPage=1;currentKey=null;expandedKey=null;load(false,false,{page:1,anchor:null})}else if(data)render()};let lastActor=actor();$('actor').onchange=()=>{collabActorChanged(lastActor);if(myReports){lastActor=actor();renderStats();loadOwnReports(1);return}closeShare();authorScope=null;renderAuthorScope();closeAuthorDraft();profileSkips.set(lastActor,skippedThisView);lastActor=actor();serverPage=1;skippedThisView=profileSkips.get(lastActor)||new Map();currentKey=null;expandedKey=null;openComparisons.clear();for(const k of presetFields)form.elements[k].value=defaults[k]??'';syncProblemFilter();$('preset-name').value='';restoreActive();renderPresets();load()};(async()=>{try{config=await request('/api/config');if(config.server){const option=el('option',config.actor);$('actor').replaceChildren(option);$('actor').parentElement.hidden=true;$('account-name').hidden=false;$('account-name').textContent='Zalogowany jako: '+config.actor;$('actor').onchange=null;$('logout').hidden=false;$('logout').onclick=async()=>{try{await request('/api/logout',{method:'POST',headers:{'X-WikiReview-Token':config.token}});location.reload()}catch(e){msg(e.message,true)}};form.elements.limit.value='all';form.elements.limit.parentElement.hidden=true;$('refresh').textContent='Odśwież kolejkę';$('queue-help').textContent='Filtry dotyczą wspólnej migawki. Zapisane kolejki są dostępne tylko na Twoim koncie. Zakres całej kolejki jest wspólny.';remotePresets=await request('/api/presets');startSyncProgress()} $('mode').textContent=config.server?'Pilotaż serwerowy · bez edycji Wikipedii':config.demo?'TRYB DEMO · fikcyjne dane':'Dane Wikipedii · zapis lokalny';initializeHelpTab();collabInit();renderStats();if(myReports){await loadOwnReports(1);return}syncProblemFilter();restoreActive();renderPresets();await load()}catch(e){msg(e.message,true)}})();

// Common progress is read-only and does not cause a Wikipedia request.
let syncPollBusy=false;
function startSyncProgress(){
  const panel=$('sync-progress');panel.hidden=false;
  panel.open=false;
  async function poll(){
    if(syncPollBusy||document.hidden)return;syncPollBusy=true;
    try{
      const data=await request('/api/sync-progress'),q=data.queue||{},sg=data.signals||{},body=$('sync-progress-body'),n=sg.total||0;
      const ago=x=>Date.now()/1000-(x?.updated||0);
      const queueRunning=q.state==='running'&&ago(q)<600,signalRunning=sg.job?.state==='running'&&ago(sg.job)<600;
      const have=!!data.snapshot_at,complete=have&&(sg.tags||0)===n&&(sg.history||0)===n&&data.sizes_done===data.sizes_total&&!queueRunning;
      const fmt=x=>Number(x||0).toLocaleString('pl-PL');
      const date=have?stampPL(data.snapshot_at*1000):'brak udanej synchronizacji';
      $('sync-progress-summary').textContent=(queueRunning?have?'Aktualizacja w tle. Możesz pracować na danych z':'Trwa pierwsza synchronizacja':q.state==='error'?'Ostatnia synchronizacja nieudana':q.state==='running'&&!queueRunning?'Synchronizacja przerwana lub oczekuje':complete?'Dane kompletne':'Uzupełnianie danych kolejki')+(have?' '+date:'')+' · Szczegóły';
      body.replaceChildren();
      if(newQueue){
        $('sync-progress-summary').textContent='Aktualizacja danych · Szczegóły';
        body.append(el('p','Poniższy postęp dotyczy zmian w istniejących artykułach. Dostępność nowych stron sprawdzisz na liście poniżej.','small'));
      }
      function row(label,done,total){
        const div=el('div',null,'sync-progress-row'),head=el('div',null,'sync-progress-label');head.append(el('strong',label),el('span',total==null?fmt(done)+' pobrano':fmt(done)+' / '+fmt(total)+(total>0?' · '+(Math.min(100,100*done/total)).toLocaleString('pl-PL',{maximumFractionDigits:1})+'%':' –')));div.append(head);
        const bar=el('progress');bar.max=total>0?total:1;if(total!=null)bar.value=total===0?0:Math.min(done,total);bar.setAttribute('aria-label',label);div.append(bar);body.append(div);
      }
      const qKnown=queueRunning?q.queue_total:have?n:null;
      row('Lista artykułów i kategorie',queueRunning?q.queue_done:have?n:0,qKnown);
      row('Rozmiary zmian',queueRunning?q.sizes_done||0:data.sizes_done,queueRunning?q.sizes_total??null:have?data.sizes_total:null);
      row('Znaczniki edycji',sg.tags||0,have?n:null);row('Historia wycofań',sg.history||0,have?n:null);
      body.append(el('p',signalRunning?'Znaczniki i historia uzupełniane są w tle. Filtry korzystają z aktualnie zebranych danych.':complete?'Dane kompletne dla zapisanej migawki.':'Uzupełnianie w tle oczekuje na kolejne uruchomienie zadania (nie blokuje kolejki).','small muted'));
      if(queueRunning&&have)body.append(el('p','Do czasu zakończenia synchronizacji dostępna jest ostatnia kompletna migawka.','small muted'));

    }catch(e){$('sync-progress-summary').textContent='Nie można odczytać postępu synchronizacji'}finally{syncPollBusy=false}
  }
  poll();setInterval(poll,30000);
}

// Refresh only while idle and no review/draft is open. Manual refresh always available.
setInterval(()=>{if(!config||config.demo||busy||document.querySelector('dialog[open]')||!data||!$('auto-sync').checked||!$('author-draft').hidden||document.hidden||document.querySelector('.comparison:not([hidden]),.menu:not([hidden]),.problem-prompt:not([hidden]),.revert-panel:not([hidden]),.reports[open],.reports details[open]')||document.activeElement?.closest('input,textarea,select'))return;if(Date.now()/1000-(data.snapshot_at||0)>600)load(true)},60000);

$('start-review').onclick=()=>{
  if(busy)return;
  const first=$('pages').querySelector('.article-toggle');
  if(!first)return;
  if(first.getAttribute('aria-expanded')!=='true')first.click();
  first.closest('.article').focus({preventScroll:true});$('desk').scrollIntoView({block:'start'});
};
if(location.pathname==='/')$('home-link').setAttribute('aria-current','page');
function openSaved(){
  if(location.hash==='#saved'){$('saved').open=true;$('saved').scrollIntoView()}
}
window.addEventListener('hashchange',openSaved);openSaved();
form.addEventListener('invalid',e=>{if(e.target.closest('#advanced'))$('advanced').open=true},true);

{
  const badge=document.getElementById('requests-count');
  const source=document.getElementById('my-help-count');
  if(badge&&source){
    const update=()=>badge.textContent=source.textContent.trim()==='(0)'?'':source.textContent;
    new MutationObserver(update).observe(source,{childList:true,subtree:true,characterData:true});
    update();
  }
  const menus=[...document.querySelectorAll('.top-nav details')];
  document.addEventListener('click',e=>menus.forEach(m=>{if(!m.contains(e.target))m.open=false}));
  document.addEventListener('keydown',e=>{
    if(e.key==='Escape')for(const m of menus)if(m.open){m.open=false;m.querySelector('summary').focus()}
  });
}
