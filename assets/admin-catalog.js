/* Admin catalog create flow. Public catalog only shows packages marked active. */
(function(global){
"use strict";
const api=global.PionPerkasaApi,ui=global.PionPerkasaApiUI,form=document.getElementById("admin-catalog-form");
if(!api||!ui||!form)return;
const state=document.createElement("p");state.className="status-line small";state.setAttribute("role","status");form.appendChild(state);
function show(kind,msg){ui.showState(state,kind,msg);}
async function load(){
 if(!api.isConfigured()){show("idle","Preview: katalog admin belum terhubung.");return;}
 if(!global.PionPerkasaSessionUI||!global.PionPerkasaSessionUI.isAuthenticated()){show("idle","Login admin diperlukan untuk memuat katalog.");return;}
 try{await api.get("/api/admin/catalog");show("success","Katalog dibaca dari backend. Tabel ditampilkan oleh panel API.");}
 catch(e){show("error",ui.formatError(e));}
}
form.addEventListener("submit",async event=>{
 event.preventDefault();
 if(!api.isConfigured()){show("error","API belum dikonfigurasi; paket tidak disimpan.");return;}
 if(!global.PionPerkasaSessionUI||!global.PionPerkasaSessionUI.isAuthenticated()){show("error","Login admin diperlukan.");return;}
 const raw={};new FormData(form).forEach((v,k)=>raw[k]=v);
 const payload={name:raw.name,description:raw.description||"",price_amount:Number(raw.price_amount),currency:raw.currency||"IDR",active:raw.active==="true"};
 const button=form.querySelector('button[type="submit"]');ui.setBusy(button,true,"Menyimpan…");show("loading","Menyimpan paket ke database backend…");
 try{const result=await api.post("/api/admin/catalog",payload);show("success",(result.data&&result.data.name||payload.name)+" tersimpan. Paket publik hanya aktif jika status diaktifkan.");form.reset();if(global.PionPerkasaAdminApi)global.PionPerkasaAdminApi.loadAll();}
 catch(e){show("error",ui.formatError(e));}
 finally{ui.setBusy(button,false);}
});
global.addEventListener("pionperkasa-session-change",event=>{if(event.detail&&event.detail.authenticated)load();});
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",load);else load();
})(window);
