/* Admin login UX: standard password login only; backend owns auth/session/authorization. */
(function (global) {
  "use strict";
  const api = global.PionPerkasaApi;
  const ui = global.PionPerkasaApiUI;
  const form = document.getElementById("admin-login-form");
  const status = document.querySelector("[data-auth-status]");
  if (!api || !ui || !form || !status) return;

  function data(formElement) {
    const values = {};
    new FormData(formElement).forEach((v, k) => { values[k] = v; });
    return values;
  }
  form.addEventListener("submit", async event => {
    event.preventDefault();
    if (!api.isConfigured()) {
      ui.showState(status, "error", "API belum dikonfigurasi. Login tidak dikirim; ini hanya preview.");
      return;
    }
    const button = form.querySelector('button[type="submit"]');
    ui.setBusy(button, true, "Memeriksa…");
    ui.showState(status, "loading", "Mengirim login ke backend HTTPS…");
    try {
      await api.get("/api/admin/auth/session");
      await api.post("/api/admin/auth/login", data(form));
      const session = await api.get("/api/admin/auth/session");
      const d = session && session.data && typeof session.data === "object" ? session.data : session;
      if (!d || d.authenticated !== true || !d.role) {
        ui.showState(status, "error", "Login belum terverifikasi. Backend tidak mengonfirmasi sesi admin dan role.");
        return;
      }
      ui.showState(status, "success", "Sesi admin backend terkonfirmasi. Mengalihkan ke panel…");
      global.location.assign("admin.html");
    } catch (error) {
      ui.showState(status, "error", ui.formatError(error));
    } finally {
      ui.setBusy(button, false);
    }
  });
  ui.showState(status, "idle", api.isConfigured()
    ? "API origin tersedia; backend dan kredensial tetap harus diverifikasi."
    : "API belum dikonfigurasi — mode preview.");
})(window);
