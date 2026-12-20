/* Private member data is requested only after a positive backend session check. */
(function(){
"use strict";
const privateIds=["profile-state","member-profile-data","accounts-state","member-accounts-body","orders-state","member-orders","transactions-state","member-transactions","wallet-balance","wallet-pending-count"];
const privateSections=["accounts","wallet"];
function protect(authed){
  privateIds.forEach(id=>{const el=document.getElementById(id);if(el){el.textContent=authed?"Memuat data member…":"Data member disembunyikan — login dan sesi backend diperlukan.";el.dataset.sessionProtected="true";}});
  privateSections.forEach(id=>{const el=document.getElementById(id);if(el){el.hidden=!authed;}});
  const dash=document.getElementById("dashboard");if(dash)dash.hidden=!authed;
  /* Keep login/register/recovery forms available to signed-out visitors. Only profile data is gated. */
  const profileData=document.getElementById("member-profile-data");if(profileData)profileData.hidden=!authed;
}
protect(false);
window.addEventListener("pionperkasa-session-change",e=>protect(!!(e.detail&&e.detail.authenticated)));
})();
