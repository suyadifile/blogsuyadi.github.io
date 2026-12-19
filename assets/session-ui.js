/* Session status/logout UI only. Backend must authenticate and authorize every protected request. */
(function (global) {
  "use strict";
  const api = global.PionPerkasaApi, ui = global.PionPerkasaApiUI;
  const panel = document.querySelector("[data-session-panel]");
  if (!api || !ui || !panel) return;
  const isAdmin = document.body.dataset.panelRole === "admin";
  const sessionPath = isAdmin ? "/api/admin/auth/session" : "/api/auth/session";
  const logoutPath = isAdmin ? "/api/admin/auth/logout" : "/api/auth/logout";
  let authenticated = false, checked = false;
  function notify() {
    global.dispatchEvent(new CustomEvent("pionperkasa-session-change", { detail: { authenticated, checked } }));
  }
  function render(message, user) {
    panel.replaceChildren();
    const text = document.createElement("span"); text.className = "status-line"; text.textContent = message; panel.appendChild(text);
    if (authenticated) {
      const button = document.createElement("button"); button.type = "button"; button.className = "btn secondary"; button.textContent = "Logout";
      button.addEventListener("click", async () => {
        button.disabled = true; ui.showState(text, "loading", "Mengakhiri sesi di backend…");
        try {
          await api.post(logoutPath, {});
          authenticated = false; checked = true; notify(); render("Logout dikonfirmasi backend. Sesi tidak aktif.");
        } catch (error) { button.disabled = false; ui.showState(text, "error", "Logout gagal: " + ui.formatError(error)); }
      });
      panel.appendChild(button);
    }
  }
  async function check() {
    authenticated = false; checked = false; notify();
    if (!api.isConfigured()) { checked = true; render("Mode preview — API belum dikonfigurasi, status sesi tidak diketahui."); notify(); return false; }
    render("Memeriksa sesi melalui backend…");
    try {
      const result = await api.get(sessionPath), d = result && result.data && typeof result.data === "object" ? result.data : result;
      authenticated = !!(d && d.authenticated === true); checked = true;
      const identity = d && (d.display_name || d.email) || (isAdmin ? "Admin session" : "Member session");
      render(authenticated ? "Sesi terkonfirmasi backend: " + String(identity) : "Belum login atau sesi tidak valid menurut backend.");
      notify(); return authenticated;
    } catch (error) {
      checked = true; render("Status sesi tidak dapat dipastikan: " + ui.formatError(error)); notify(); return false;
    }
  }
  global.PionPerkasaSessionUI = Object.freeze({ refresh: check, isAuthenticated: () => authenticated, isChecked: () => checked });
  check();
})(window);
