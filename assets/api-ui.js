/* Shared API UI states. This does not submit forms or invent backend endpoints. */
(function (global) {
  "use strict";
  function showState(target, kind, message) {
    const el = typeof target === "string" ? document.querySelector(target) : target;
    if (!el) return;
    el.textContent = message || "";
    el.dataset.state = kind || "idle";
    el.setAttribute("role", kind === "error" ? "alert" : "status");
    el.classList.remove("api-state-loading", "api-state-error", "api-state-success", "api-state-idle");
    el.classList.add("api-state-" + (["loading", "error", "success"].includes(kind) ? kind : "idle"));
  }
  function setBusy(button, busy, busyText) {
    if (!button) return;
    if (busy) {
      if (!button.dataset.originalText) button.dataset.originalText = button.textContent;
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
      button.textContent = busyText || "Memproses…";
    } else {
      button.disabled = false;
      button.removeAttribute("aria-busy");
      if (button.dataset.originalText) button.textContent = button.dataset.originalText;
      delete button.dataset.originalText;
    }
  }
  function formatError(error) {
    if (error && error.status === 401) return "Sesi tidak aktif atau autentikasi diperlukan.";
    if (error && error.status === 403) return "Akses ditolak. Periksa hak akses akun.";
    if (error && error.status === 429) return "Terlalu banyak permintaan. Coba lagi nanti.";
    return error && error.message ? error.message : "Terjadi kesalahan yang tidak diketahui.";
  }
  function apiStatus() {
    return global.PionPerkasaApi && global.PionPerkasaApi.isConfigured()
      ? "API origin dikonfigurasi; backend tetap perlu diuji."
      : "API belum dikonfigurasi — halaman tetap dalam mode preview.";
  }
  global.PionPerkasaApiUI = Object.freeze({ showState, setBusy, formatError, apiStatus });
  document.querySelectorAll("[data-api-status]").forEach(el => showState(el, "idle", apiStatus()));
})(window);
