/* Explicit admin logout revokes server-side session and clears cookie. */
(function(){
"use strict";
const api=window.PionPerkasaApi,ui=window.PionPerkasaApiUI,button=document.getElementById("admin-logout");
if(!api||!ui||!button)return;
button.addEventListener("click",async()=>{
if(!api.isConfigured()){ui.showState(document.querySelector("[data-api-status]"),"error","API belum dikonfigurasi; logout server tidak dapat dikirim.");return;}
ui.setBusy(button,true,"Logout…");
try{await api.post("/api/admin/auth/logout",{});location.replace("admin-login.html");}
catch(e){ui.showState(document.querySelector("[data-api-status]"),"error",ui.formatError(e));}
finally{ui.setBusy(button,false);}
});
})();
