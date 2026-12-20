/* Real admin login UI. MFA is not yet implemented server-side; do not claim it is enabled. */
(function(){
"use strict";
const api=window.PionPerkasaApi,ui=window.PionPerkasaApiUI,form=document.getElementById("admin-login-form"),status=document.querySelector("[data-auth-status]");
if(!api||!ui||!form||!status)return;
form.addEventListener("submit",async e=>{
e.preventDefault();
if(!api.isConfigured()){ui.showState(status,"error","API belum dikonfigurasi; login tidak dikirim.");return;}
const button=form.querySelector('button[type="submit"]');ui.setBusy(button,true,"Login…");ui.showState(status,"loading","Memverifikasi administrator melalui backend HTTPS…");
try{const payload={email:form.elements.email.value.trim(),password:form.elements.password.value};const r=await api.post("/api/admin/auth/login",payload);
const check=await api.get("/api/admin/auth/session");
if(check&&check.data&&check.data.authenticated===true){ui.showState(status,"success","Login admin terkonfirmasi backend. Membuka Admin Panel…");location.replace("admin.html");}
else{ui.showState(status,"error","Backend menerima login tetapi sesi admin tidak terkonfirmasi. Akses panel tetap ditolak.");}
}catch(err){ui.showState(status,"error",ui.formatError(err));}finally{ui.setBusy(button,false);}
});
if(api.isConfigured()){api.get("/api/admin/auth/session").then(r=>{if(r.data&&r.data.authenticated)location.replace("admin.html");}).catch(()=>{});ui.showState(status,"idle","Login admin menggunakan sesi cookie aman backend.");}
else ui.showState(status,"idle","API belum dikonfigurasi; login dinonaktifkan.");
})();
