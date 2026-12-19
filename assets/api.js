/* PionPerkasa API adapter — transport foundation only; no auth/business logic. */
(function (global) {
  "use strict";

  const config = global.PIONPERKASA_CONFIG || {};
  const baseUrl = String(config.API_BASE_URL || "").trim().replace(/\/$/, "");
  const timeoutMs = Number(config.REQUEST_TIMEOUT_MS) > 0
    ? Number(config.REQUEST_TIMEOUT_MS) : 15000;

  class ApiError extends Error {
    constructor(message, status, payload) {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.payload = payload;
    }
  }

  async function request(path, options) {
    if (!baseUrl) {
      throw new ApiError("API belum dikonfigurasi. Form masih dalam mode preview.", 0);
    }
    if (!/^\/(?!\/)/.test(path)) {
      throw new ApiError("Path API harus berupa path relatif yang diawali satu garis miring.", 0);
    }

    const controller = new AbortController();
    const timer = global.setTimeout(() => controller.abort(), timeoutMs);
    const opts = options || {};
    const headers = new Headers(opts.headers || {});
    const hasBody = opts.body !== undefined && opts.body !== null;
    if (hasBody && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    headers.set("Accept", "application/json");

    try {
      const response = await global.fetch(baseUrl + path, {
        method: opts.method || (hasBody ? "POST" : "GET"),
        headers,
        body: hasBody && typeof opts.body !== "string" ? JSON.stringify(opts.body) : opts.body,
        credentials: "include",
        cache: "no-store",
        redirect: "error",
        signal: controller.signal
      });

      const contentType = response.headers.get("content-type") || "";
      let payload = null;
      if (contentType.includes("application/json")) {
        try { payload = await response.json(); } catch (_) { payload = null; }
      } else if (response.status !== 204) {
        try { payload = await response.text(); } catch (_) { payload = null; }
      }

      if (!response.ok) {
        const message = payload && typeof payload === "object" && payload.message
          ? String(payload.message) : "Permintaan API gagal (HTTP " + response.status + ").";
        throw new ApiError(message, response.status, payload);
      }
      return payload;
    } catch (error) {
      if (error instanceof ApiError) throw error;
      if (error && error.name === "AbortError") {
        throw new ApiError("Permintaan API melewati batas waktu.", 0);
      }
      throw new ApiError("Tidak dapat terhubung ke API backend.", 0);
    } finally {
      global.clearTimeout(timer);
    }
  }

  global.PionPerkasaApi = Object.freeze({
    request,
    get: path => request(path),
    post: (path, body) => request(path, { method: "POST", body }),
    put: (path, body) => request(path, { method: "PUT", body }),
    delete: path => request(path, { method: "DELETE" }),
    isConfigured: () => Boolean(baseUrl),
    ApiError
  });
})(window);
