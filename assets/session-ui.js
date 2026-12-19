/* Session status/logout UI only. Backend must authenticate and authorize every protected request. */
(function (global) {
  "use strict";
  const api = global.PionPerkasaApi;
  const ui = global.PionPerkasaApiUI;
  const panel = document.querySelector("[data-session-panel]");
  if (!api || !ui || !panel) return;
  const isAdmin = document.body.dataset.panelRole === "admin";
  const sessionPath = isAdmin ? "/api/admin/auth/session" : "/api/auth/session";
  const logoutPath = isAdmin ? "/api/admin/auth/logout" : "/api/auth/logout";

  function render(message, authenticated, user) {
    panel.replaceChildren();
    const text = document.createElement("span");
    text.className = "status-line";
    text.textContent = message;
    panel.appendChild(text);
    if (authenticated) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn secondary";
      button.textContent = "Logout";
      button.addEventListener("click", async () => {
        button.disabled = true;
        ui.showState(text, "loading", "Mengakhiri sesi di backend…");
        try {
          await api.post(logoutPath, {});
          render("Logout dikonfirmasi backend. Sesi tidak aktif.", false);
        } catch (error) {
          button.disabled = false;
          ui.showState(text, "error", "Logout gagal: " + ui.formatError(error));
        }
      });
      panel.appendChild(button);
    }
  }

  async function check() {
    if (!api.isConfigured()) {
      render("Mode preview — API belum dikonfigurasi, status session tidak diketahui.", false);
      return;
    }
    render("Memeriksa session melalui backend…", false);
    try {
      const result = await api.get(sessionPath);
      if (result && result.authenticated === true) {
        const identity = result.display_name || result.email || (isAdmin ? "Admin session" : "Member session");
        render("Session terkonfirmasi oleh endpoint: " + String(identity), true);
      } else {
        render("Belum login atau session tidak valid menurut backend.", false);
      }
    } catch (error) {
      render("Status session tidak dapat dipastikan: " + ui.formatError(error), false);
    }
  }
  global.PionPerkasaSessionUI = Object.freeze({ refresh: check });
  check();
})(window);
