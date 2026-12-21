/* Admin catalog CRUD (create/update/deactivate). Backend remains source of truth. */
(function(global){
"use strict";
const api=global.PionPerkasaApi,ui=global.PionPerkasaApiUI,form=document.getElementById("admin-catalog-form");
if(!api||!ui||!form)return;
const status=document.createElement("p");status.className="status-line small";status.setAttribute("role","status");form.appendChild(status);
const table=document.getElementById("catalog-table"),body=table&&table.querySelector("tbody"),idField=form.querySelector('[name="package_id"]'),submit=form.querySelector('button[type="submit"]');
function show(kind,msg){ui.showState(status,kind,msg);}
function edit(item){
 idField.value=String(item.id||"");form.elements.name.value=String(item.name||"");form.elements.description.value=String(item.description||"");
 form.elements.price_amount.value=String(item.price_amount??0);form.elements.currency.value=String(item.currency||"IDR");
 form.elements.active.value=item.active?"true":"false";submit.textContent="Update paket";show("idle","Edit paket "+item.name+". Perubahan belum disimpan.");
}
function render(items){
 if(!body)return;body.replaceChildren();
 if(!items.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=8;td.textContent="Belum ada paket tersimpan.";tr.appendChild(td);body.appendChild(tr);return;}
 items.forEach(item=>{const tr=document.createElement("tr");
 ["id","name","description","price_amount","currency","active","created_at"].forEach(key=>{const td=document.createElement("td"),v=item[key];td.textContent=v===undefined||v===null?"—":String(v);tr.appendChild(td);});
 const td=document.createElement("td"),button=document.createElement("button");button.type="button";button.className="btn secondary";button.textContent="Edit";button.addEventListener("click",()=>edit(item));td.appendChild(button);tr.appendChild(td);body.appendChild(tr);
 });
}
async function load(){
 if(!api.isConfigured()){show("idle","Preview: katalog admin belum terhubung.");return;}
 if(!global.PionPerkasaSessionUI||!global.PionPerkasaSessionUI.isAuthenticated()){show("idle","Login admin diperlukan untuk memuat katalog.");return;}
 try{const result=await api.get("/api/admin/catalog"),items=result&&Array.isArray(result.data)?result.data:[];render(items);show("success",items.length+" paket dibaca dari backend.");}
 catch(e){show("error",ui.formatError(e));}
}
form.addEventListener("submit",async event=>{
 event.preventDefault();
 if(!api.isConfigured()){show("error","API belum dikonfigurasi; paket tidak disimpan.");return;}
 if(!global.PionPerkasaSessionUI||!global.PionPerkasaSessionUI.isAuthenticated()){show("error","Login admin diperlukan.");return;}
 const raw={};new FormData(form).forEach((v,k)=>raw[k]=v);
 const payload={name:raw.name,description:raw.description||"",price_amount:Number(raw.price_amount),currency:raw.currency||"IDR",active:raw.active==="true"};
 const packageId=raw.package_id,button=form.querySelector('button[type="submit"]');ui.setBusy(button,true,"Menyimpan…");show("loading","Menyimpan paket ke database backend…");
 try{
  const result=packageId?await api.put("/api/admin/catalog/"+encodeURIComponent(packageId),payload):await api.post("/api/admin/catalog",payload);
  show("success",(result.data&&result.data.name||payload.name)+(packageId?" diperbarui.":" tersimpan."));
  form.reset();idField.value="";button.textContent="Simpan paket";await load();
 }catch(e){show("error",ui.formatError(e));}
 finally{ui.setBusy(button,false);}
});
global.addEventListener("pionperkasa-session-change",event=>{if(event.detail&&event.detail.authenticated)load();});
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",load);else load();
})(window);
