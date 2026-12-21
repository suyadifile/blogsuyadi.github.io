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
    { path: "/api/admin/provisioning/jobs", section: "jobs", label: "Provisioning jobs" },
    { path: "/api/admin/payments", section: "transactions", label: "Payment intents" },
    { path: "/api/admin/topups", section: "qris-topups", table: "topups-table", label: "QRIS top-ups" },
    { path: "/api/admin/catalog", section: "catalog", label: "Catalog" },
    { path: "/api/admin/orders", section: "orders", table: "orders-table", label: "Order requests" },
    { path: "/api/admin/settings", section: "settings", label: "Settings" },
    { path: "/api/admin/audit", section: "audit", table: "audit-table", label: "Audit log" }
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

  function renderOrdersTable(payload) {
    const table=document.getElementById("orders-table"),body=table&&table.querySelector("tbody");if(!body)return;
    const rows=rowsFrom(payload);body.replaceChildren();if(!rows.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=7;td.textContent="Belum ada order request.";tr.appendChild(td);body.appendChild(tr);return;}
    rows.forEach(item=>{const tr=document.createElement("tr");["id","member_id","package_name","order_type","status","price_label","created_at"].forEach(key=>{const td=document.createElement("td"),v=item[key];td.textContent=v===undefined||v===null?"—":String(v);tr.appendChild(td);});const action=document.createElement("td"),select=document.createElement("select"),button=document.createElement("button");select.className="field";const allowed= item.status==="pending_review" ? ["awaiting_payment","rejected","cancelled"] : item.status==="awaiting_payment" ? ["rejected","cancelled"] : [];allowed.forEach(value=>{const option=document.createElement("option");option.value=value;option.textContent=value;select.appendChild(option);});button.type="button";button.className="btn secondary";button.textContent="Update";button.disabled=allowed.length===0;select.disabled=allowed.length===0;if(!allowed.length){select.appendChild(new Option("Tidak dapat diubah",""));}button.addEventListener("click",async()=>{if(!allowed.includes(select.value))return;button.disabled=true;try{await api.put("/api/admin/orders/"+encodeURIComponent(item.id),{status:select.value});ui.showState(messageFor("orders"),"success","Order status diperbarui. Refresh daftar untuk melihat perubahan.");await load(routes.find(r=>r.section==="orders"));}catch(error){ui.showState(messageFor("orders"),"error",ui.formatError(error));}finally{button.disabled=false;}});action.append(select,button);tr.appendChild(action);body.appendChild(tr);});
  }

  function renderTopupsTable(payload) {
    const table=document.getElementById("topups-table"),body=table&&table.querySelector("tbody");if(!body)return;
    const rows=rowsFrom(payload);body.replaceChildren();if(!rows.length){const tr=document.createElement("tr"),td=document.createElement("td");td.colSpan=8;td.textContent="Belum ada pengajuan top-up.";tr.appendChild(td);body.appendChild(tr);return;}
    rows.forEach(item=>{const tr=document.createElement("tr");
      ["id","member_id","amount","payer_name","reference_note"].forEach(key=>{const td=document.createElement("td");td.textContent=safeCell(item[key]);tr.appendChild(td);});
      const proof=document.createElement("td");if(item.proof_url){const link=document.createElement("a");link.href=String(item.proof_url);link.target="_blank";link.rel="noopener noreferrer";link.textContent="Lihat bukti";proof.appendChild(link);}else proof.textContent="Tidak ada link bukti";tr.appendChild(proof);
      const status=document.createElement("td");status.textContent=safeCell(item.status);tr.appendChild(status);
      const action=document.createElement("td");if(item.status==="pending"){const note=document.createElement("input");note.className="field";note.maxLength=500;note.placeholder="Catatan admin (opsional)";const approve=document.createElement("button"),reject=document.createElement("button");approve.type=reject.type="button";approve.className="btn";reject.className="btn secondary";approve.textContent="Approve";reject.textContent="Reject";
        const review=async value=>{approve.disabled=reject.disabled=true;try{await api.post("/api/admin/topups/"+encodeURIComponent(item.id)+"/review",{status:value,admin_note:note.value});ui.showState(messageFor("qris-topups"),"success",value==="approved"?"Top-up disetujui; backend mengkreditkan saldo.":"Top-up ditolak.");await load(routes.find(r=>r.section==="qris-topups"));}catch(error){ui.showState(messageFor("qris-topups"),"error",ui.formatError(error));}finally{approve.disabled=reject.disabled=false;}};
        approve.addEventListener("click",()=>review("approved"));reject.addEventListener("click",()=>review("rejected"));action.append(note,approve,reject);
      }else action.textContent=safeCell(item.admin_note)||"Sudah direview";tr.appendChild(action);body.appendChild(tr);});
  }

  function renderDashboard(payload) {
    const d=payload&&payload.data&&typeof payload.data==="object"?payload.data:payload;
    [["admin-member-total",d.member_total],["admin-member-active",d.member_active],["admin-member-pending",d.member_pending_verification]].forEach(([id,value])=>{const el=document.getElementById(id);if(el)el.textContent=value===undefined?"—":String(value);});
  }

  async function load(route) {
    const state = messageFor(route.section);
    ui.showState(state, "loading", "Memuat " + route.label + " dari API…");
    try {
      const result = await api.get(route.path);
      if (route.table && route.section === "orders") renderOrdersTable(result);
      else if (route.table && route.section === "qris-topups") renderTopupsTable(result);
      else if (route.table) renderTable(route.table, result);
      if (route.section === "dashboard") renderDashboard(result);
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
    if (!global.PionPerkasaSessionUI || !global.PionPerkasaSessionUI.isAuthenticated()) {
      routes.forEach(route => ui.showState(messageFor(route.section), "idle", route.label + ": login admin diperlukan; belum ada request data privat."));
      return;
    }
    // Read-only GETs only. Never perform admin mutations automatically.
    routes.forEach(route => load(route));
  }

  global.addEventListener("pionperkasa-session-change", event => { if (event.detail && event.detail.authenticated) boot(); });
  global.PionPerkasaAdminApi = Object.freeze({ loadAll: boot, load });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
})(window);
