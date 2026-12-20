// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
const $=id=>document.getElementById(id);
async function loadBackup(){try{const r=await fetch('/api/backup-status',{cache:'no-store'});if(!r.ok)throw Error();const v=await r.json();$('backup-count').textContent=v.configured?v.count??0:'–';$('backup-last').textContent=v.last?new Date(v.last).toLocaleString('pl-PL'):'–';$('backup-size').textContent=v.size?(v.size/1048576).toLocaleString('pl-PL',{maximumFractionDigits:2})+' MB':'–';$('backup-test').textContent=v.last_test?new Date(v.last_test).toLocaleDateString('pl-PL'):'–';$('backup-state').textContent=!v.configured?'Kopie nie są skonfigurowane.':!v.last?'Brak znalezionych kopii.':v.stale?'Uwaga: ostatnia kopia ma ponad 36 godzin.':'Znaleziono aktualny plik szyfrowanej kopii.'}catch(e){$('backup-state').textContent='Nie można sprawdzić stanu kopii.'}}
$('backup-refresh').onclick=loadBackup;loadBackup();
