/* One-time password reset form. Token is kept only in page memory. */
(function(){
"use strict";
const api=window.PionPerkasaApi,ui=window.PionPerkasaApiUI,form=document.getElementById("reset-form"),out=document.getElementById("reset-state");
const params=new URLSearchParams(location.search);let token=params.get("token");
if(!token){ui.showState(out,"error","Token reset tidak ditemukan. Minta tautan reset password baru.");form.hidden=true;return;}
if(!api.isConfigured()){ui.showState(out,"error","API belum dikonfigurasi. Password belum diubah.");form.hidden=true;return;}
form.addEventListener("submit",async e=>{
e.preventDefault();const p=form.elements.password.value,c=form.elements.confirm.value;
if(p!==c){ui.showState(out,"error","Password dan konfirmasi tidak sama.");return;}
const button=form.querySelector("button");ui.setBusy(button,true,"Menyimpan…");ui.showState(out,"loading","Mengirim permintaan reset ke backend…");
try{const result=await api.post("/api/auth/reset-password",{token,password:p});token=null;form.reset();form.hidden=true;params.delete("token");history.replaceState(null,"",location.pathname+(params.toString()?"?"+params.toString():""));ui.showState(out,"success",result&&result.message?String(result.message):"Backend mengonfirmasi password berhasil diubah.");}
catch(error){ui.showState(out,"error",ui.formatError(error));}finally{ui.setBusy(button,false);}
});
})();