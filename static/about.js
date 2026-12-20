// SPDX-License-Identifier: AGPL-3.0-or-later
'use strict';
// Preserve local profile when navigating; no API calls.
const params=new URLSearchParams(location.hash.slice(1));const q=new URLSearchParams();for(const k of ['actor','limit'])if(params.has(k))q.set(k,params.get(k));for(const a of document.querySelectorAll('.top-nav a'))if(q.size&&a.getAttribute('href')!=='/login')a.href=a.getAttribute('href')+'#'+q;try{document.body.classList.toggle('dark',localStorage.getItem('wr.pref.dark')==='1')}catch(e){}
