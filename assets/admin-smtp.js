/* Protected admin SMTP settings UI: secret input is never re-rendered or logged. */
(function(){
"use strict";
const api=window.PionPerkasaApi,ui=window.PionPerkasaApiUI;
const form=document.getElementById("smtp-settings-form"),test=document.getElementById("smtp-test-form"),state=document.getElementById("smtp-settings-state");
if(!api||!ui||!form||!test||!state)return;
const $=id=>document.getElementById(id);
function status(kind,msg){ui.showState(state,kind,msg);}
function sessionConfirmed(){return window.PionPerkasaAdminSession&&window.PionPerkasaAdminSession.isAuthenticated();}
async function load(){
if(!api.isConfigured()){status("idle","API belum dikonfigurasi. Settings tidak dimuat.");return;}
if(!sessionConfirmed()){status("idle","SMTP Settings terkunci sampai backend mengonfirmasi sesi admin.");return;}
status("loading","Memuat konfigurasi SMTP aman…");
try{const r=await api.get("/api/admin/auth/smtp"),d=r.data||{};
$("smtp-host").value=d.host||"";$("smtp-port").value=d.port||587;$("smtp-user").value=d.username||"";$("smtp-from-email").value=d.from_email||"";$("smtp-from-name").value=d.from_name||"PionPerkasa VPN";$("smtp-starttls").checked=d.starttls!==false;
$("smtp-password").value="";$("smtp-password").placeholder=d.password_configured?"Password tersimpan (kosongkan untuk mempertahankan)":"Belum ada password tersimpan";
status("success","Konfigurasi SMTP dimuat. Password tidak pernah dikembalikan oleh API.");}
catch(e){status("error",ui.formatError(e));}}
form.addEventListener("submit",async e=>{e.preventDefault();if(!sessionConfirmed()){status("error","Sesi admin tidak valid. Login ulang.");return;}
const btn=form.querySelector("button[type=submit]");ui.setBusy(btn,true,"Menyimpan…");status("loading","Menyimpan SMTP secara terenkripsi di backend…");
const payload={host:$("smtp-host").value.trim(),port:Number($("smtp-port").value),username:$("smtp-user").value,password:$("smtp-password").value,from_email:$("smtp-from-email").value.trim(),from_name:$("smtp-from-name").value.trim(),starttls:$("smtp-starttls").checked};
try{const r=await api.put("/api/admin/auth/smtp",payload);$("smtp-password").value="";status("success",r.message||"SMTP tersimpan. Jalankan test email untuk validasi.");await load();}
catch(err){status("error",ui.formatError(err));}finally{ui.setBusy(btn,false);}});
test.addEventListener("submit",async e=>{e.preventDefault();if(!sessionConfirmed()){status("error","Sesi admin tidak valid. Login ulang.");return;}
const btn=test.querySelector("button[type=submit]");ui.setBusy(btn,true,"Mengirim tes…");status("loading","Backend sedang mencoba koneksi SMTP dan mengirim email tes…");
try{const r=await api.post("/api/admin/auth/smtp/test",{recipient:$("smtp-test-recipient").value.trim()});status("success",r.message||"Server SMTP menerima permintaan kirim tes. Periksa inbox/spam.");}
catch(err){status("error",ui.formatError(err));}finally{ui.setBusy(btn,false);}});
window.addEventListener("pionperkasa-admin-session-change",e=>{if(e.detail&&e.detail.checked&&e.detail.authenticated)load();});
if(window.PionPerkasaSessionUI&&window.PionPerkasaSessionUI.isChecked()&&sessionConfirmed())load();
})();
