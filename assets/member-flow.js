/* Member frontend flow: safe demo by default, API calls only after explicit API origin configuration. */
(function () {
  "use strict";
  const api = window.PionPerkasaApi;
  const ui = window.PionPerkasaApiUI;
  if (!api || !ui) return;

  const routes = {
    catalog: "/api/public/catalog",
    login: "/api/auth/login",
    register: "/api/auth/register",
    recovery: "/api/auth/recovery",
    order: "/api/member/orders",
    deposit: "/api/member/deposits"
  };

  function status(target, kind, message) { ui.showState(target, kind, message); }
  function formData(form) {
    const data = {};
    new FormData(form).forEach((value, key) => { data[key] = value; });
    return data;
  }
  function renderCatalog(payload) {
    const select = document.getElementById("package-select");
    const cards = document.getElementById("catalog-cards");
    if (!select || !cards) return;
    const items = Array.isArray(payload) ? payload : payload && Array.isArray(payload.items) ? payload.items : [];
    select.innerHTML = '<option value="">Pilih paket</option>';
    cards.replaceChildren();
    if (!items.length) {
      cards.innerHTML = '<div class="empty-state">Katalog API berhasil dibaca, tetapi belum ada paket aktif.</div>';
      return;
    }
    items.forEach(item => {
      if (!item || !item.id || !item.name) return;
      const option = document.createElement("option");
      option.value = String(item.id);
      option.textContent = String(item.name) + (item.price !== undefined ? " — " + String(item.price) : "");
      select.appendChild(option);
      const card = document.createElement("article");
      card.className = "card";
      const title = document.createElement("h3"); title.textContent = String(item.name);
      const description = document.createElement("p"); description.textContent = item.description ? String(item.description) : "Detail paket dari katalog backend.";
      const price = document.createElement("div"); price.className = "price"; price.textContent = item.price_label ? String(item.price_label) : item.price !== undefined ? String(item.price) : "Harga belum tersedia";
      card.append(title, description, price);
      cards.appendChild(card);
    });
  }

  if (api.isConfigured()) {
    status("#catalog-state", "loading", "Memuat katalog dari API…");
    api.get(routes.catalog).then(payload => {
      renderCatalog(payload);
      status("#catalog-state", "success", "Katalog berhasil dimuat dari API.");
    }).catch(error => {
      status("#catalog-state", "error", ui.formatError(error));
    });
  }

  document.querySelectorAll("form[data-api-action]").forEach(form => {
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (!api.isConfigured()) {
        window.panelDemoNotice("Mode preview: API belum dikonfigurasi. Tidak ada data yang dikirim.");
        return;
      }
      const action = form.dataset.apiAction;
      const path = routes[action];
      if (!path) {
        window.panelDemoNotice("Aksi ini belum memiliki endpoint API yang ditetapkan.");
        return;
      }
      const button = form.querySelector('button[type="submit"],button:not([type])');
      let output = form.querySelector("[data-form-state]");
      if (!output) {
        output = document.createElement("p");
        output.dataset.formState = "";
        output.setAttribute("aria-live", "polite");
        form.appendChild(output);
      }
      ui.setBusy(button, true, "Mengirim…");
      status(output, "loading", "Mengirim permintaan ke backend…");
      try {
        const result = await api.post(path, formData(form));
        status(output, "success", result && result.message ? String(result.message) : "Permintaan diterima API. Periksa status berikutnya di panel.");
        if (action === "login" || action === "register") {
          status(output, "success", result && result.message ? String(result.message) : "Respons diterima. Status autentikasi harus dikonfirmasi oleh backend.");
        }
      } catch (error) {
        status(output, "error", ui.formatError(error));
      } finally {
        ui.setBusy(button, false);
      }
    });
  });
})();
