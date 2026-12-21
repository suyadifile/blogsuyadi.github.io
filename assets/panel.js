/* PionPerkasa static panel helpers. No auth, API calls, or sensitive storage. */
(function(){
  const links=[...document.querySelectorAll('.menu a[href^="#"]')];
  const sections=links.map(a=>document.querySelector(a.getAttribute('href'))).filter(Boolean);
  function activate(id){links.forEach(a=>{const on=a.getAttribute('href')==="#"+id;a.classList.toggle('active',on);if(on)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')})}
  links.forEach(a=>a.addEventListener('click',()=>activate(a.getAttribute('href').slice(1))));
  if('IntersectionObserver'in window){const io=new IntersectionObserver(entries=>{entries.forEach(e=>{if(e.isIntersecting)activate(e.target.id)})},{rootMargin:'-20% 0px -65% 0px'});sections.forEach(s=>io.observe(s))}
  window.panelDemoNotice=function(message){let t=document.querySelector('.toast');if(!t){t=document.createElement('div');t.className='toast';t.setAttribute('role','status');document.body.appendChild(t)}t.textContent=message||'Demo frontend: fitur ini baru berjalan setelah API backend diintegrasikan.'};
  document.querySelectorAll('form[data-demo]').forEach(f=>f.addEventListener('submit',e=>{if(f.dataset.apiAction&&window.PionPerkasaApi&&window.PionPerkasaApi.isConfigured())return;e.preventDefault();window.panelDemoNotice(f.dataset.message||'Demo frontend: data belum dikirim atau disimpan. Integrasi backend diperlukan.')}))
})();