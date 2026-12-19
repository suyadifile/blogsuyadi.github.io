/* Submit email verification token to backend; never store or log token. */
(function(){
"use strict";
const api=window.PionPerkasaApi,ui=window.PionPerkasaApiUI,out=document.getElementById("verify-state");
const params=new URLSearchParams(location.search),token=params.get("token");
if(!token){ui.showState(out,"error","Token verifikasi tidak ditemukan. Buka tautan lengkap dari email.");return;}
if(!api.isConfigured()){ui.showState(out,"error","API belum dikonfigurasi. Token belum dikirim; coba lagi setelah layanan siap.");return;}
ui.showState(out,"loading","Mengirim token verifikasi ke backend…");
api.post("/api/auth/verify-email",{token}).then(result=>{
ui.showState(out,"success",result&&result.message?String(result.message):"Backend mengonfirmasi verifikasi email berhasil.");
params.delete("token");history.replaceState(null,"",location.pathname+(params.toString()?"?"+params.toString():""));
}).catch(error=>{ui.showState(out,"error",ui.formatError(error)+" Jika token kedaluwarsa atau sudah dipakai, minta tautan verifikasi baru.");});
})();