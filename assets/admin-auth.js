/* Admin auth UX scaffold only. Security and session enforcement belong to backend. */
(function (global) {
  "use strict";
  const api = global.PionPerkasaApi;
  const ui = global.PionPerkasaApiUI;
  const form = document.getElementById("admin-login-form");
  const status = document.querySelector("[data-auth-status]");
  const credentialStep = document.querySelector('[data-step="credentials"]');
  const mfaStep = document.querySelector('[data-step="mfa"]');
  const verify = document.getElementById("verify-mfa");
  if (!api || !ui || !form || !status) return;

  let challengeId = null;
  function showMfa(show) {
    credentialStep.classList.toggle("active", !show);
    mfaStep.classList.toggle("active", show);
    form.querySelector('[name="code"]').required = show;
    form.querySelector('[name="password"]').required = !show;
  }
  function data(formElement) {
    const values = {};
    new FormData(formElement).forEach((v, k) => { values[k] = v; });
    return values;
  }
  async function submitLogin() {
    if (!api.isConfigured()) {
      ui.showState(status, "error", "API belum dikonfigurasi. Login tidak dikirim; ini hanya preview.");
      return;
    }
    const button = credentialStep.querySelector('button[type="submit"]');
    ui.setBusy(button, true, "Memeriksa…");
    ui.showState(status, "loading", "Mengirim permintaan login ke backend HTTPS…");
    try {
      const payload = data(form);
      delete payload.code;
      const result = await api.post("/api/admin/auth/login", payload);
      if (result && result.mfa_required === true) {
        challengeId = result.challenge_id ? String(result.challenge_id) : null;
        showMfa(true);
        ui.showState(status, "success", "Login awal diterima. Selesaikan challenge MFA yang diberikan backend.");
      } else {
        ui.showState(status, "success", "Respons login diterima. Backend harus memastikan session dan role admin; UI tidak menyatakan akses produksi aktif.");
      }
    } catch (error) {
      ui.showState(status, "error", ui.formatError(error));
    } finally {
      ui.setBusy(button, false);
    }
  }
  async function submitMfa() {
    if (!api.isConfigured()) {
      ui.showState(status, "error", "API belum dikonfigurasi. MFA tidak dikirim.");
      return;
    }
    const button = verify;
    ui.setBusy(button, true, "Memverifikasi…");
    ui.showState(status, "loading", "Memverifikasi kode MFA di backend…");
    try {
      const payload = { code: form.querySelector('[name="code"]').value };
      if (challengeId) payload.challenge_id = challengeId;
      const result = await api.post("/api/admin/auth/verify", payload);
      challengeId = null;
      ui.showState(status, "success", result && result.message ? String(result.message) : "Respons MFA diterima. Session, role, dan redirect aman perlu ditetapkan backend.");
    } catch (error) {
      ui.showState(status, "error", ui.formatError(error));
    } finally {
      ui.setBusy(button, false);
    }
  }
  form.addEventListener("submit", event => {
    event.preventDefault();
    if (mfaStep.classList.contains("active")) return;
    submitLogin();
  });
  verify.addEventListener("click", submitMfa);
  showMfa(false);
  ui.showState(status, "idle", api.isConfigured()
    ? "API origin tersedia; login backend belum diverifikasi."
    : "API belum dikonfigurasi — mode preview.");
})(window);
