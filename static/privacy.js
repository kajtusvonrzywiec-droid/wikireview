// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
const statusBox=document.getElementById('privacy-status');
function clearWR(includeFilters){
  if(!confirm(includeFilters?'Usunąć preferencje i lokalne filtry wszystkich profili WikiReview na tym urządzeniu? Filtry serwerowe pozostaną.':'Usunąć ustawienia interfejsu i aktywny wybór filtrów na tym urządzeniu?'))return;
  try{
    const keys=Array.from({length:localStorage.length},(_,i)=>localStorage.key(i));
    for(const k of keys)if(k&&(k.startsWith('wr.pref.')||(k.startsWith('wikireview.presets.v1.')&&(includeFilters||k.endsWith('.active')))))localStorage.removeItem(k);
    statusBox.textContent='Wyczyszczono wybrane dane lokalne. Zamknij inne karty WikiReview, aby nie zapisały ich ponownie.';
  }catch(e){statusBox.textContent='Przeglądarka nie zezwoliła na wyczyszczenie ustawień.'}
}
document.getElementById('clear-preferences').onclick=()=>clearWR(false);
document.getElementById('clear-local-filters').onclick=()=>clearWR(true);
fetch('/api/config',{cache:'no-store'}).then(r=>r.ok?r.json():null).then(c=>{if(c?.server)document.getElementById('privacy-export').hidden=false;if(c?.technical_admin||c&&!c.server)document.getElementById('technical-link').hidden=false}).catch(()=>{});
