/* Admin-only system settings editor. Secret values are write-only and never read back. */
(function(global){
"use strict";
const api=global.PionPerkasaApi,ui=global.PionPerkasaApiUI,form=document.getElementById("admin-settings-form");
if(!api||!ui||!form)return;
const status=document.createElement("p");status.className="status-line small";status.setAttribute("role","status");form.prepend(status);
const secretKeys=new Set(["payment_api_key","payment_webhook_secret","cloudflare_api_token"]);
let secretStoreReady=false;
function show(kind,message){ui.showState(status,kind,message);}
async function load(){
 if(!api.isConfigured()){show("idle","Preview: API belum dikonfigurasi; settings tidak dibaca.");return;}
 if(!global.PionPerkasaSessionUI||!global.PionPerkasaSessionUI.isAuthenticated()){show("idle","Login admin diperlukan untuk memuat settings.");return;}
 show("loading","Memuat pengaturan tersimpan…");
 try{
  const response=await api.get("/api/admin/settings"),items=response&&Array.isArray(response.data)?response.data:[];secretStoreReady=!!(response&&response.meta&&response.meta.secret_store_configured);
  items.forEach(item=>{
   const field=form.querySelector('[data-admin-setting="'+item.key+'"]');if(!field)return;
   if(secretKeys.has(item.key)){field.value="";field.placeholder=item.configured?"Tersimpan (masked). Isi jika ingin mengganti.":"Belum dikonfigurasi";return;}
   if(item.value===null||item.value===undefined)return;
   if(field.tagName==="SELECT")field.value=String(item.value);
   else field.value=String(item.value);
  });
  show("success","Settings berhasil dimuat. Secret masked; secret store "+(secretStoreReady?"siap":"belum siap")+" dan nilai rahasia tidak dikirim kembali ke browser.");
 }catch(error){show("error","Settings gagal dimuat: "+ui.formatError(error));}
}
form.addEventListener("submit",async event=>{
 event.preventDefault();
 if(!api.isConfigured()){show("error","API belum dikonfigurasi; pengaturan tidak disimpan.");return;}
 if(!global.PionPerkasaSessionUI||!global.PionPerkasaSessionUI.isAuthenticated()){show("error","Login admin diperlukan.");return;}
 const fields=[...form.querySelectorAll("[data-admin-setting]")];
 if(fields.some(x=>secretKeys.has(x.dataset.adminSetting)&&x.value)&&!secretStoreReady){show("error","Secret store belum siap. Simpan pengaturan non-secret dahulu; secret tidak dikirim agar tidak terjadi penyimpanan parsial.");return;}
 const button=form.querySelector('button[type="submit"]');
 ui.setBusy(button,true,"Menyimpan…");show("loading","Menyimpan pengaturan melalui API admin…");
 try{
  let saved=0;
  for(const field of fields){
   const key=field.dataset.adminSetting,value=field.value;
   if(secretKeys.has(key)&&!value)continue;
   await api.put("/api/admin/settings",{key,value});saved++;
  }
  fields.filter(x=>secretKeys.has(x.dataset.adminSetting)).forEach(x=>{if(x.value){x.value="";x.placeholder="Secret tersimpan (masked).";}});
  show("success",saved+" pengaturan disimpan. Perubahan dicatat di audit. Setting SSL/Cloudflare hanya menyimpan konfigurasi, tidak mengubah DNS/sertifikat secara otomatis.");
 }catch(error){show("error","Penyimpanan settings gagal: "+ui.formatError(error));}
 finally{ui.setBusy(button,false);}
});
global.addEventListener("pionperkasa-session-change",event=>{if(event.detail&&event.detail.authenticated)load();});
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",load);else load();
})(window);
