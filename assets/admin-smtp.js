/* Admin Gmail SMTP settings UI; password is write-only and never displayed. */
(function(global){
"use strict";
const api=global.PionPerkasaApi,ui=global.PionPerkasaApiUI,form=document.getElementById("admin-smtp-form"),status=document.getElementById("smtp-status"),test=document.getElementById("smtp-test");
if(!api||!ui||!form||!status||!test)return;
function show(kind,msg){ui.showState(status,kind,msg);}
function authenticated(){return global.PionPerkasaSessionUI&&global.PionPerkasaSessionUI.isAuthenticated();}
async function load(){
 if(!api.isConfigured()){show("idle","Preview: API belum dikonfigurasi.");return;}
 if(!authenticated()){show("idle","Login admin diperlukan untuk membaca SMTP.");return;}
 try{const r=await api.get("/api/admin/smtp"),d=r.data||{};["host","port","username","sender_email","sender_name","security"].forEach(k=>{if(form.elements[k])form.elements[k].value=d[k]??"";});
 form.elements.password.value="";form.elements.password.placeholder=d.password_configured?"Password tersimpan terenkripsi. Isi hanya jika ingin mengganti.":"Masukkan Gmail App Password";
 show("success","Konfigurasi SMTP dimuat; secret tetap masked.");}catch(e){show("error","Gagal memuat SMTP: "+ui.formatError(e));}
}
form.addEventListener("submit",async e=>{e.preventDefault();if(!authenticated()){show("error","Login admin diperlukan.");return;}
 const f=form.elements,payload={host:f.host.value.trim(),port:Number(f.port.value),username:f.username.value.trim(),password:f.password.value,sender_email:f.sender_email.value.trim(),sender_name:f.sender_name.value.trim(),security:f.security.value};
 const b=form.querySelector('button[type="submit"]');ui.setBusy(b,true,"Menyimpan…");try{await api.put("/api/admin/smtp",payload);f.password.value="";f.password.placeholder="Password tersimpan (masked).";show("success","SMTP tersimpan. Tes email untuk memastikan koneksi Gmail berfungsi.");}catch(err){show("error","Simpan SMTP gagal: "+ui.formatError(err));}finally{ui.setBusy(b,false);}
});
test.addEventListener("click",async()=>{if(!authenticated()){show("error","Login admin diperlukan.");return;}ui.setBusy(test,true,"Mengirim…");try{const r=await api.post("/api/admin/smtp/test",{});show("success",r.data&&r.data.message||"Email tes berhasil dikirim.");}catch(e){show("error","Tes SMTP gagal: "+ui.formatError(e));}finally{ui.setBusy(test,false);}});
global.addEventListener("pionperkasa-session-change",e=>{if(e.detail&&e.detail.authenticated)load();});if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",load);else load();
})(window);
