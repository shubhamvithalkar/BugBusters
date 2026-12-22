/* Dual-mode API connector for ConsentMesh Page 1 (The story).
 * Probes ?api=<url> or http://127.0.0.1:8000/api/health with an 800 ms timeout.
 * Falls back cleanly to STATIC DEMO MODE on GitHub Pages when no backend is running.
 */
(function () {
  "use strict";

  var LOCAL_API = "http://127.0.0.1:8000";
  var CLOUD_API = "https://consentmesh-app-production.up.railway.app";

  function sanitizeBase(raw) {
    if (!raw || typeof raw !== "string") return "";
    var trimmed = raw.trim().replace(/\/+$/, "");
    return /^https?:\/\/[^/\s]+/i.test(trimmed) ? trimmed : "";
  }

  function queryApiParam() {
    try {
      return sanitizeBase(new URLSearchParams(location.search).get("api"));
    } catch (_) {
      return "";
    }
  }

  function resolveCandidate() {
    var safeQp = queryApiParam();
    if (safeQp) return safeQp;
    if (location.protocol === "http:" || location.protocol === "https:") {
      if (location.pathname.indexOf("/story") === 0) return location.origin;
      if (location.hostname === "127.0.0.1" || location.hostname === "localhost") {
        return location.port === "8000" ? location.origin : LOCAL_API;
      }
      return CLOUD_API;
    }
    return LOCAL_API;
  }

  var state = {
    live: false,
    baseUrl: resolveCandidate(),
    health: null,
  };

  async function req(path, opts) {
    var r = await fetch(state.baseUrl + path, opts);
    var data = await r.json().catch(function () { return {}; });
    if (!r.ok) {
      var err = new Error(data.error || ("HTTP " + r.status));
      err.status = r.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  async function detect() {
    var candidate = resolveCandidate();
    state.baseUrl = candidate;
    // Skip slow cross-origin probes only if explicitly disabled via ?static=1
    try {
      if (new URLSearchParams(location.search).get("static") === "1") {
        state.live = false;
        state.health = null;
        return state;
      }
    } catch (_) { /* ignore */ }

    var ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    var isLocal = /^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/i.test(candidate);
    var timeoutMs = isLocal ? 800 : 3500;
    var timer = ctrl ? setTimeout(function () { ctrl.abort(); }, timeoutMs) : null;
    try {
      var r = await fetch(candidate + "/api/health", {
        method: "GET",
        signal: ctrl ? ctrl.signal : undefined,
        cache: "no-store",
      });
      if (!r.ok) throw new Error("not ok");
      var data = await r.json();
      if (data && data.ok === true && data.mode === "live") {
        state.live = true;
        state.health = data;
        return state;
      }
    } catch (_) {
      /* unreachable -> fall back cleanly to static demo mode */
    } finally {
      if (timer) clearTimeout(timer);
    }
    state.live = false;
    state.health = null;
    return state;
  }

  window.ConsentMeshLive = {
    detect: detect,
    isLive: function () { return state.live; },
    baseUrl: function () { return state.baseUrl; },
    queryApiParam: queryApiParam,
    getHealth: function () { return req("/api/health"); },
    getCustomers: function () { return req("/api/demo/customers"); },
    getLocations: function (id) { return req("/api/demo/customer/" + encodeURIComponent(id || "Ananya") + "/locations"); },
    getConsent: function (id) { return req("/api/consent/" + encodeURIComponent(id || "Ananya")); },
    setConsent: function (id, purpose, action) {
      return req("/api/consent/" + encodeURIComponent(id || "Ananya"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ purpose: purpose, action: action }),
      });
    },
    testSmsGate: async function (id) {
      var raw = String(id || "user_402");
      var uid = raw.toLowerCase() === "ananya" ? "user_402" : raw;
      var r = await fetch(state.baseUrl + "/api/marketing/send/" + encodeURIComponent(uid), {
        method: "POST",
      });
      var data = await r.json().catch(function () { return {}; });
      return { status: r.status, ok: r.ok, data: data };
    },
    erase: function (id) {
      return req("/api/erase/" + encodeURIComponent(id || "Ananya"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
    },
    simulateLeak: function () {
      return req("/api/demo/simulate-leak", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
    },
    getReceipts: function () { return req("/api/receipts"); },
    getPublicKey: function () { return req("/api/receipts/public-key"); },
    verifyReceipt: function (receipt) {
      return req("/api/receipts/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ receipt: receipt }),
      });
    },
    resetDemo: function () {
      return req("/api/demo/reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({}),
      });
    },
  };
})();
