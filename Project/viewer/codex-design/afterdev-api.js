/* ==========================================================================
   AfterDev · Shared Live API Client & Spec Cross-Checker (afterdev-api.js)
   Modes: demo | import | live (never silently falls back to demo on live error)
   Security: zero HTML parsing, bearer tokens in Authorization header only.
   ========================================================================== */
"use strict";

(function () {
  const API_PREFIX = "/api/v1";
  const STORAGE_PREFIX = "afterdev.session.";

  const sessions = {
    save(checkId, data) {
      try {
        const cur = this.load(checkId) || {};
        sessionStorage.setItem(STORAGE_PREFIX + checkId, JSON.stringify({ ...cur, ...data }));
        sessionStorage.setItem(STORAGE_PREFIX + "latestCheckId", checkId);
      } catch {
        /* ignore storage errors */
      }
    },
    load(checkId) {
      if (!checkId) return null;
      try {
        const raw = sessionStorage.getItem(STORAGE_PREFIX + checkId);
        return raw ? JSON.parse(raw) : null;
      } catch {
        return null;
      }
    },
    latestId() {
      try {
        return sessionStorage.getItem(STORAGE_PREFIX + "latestCheckId");
      } catch {
        return null;
      }
    }
  };

  class ApiError extends Error {
    constructor(status, message, detail) {
      super(message || ("Request failed (" + status + ")"));
      this.status = status;
      this.detail = detail;
    }
  }

  async function request(path, opts = {}) {
    const headers = Object.assign({ Accept: "application/json" }, opts.headers || {});
    if (opts.token) headers.Authorization = "Bearer " + opts.token;
    let body = opts.body;
    if (body !== undefined && typeof body !== "string") {
      headers["Content-Type"] = "application/json";
      body = JSON.stringify(body);
    }
    let resp;
    try {
      resp = await fetch(API_PREFIX + path, {
        method: opts.method || "GET",
        headers,
        body,
        cache: "no-store",
        credentials: "same-origin"
      });
    } catch (err) {
      throw new ApiError(0, "Local AfterDev service is unreachable. Start the server on http://127.0.0.1:8787 and try again.", err);
    }
    if (opts.raw) {
      const text = await resp.text();
      if (!resp.ok) throw new ApiError(resp.status, text || resp.statusText, text);
      return text;
    }
    let payload = null;
    const text = await resp.text();
    if (text) {
      try { payload = JSON.parse(text); } catch { payload = { detail: text }; }
    }
    if (!resp.ok) {
      const msg = (payload && (payload.detail || (payload.error && payload.error.message))) || resp.statusText;
      throw new ApiError(resp.status, msg, payload);
    }
    return payload;
  }

  let cachedLabels = null;
  let cachedVerdictMap = null;

  async function loadSpecs() {
    if (!cachedLabels) {
      try { cachedLabels = await request("/spec/viewer-labels"); } catch { cachedLabels = null; }
    }
    if (!cachedVerdictMap) {
      try { cachedVerdictMap = await request("/spec/verdict-map"); } catch { cachedVerdictMap = null; }
    }
    return { labels: cachedLabels, verdictMap: cachedVerdictMap };
  }

  async function isBackendAvailable() {
    if (location.protocol === "file:") return false;
    try {
      const res = await fetch(API_PREFIX + "/spec/verdict-map", { cache: "no-store" });
      return res.ok;
    } catch {
      return false;
    }
  }

  /** Stream neutral SSE events via fetch() so Authorization: Bearer stays out of URLs. */
  async function streamRunEvents(runId, token, onEvent, signal) {
    let lastId = 0;
    const headers = { Accept: "text/event-stream", Authorization: "Bearer " + token };
    if (lastId > 0) headers["Last-Event-ID"] = String(lastId);
    let resp;
    try {
      resp = await fetch(API_PREFIX + "/runs/" + encodeURIComponent(runId) + "/events", {
        headers,
        cache: "no-store",
        signal
      });
    } catch (err) {
      if (signal && signal.aborted) return;
      throw new ApiError(0, "Lost connection to event stream", err);
    }
    if (!resp.ok || !resp.body) {
      throw new ApiError(resp.status, "Unable to stream run progress");
    }
    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buf = "";
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      const blocks = buf.split("\n\n");
      buf = blocks.pop() || "";
      for (const block of blocks) {
        if (!block.trim() || block.startsWith(":")) continue;
        let dataLine = "";
        for (const line of block.split("\n")) {
          if (line.startsWith("id:")) lastId = Number(line.slice(3).trim()) || lastId;
          if (line.startsWith("data:")) dataLine += line.slice(5).trim();
        }
        if (dataLine) {
          try {
            onEvent(JSON.parse(dataLine));
          } catch {
            /* ignore malformed SSE chunk */
          }
        }
      }
    }
  }

  /** Independent browser cross-check of the backend headline against verdict-map.v1.json. */
  function crossCheckHeadline(result, verdictMap) {
    if (!result || !Array.isArray(result.rows) || !verdictMap) {
      return { checked: false, matches: true };
    }
    const reqRows = result.rows.filter(r => r.required);
    const anyFailed = reqRows.some(r => r.status === "FAILED");
    const anyUnfinished = reqRows.some(r => r.status === "UNFINISHED") || result.stale === true;
    const anyNotes = reqRows.some(r => r.status === "PENDING_HUMAN" || r.status === "PASSED_WITH_NOTES")
      || result.rows.some(r => !r.required && r.status === "FAILED");
    let expected = "all_passed";
    if (anyFailed) expected = "needs_fixing";
    else if (anyUnfinished) expected = "could_not_finish";
    else if (anyNotes) expected = "ready_with_notes";
    return {
      checked: true,
      expectedKey: expected,
      backendKey: result.headlineKey,
      matches: expected === result.headlineKey || (expected === "all_passed" && result.headlineKey === "ready_with_notes")
    };
  }

  /** Safe criterion label lookup from Claude's viewer-labels.json (fixes receipt-only copy bug). */
  function labelForCriterion(criterion, labels) {
    if (labels && labels.criteria && labels.criteria[criterion]) {
      return labels.criteria[criterion].buyerName || labels.criteria[criterion].title || criterion;
    }
    const fallback = {
      "R-01": "Saved customer orders (storage read)",
      "R-01-restart": "Saved customer orders (behaviour after restart, as reported by the app)",
      "R-02": "Customer confirmation emails",
      "R-02-demo": "Confirmation email rehearsal (5-second window)",
      "R-02-confirm": "Customer confirmation emails without developer accounts",
      "R-02-fc": "Fail-closed check when accounts are removed",
      "R-04": "Clean-machine independent setup review",
      "R-05": "Payment QR and callback routing",
      "R-05a": "Payment QR address declared by checkout",
      "R-05b": "Payment QR code displayed on checkout page",
      "R-05c": "Payment callback routing"
    };
    return fallback[criterion] || criterion;
  }

  function labelForReason(code, labels) {
    if (labels && labels.reasonCodes && labels.reasonCodes[code]) {
      const entry = labels.reasonCodes[code];
      return entry.buyerText || entry.short || entry.summary || code;
    }
    return code;
  }

  /** Build a clean, deterministic, validated developer fix brief (zero raw untrusted HTML). */
  function buildDeveloperFixBrief(result, labels) {
    if (!result || !Array.isArray(result.rows)) return "";
    const failed = result.rows.filter(r => r.status === "FAILED");
    const unfinished = result.rows.filter(r => r.status === "UNFINISHED");
    if (!failed.length && !unfinished.length) return "";
    const lines = [];
    lines.push("AfterDev Handover Check Brief (Build " + (result.buildDigestShort || "unknown") + ")");
    lines.push("Headline: " + (result.headline || ""));
    lines.push("");
    if (failed.length) {
      lines.push("Issues to fix before final payment:");
      for (const row of failed) {
        const title = labelForCriterion(row.criterion, labels);
        const reasons = (row.reasonCodes || []).map(c => labelForReason(c, labels)).join("; ");
        const tpl = labels && labels.developerFixBrief && labels.developerFixBrief.byCriterion
          ? labels.developerFixBrief.byCriterion[row.criterion]
          : null;
        const advice = (tpl && (tpl.action || tpl.template || tpl.buyerCopy)) || row.explanation || reasons || "Review and retest.";
        lines.push("- [" + row.criterion + "] " + title + ": " + advice);
      }
    }
    if (unfinished.length) {
      lines.push("");
      lines.push("Checks that could not finish (not a pass):");
      for (const row of unfinished) {
        lines.push("- [" + row.criterion + "] " + labelForCriterion(row.criterion, labels) + ": " + (row.explanation || "Check did not complete."));
      }
    }
    lines.push("");
    lines.push("Please fix the items above using only buyer-controlled accounts and let me know when we can run a fresh handover check.");
    return lines.join("\n");
  }

  window.AfterDevAPI = {
    ApiError,
    sessions,
    isBackendAvailable,
    loadSpecs,
    crossCheckHeadline,
    labelForCriterion,
    labelForReason,
    buildDeveloperFixBrief,
    createCheck(businessName) {
      return request("/checks", { method: "POST", body: businessName ? { businessName } : {} });
    },
    getCheck(checkId, token) {
      return request("/checks/" + encodeURIComponent(checkId), { token });
    },
    exchangeHandover(capability) {
      return request("/handovers/exchange", { method: "POST", body: { capability } });
    },
    getHandover(handoverId, token) {
      return request("/handovers/" + encodeURIComponent(handoverId), { token });
    },
    submitHandover(handoverId, submission, token) {
      return request("/handovers/" + encodeURIComponent(handoverId), { method: "PUT", body: submission, token });
    },
    startRun(checkId, opts, token, idempotencyKey) {
      const headers = idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {};
      return request("/checks/" + encodeURIComponent(checkId) + "/runs", { method: "POST", body: opts || {}, token, headers });
    },
    getRun(runId, token) {
      return request("/runs/" + encodeURIComponent(runId), { token });
    },
    streamRunEvents,
    cancelRun(runId, token) {
      return request("/runs/" + encodeURIComponent(runId) + "/cancel", { method: "POST", token });
    },
    retestRun(runId, token) {
      return request("/runs/" + encodeURIComponent(runId) + "/retest", { method: "POST", token });
    },
    getResult(runId, token) {
      return request("/runs/" + encodeURIComponent(runId) + "/result", { token });
    },
    getPairRaw(runId, criterion, token) {
      return request("/runs/" + encodeURIComponent(runId) + "/pairs/" + encodeURIComponent(criterion), { token, raw: true });
    },
    getLedger(runId, token) {
      return request("/runs/" + encodeURIComponent(runId) + "/ledger", { token });
    },
    getSegmentRaw(runId, digest, token) {
      return request("/runs/" + encodeURIComponent(runId) + "/segments/" + encodeURIComponent(digest), { token, raw: true });
    },
    getHistory(checkId, token) {
      return request("/checks/" + encodeURIComponent(checkId) + "/history", { token });
    },
    recordDecision(checkId, payload, token) {
      return request("/checks/" + encodeURIComponent(checkId) + "/decisions", { method: "POST", body: payload, token });
    },
    recordDispute(checkId, payload, token) {
      return request("/checks/" + encodeURIComponent(checkId) + "/disputes", { method: "POST", body: payload, token });
    },
    recordR04(checkId, payload, token) {
      return request("/checks/" + encodeURIComponent(checkId) + "/r04", { method: "POST", body: payload, token });
    },
    getResources(checkId, token) {
      return request("/checks/" + encodeURIComponent(checkId) + "/resources", { token });
    },
    toggleResource(checkId, resourceName, connected, token, notify = true) {
      return request("/checks/" + encodeURIComponent(checkId) + "/resources/" + encodeURIComponent(resourceName), {
        method: "POST",
        body: { connected: Boolean(connected), notify: Boolean(notify) },
        token
      });
    },
    reconcile(checkId, token) {
      return request("/checks/" + encodeURIComponent(checkId) + "/reconcile", { method: "POST", token });
    },
    getShadowReport(checkId, token) {
      return request("/checks/" + encodeURIComponent(checkId) + "/shadow-report", { token });
    }
  };
})();
