/* Public catalog renderer and authenticated order initiation. */
(function () {
  "use strict";
  const root = document.getElementById("public-catalog");
  const api = window.PionPerkasaApi;
  if (!root || !api) return;
  function text(value, fallback) { return value === null || value === undefined || value === "" ? (fallback || "Informasi belum tersedia") : String(value); }
  function render(payload) {
    const data = payload && payload.data !== undefined ? payload.data : payload;
    const items = Array.isArray(data) ? data : (data && Array.isArray(data.items) ? data.items : []);
    root.replaceChildren();
    if (!items.length) {
      const card = document.createElement("article"); card.className = "card";
      const title = document.createElement("h3"); title.textContent = "Katalog belum tersedia";
      const desc = document.createElement("p"); desc.textContent = "Paket dan harga resmi belum diterbitkan. Silakan cek kembali nanti atau daftar member untuk mengikuti pembaruan layanan.";
      card.append(title, desc); root.appendChild(card); return;
    }
    items.filter(item => item && item.id !== undefined && item.name && item.status === "active").forEach(item => {
      const card = document.createElement("article"); card.className = "card";
      const tag = document.createElement("div"); tag.className = "eyebrow"; tag.textContent = text(item.label, "PionPerkasa VPN");
      const title = document.createElement("h3"); title.textContent = text(item.name);
      const desc = document.createElement("p"); desc.textContent = text(item.description, "Detail layanan tersedia setelah memilih paket.");
      const price = document.createElement("div"); price.className = "price"; price.textContent = text(item.price_label, item.price === undefined ? "Harga belum ditampilkan" : String(item.price));
      const features = document.createElement("ul"); features.className = "features";
      (Array.isArray(item.features) ? item.features : []).slice(0, 6).forEach(value => { const li = document.createElement("li"); li.textContent = String(value); features.appendChild(li); });
      const link = document.createElement("button"); link.className = "btn primary"; link.type = "button"; link.textContent = "Buat order";
      link.addEventListener("click", async () => {
        if (!api.isConfigured()) { link.textContent = "Backend belum dikonfigurasi"; return; }
        link.disabled = true; link.textContent = "Memeriksa sesi member…";
        try {
          const session = await api.get("/api/auth/session");
          if (!session.data || session.data.authenticated !== true) { location.href = "member.html"; return; }
          const result = await api.post("/api/member/orders", { product_id: String(item.id) });
          link.textContent = "Order dibuat: " + String(result.data.order_number || "");
          const note = document.createElement("p"); note.className = "status-line"; note.textContent = "Status pending payment. Belum ada pembayaran atau provisioning akun VPN."; card.appendChild(note);
        } catch (err) {
          link.textContent = "Order gagal — buka panel member"; link.disabled = false;
          link.addEventListener("click", () => location.href = "member.html", { once: true });
        }
      });
      card.append(tag, title, desc, price, features, link); root.appendChild(card);
    });
    if (!root.children.length) { const empty = document.createElement("article"); empty.className = "card"; empty.textContent = "Tidak ada paket aktif pada katalog saat ini."; root.appendChild(empty); }
  }
  if (!api.isConfigured()) { root.innerHTML = '<article class="card"><h3>Katalog menunggu backend</h3><p>Harga dan paket tidak ditampilkan sebagai contoh palsu. Katalog akan dimuat setelah API HTTPS dikonfigurasi.</p></article>'; return; }
  root.innerHTML = '<article class="card"><h3>Memuat katalog resmi…</h3><p>Data paket dan harga diminta dari backend.</p></article>';
  api.get("/api/public/catalog").then(render).catch(() => { root.innerHTML = '<article class="card"><h3>Katalog belum dapat dimuat</h3><p>Backend katalog belum tersedia atau koneksi gagal. Tidak ada harga contoh yang ditampilkan.</p></article>'; });
})();
