/* Admin session state is verified only by the dedicated backend admin endpoint. */
(function(){
"use strict";
const api=window.PionPerkasaApi;
let checked=false,authenticated=false,profile=null;
async function refresh(){
if(!api||!api.isConfigured()){checked=true;authenticated=false;notify();return false;}
try{const r=await api.get("/api/admin/auth/session"),d=r.data||{};authenticated=d.authenticated===true;profile=d;checked=true;notify();return authenticated;}
catch(_){checked=true;authenticated=false;profile=null;notify();return false;}}
function notify(){window.dispatchEvent(new CustomEvent("pionperkasa-admin-session-change",{detail:{checked,authenticated,profile}}));}
window.PionPerkasaAdminSession=Object.freeze({refresh,isChecked:()=>checked,isAuthenticated:()=>authenticated,profile:()=>profile});
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",refresh);else refresh();
})();
