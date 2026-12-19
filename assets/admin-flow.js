/* PionPerkasa admin panel API scaffold. Read-only loads only; backend authorization is mandatory. */
(function (global) {
  "use strict";
  const api = global.PionPerkasaApi;
  const ui = global.PionPerkasaApiUI;
  if (!api || !ui) return;

  const routes = [
    { path: "/api/admin/dashboard", section: "dashboard", label: "Dashboard" },
    { path: "/api/admin/members", section: "members", table: "members-table", label: "Members" },
    { path: "/api/admin/accounts", section: "accounts", table: "accounts-table", label: "VPN accounts" },
    { path: "/api/admin/servers", section: "servers", label: "Servers" },
    { path: "/api/admin/nodes", section: "nodes", label: "Nodes" },
    { path: "/api/admin/jobs", section: "jobs", label: "Provisioning jobs" },
    { path: "/api/admin/transactions", section: "transactions", label: "Transactions" },
    { path: "/api/admin/catalog", section: "catalog", label: "Catalog" },
    { path: "/api/admin/settings", section: "settings", label: "Settings" },
    { path: "/api/admin/audit", section: "audit", label: "Audit log" }
  ];

  function messageFor(section) {
    let el = document.querySelector('[data-admin-api-state="' + section + '"]');
    if (!el) {
      el = document.createElement("p");
      el.className = "status-line small";
      el.dataset.adminApiState = section;
      const target = document.getElementById(section);
      if (target) target.prepend(el);
    }
    return el;
  }

  function rowsFrom(payload) {
    if (Array.isArray(payload)) return payload;
    if (payload && Array.isArray(payload.items)) return payload.items;
    if (payload && Array.isArray(payload.data)) return payload.data;
    return [];
  }

  function safeCell(value) {
    if (value === null || value === undefined || typeof value === "object") return "—";
    return String(value);
  }

  function renderTable(tableId, payload) {
    const table = document.getElementById(tableId);
    const body = table && table.querySelector("tbody");
    if (!body) return;
    const rows = rowsFrom(payload);
    body.replaceChildren();
    if (!rows.length) {
      const tr = document.createElement("tr");
      const td = document.createElement("td");
      td.colSpan = table.querySelectorAll("thead th").length || 1;
      td.textContent = "API berhasil diakses, tetapi tidak ada data.";
      tr.appendChild(td);
      body.appendChild(tr);
      return;
    }
    rows.forEach(item => {
      const tr = document.createElement("tr");
      const values = Object.values(item || {});
      values.slice(0, table.querySelectorAll("thead th").length).forEach(value => {
        const td = document.createElement("td");
        td.textContent = safeCell(value);
        tr.appendChild(td);
      });
      while (tr.children.length < table.querySelectorAll("thead th").length) {
        const td = document.createElement("td");
        td.textContent = "—";
        tr.appendChild(td);
      }
      body.appendChild(tr);
    });
  }

  async function load(route) {
    const state = messageFor(route.section);
    ui.showState(state, "loading", "Memuat " + route.label + " dari API…");
    try {
      const result = await api.get(route.path);
      if (route.table) renderTable(route.table, result);
      ui.showState(state, "success", route.label + ": berhasil menerima respons API.");
      return result;
    } catch (error) {
      ui.showState(state, "error", route.label + ": " + ui.formatError(error));
      return null;
    }
  }

  function boot() {
    if (!api.isConfigured()) {
      routes.forEach(route => ui.showState(messageFor(route.section), "idle",
        route.label + ": API belum dikonfigurasi; mode preview, tidak ada request dikirim."));
      return;
    }
    // Never request privileged admin resources until backend confirms an admin session.
    const session = global.PionPerkasaAdminSession;
    if (!session || !session.isChecked()) {
      routes.forEach(route => ui.showState(messageFor(route.section), "loading", "Menunggu pemeriksaan sesi admin oleh backend…"));
      global.addEventListener("pionperkasa-admin-session-change", event => {
        if (event.detail && event.detail.checked && event.detail.authenticated) routes.forEach(route => load(route));
        else if (event.detail && event.detail.checked && !event.detail.authenticated) routes.forEach(route => ui.showState(messageFor(route.section), "idle", "Data admin terkunci — login admin dan sesi valid diperlukan."));
      }, { once: true });
      return;
    }
    if (!session.isAuthenticated()) {
      routes.forEach(route => ui.showState(messageFor(route.section), "idle", "Data admin terkunci — login admin dan sesi valid diperlukan."));
      return;
    }
    // Read-only GETs only. Never perform admin mutations automatically.
    routes.forEach(route => load(route));
  }

  global.PionPerkasaAdminApi = Object.freeze({ loadAll: boot, load });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})(window);
