/* Public catalog renderer: display only backend-provided active products; never invent prices/packages. */
(function () {
  "use strict";
  const root = document.getElementById("public-catalog");
  const api = window.PionPerkasaApi;
  if (!root || !api) return;
  function text(value, fallback) {
    return value === null || value === undefined || value === "" ? (fallback || "Informasi belum tersedia") : String(value);
  }
  function render(payload) {
    const data = payload && payload.data !== undefined ? payload.data : payload;
    const items = Array.isArray(data) ? data : (data && Array.isArray(data.items) ? data.items : []);
    root.replaceChildren();
    if (!items.length) {
      const card = document.createElement("article");
      card.className = "card";
      const title = document.createElement("h3");
      title.textContent = "Katalog belum tersedia";
      const desc = document.createElement("p");
      desc.textContent = "Paket dan harga resmi belum diterbitkan. Silakan cek kembali nanti atau daftar member untuk mengikuti pembaruan layanan.";
      card.append(title, desc);
      root.appendChild(card);
      return;
    }
    items.filter(item => item && item.id !== undefined && item.name && item.status !== "inactive").forEach(item => {
      const card = document.createElement("article"); card.className = "card";
      const tag = document.createElement("div"); tag.className = "eyebrow"; tag.textContent = text(item.label, "PionPerkasa VPN");
      const title = document.createElement("h3"); title.textContent = text(item.name);
      const desc = document.createElement("p"); desc.textContent = text(item.description, "Detail layanan tersedia setelah memilih paket.");
      const price = document.createElement("div"); price.className = "price"; price.textContent = text(item.price_label, item.price === undefined ? "Harga belum ditampilkan" : String(item.price));
      const features = document.createElement("ul"); features.className = "features";
      (Array.isArray(item.features) ? item.features : []).slice(0, 6).forEach(value => { const li = document.createElement("li"); li.textContent = String(value); features.appendChild(li); });
      const link = document.createElement("a"); link.className = "btn primary"; link.href = "member.html"; link.textContent = "Pilih melalui panel member";
      card.append(tag, title, desc, price, features, link); root.appendChild(card);
    });
    if (!root.children.length) {
      const empty = document.createElement("article"); empty.className = "card";
      empty.textContent = "Tidak ada paket aktif pada katalog saat ini."; root.appendChild(empty);
    }
  }
  if (!api.isConfigured()) {
    root.innerHTML = '<article class="card"><h3>Katalog menunggu backend</h3><p>Harga dan paket tidak ditampilkan sebagai contoh palsu. Katalog akan dimuat setelah API HTTPS dikonfigurasi.</p></article>';
    return;
  }
  root.innerHTML = '<article class="card"><h3>Memuat katalog resmi…</h3><p>Data paket dan harga diminta dari backend.</p></article>';
  api.get("/api/public/catalog").then(render).catch(() => {
    root.innerHTML = '<article class="card"><h3>Katalog belum dapat dimuat</h3><p>Backend katalog belum tersedia atau koneksi gagal. Tidak ada harga contoh yang ditampilkan.</p></article>';
  });
})();