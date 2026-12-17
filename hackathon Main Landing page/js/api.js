/* ==========================================================================
   AfterDev · api.js — data layer (window.ADApi)
   - demo provider (default) and live provider (?mode=live, 127.0.0.1:8787)
   - pure derivations: deriveComparison(), deriveHeadline()
   - strict v1.0 pair importer (BOM, duplicate keys, NaN/Infinity, unsafe ints...)
   - SHA-256 hash chain helpers (crypto.subtle)
   - small shared UI helpers (svg, glyph, stamp, clipboard, secret detector)
   Rules: DOM is built node by node; no HTML string parsing, no dynamic code.
   Live mode NEVER falls back to demo. If the backend is unreachable the
   caller receives an error with kind "unreachable".
   ========================================================================== */
(function (root) {
  "use strict";

  var W = (typeof window !== "undefined") ? window : root;

  /* ------------------------------------------------------------------ constants */
  var OUTCOMES = ["PASS", "FAIL", "BLOCKED"];
  var COMPARISONS = ["BOTH_PASS", "CLIENT_GAP", "REVERSE_GAP", "BOTH_FAIL", "INCONCLUSIVE"];
  var HEADLINES = [
    "Fix these issues before paying",
    "We couldn't finish checking",
    "Ready to review, with notes",
    "All agreed checks passed"
  ];
  var TIERS = ["SIMULATION", "SUMMARY ONLY", "LEDGER-CONSISTENT", "REVIEWED"];
  var ZERO_HASH = new Array(65).join("0");

  var CRITERIA = {
    "health":   { id: "health",   label: "Website opens",                                        code: "/health",  manual: false },
    "R-01":     { id: "R-01",     label: "Orders survive a restart",                             code: "R-01",     manual: false },
    "R-02":     { id: "R-02",     label: "Customers get their receipt email",                    code: "R-02",     manual: false },
    "R-02-confirm": { id: "R-02-confirm", label: "Customers get their receipt email (full 120-second check)", code: "R-02-confirm", manual: false },
    // Supporting rows the runner reports alongside the agreed checks (not counted in the headline).
    "R-02-demo":    { id: "R-02-demo",    label: "Receipt email arrives (5-second rehearsal, not counted)",   code: "R-02-demo",    manual: false },
    "R-01-restart": { id: "R-01-restart", label: "Orders still listed after a restart, as the app reports",  code: "R-01-restart", manual: false },
    "R-05a":        { id: "R-05a",        label: "Payment address the app declares is your UPI ID",           code: "R-05a",        manual: false },
    "R-05c":        { id: "R-05c",        label: "Payment confirmation names your UPI ID",                    code: "R-05c",        manual: false },
    "R-05":     { id: "R-05",     label: "Payment QR points to your UPI ID",                     code: "R-05",     manual: false },
    "R-02-fc":  { id: "R-02-fc",  label: "App fails honestly when your email is disconnected",   code: "R-02-fc",  manual: false },
    "R-04":     { id: "R-04",     label: "Someone else can set it up from the README",           code: "R-04",     manual: true }
  };
  var CRITERIA_ORDER = ["health", "R-01", "R-02", "R-05", "R-02-fc", "R-04"];

  var STEPS = [
    { id: "build",   label: "Building the same release twice", lane: "both" },
    { id: "startA",  label: "Starting Copy A",                 lane: "A" },
    { id: "startB",  label: "Starting Copy B",                 lane: "B" },
    { id: "order",   label: "Placing test order",              lane: "both" },
    { id: "inbox",   label: "Watching receipt inboxes",        lane: "both" },
    { id: "qr",      label: "Decoding payment QR",             lane: "both" },
    { id: "restart", label: "Restarting both copies",          lane: "both" },
    { id: "reread",  label: "Re-reading orders",               lane: "both" },
    { id: "compare", label: "Comparing results",               lane: "both" }
  ];

  var TARGETS = {
    app1: { id: "app1", name: "UrbanCraft", kind: "agency build",   label: "App 1 · UrbanCraft (agency build)" },
    app2: { id: "app2", name: "UrbanCraft", kind: "handover build", label: "App 2 · UrbanCraft (handover build)" }
  };
  var SCENARIOS = {
    "upi-dev-hardcoded": { id: "upi-dev-hardcoded", label: "Payment QR hard-wired to another payee" },
    "agency-fallback":   { id: "agency-fallback",   label: "Email and payments lean on the agency's accounts" },
    "fake-success":      { id: "fake-success",      label: "Screen says success, nothing was sent" },
    "volatile-store":    { id: "volatile-store",    label: "Orders live in memory only" },
    "observer-down":     { id: "observer-down",     label: "Receipt inbox unreachable (inconclusive example)" }
  };

  /* ------------------------------------------------------------------ pure derivations */
  function outcomeOf(side) {
    if (side == null) return null;
    if (typeof side === "string") return side;
    return side.outcome == null ? null : side.outcome;
  }

  /* PASS/PASS -> BOTH_PASS, PASS/FAIL -> CLIENT_GAP, FAIL/PASS -> REVERSE_GAP,
     FAIL/FAIL -> BOTH_FAIL, any BLOCKED (or anything unknown) -> INCONCLUSIVE.
     First argument is Copy A (baseline), second is Copy B (clientOnly). */
  function deriveComparison(baseline, clientOnly) {
    var a = outcomeOf(baseline), b = outcomeOf(clientOnly);
    if (OUTCOMES.indexOf(a) < 0 || OUTCOMES.indexOf(b) < 0) return "INCONCLUSIVE";
    if (a === "BLOCKED" || b === "BLOCKED") return "INCONCLUSIVE";
    if (a === "PASS" && b === "PASS") return "BOTH_PASS";
    if (a === "PASS" && b === "FAIL") return "CLIENT_GAP";
    if (a === "FAIL" && b === "PASS") return "REVERSE_GAP";
    return "BOTH_FAIL";
  }

  /* A confirmed failure is a FAIL outcome seen by a healthy observer. */
  function isConfirmedFail(side) {
    if (outcomeOf(side) !== "FAIL") return false;
    if (side && typeof side === "object" && side.observerHealthy === false) return false;
    return true;
  }

  /* Four-level precedence. rows: [{baseline, clientOnly, comparison, manual, pending}]
     opts: {stale, incomplete}. Returns {level: 1..4, text}. */
  function deriveHeadline(rows, opts) {
    opts = opts || {};
    rows = rows || [];
    var anyFail = false, anyIncomplete = !!(opts.stale || opts.incomplete) || rows.length === 0, anyManualPending = false;
    rows.forEach(function (r) {
      if (r.manual && (r.pending || r.comparison === "PENDING" || (outcomeOf(r.baseline) == null && outcomeOf(r.clientOnly) == null))) {
        anyManualPending = true;
        return;
      }
      var a = outcomeOf(r.baseline), b = outcomeOf(r.clientOnly);
      if (isConfirmedFail(r.baseline) || isConfirmedFail(r.clientOnly) ||
          r.comparison === "CLIENT_GAP" || r.comparison === "REVERSE_GAP" || r.comparison === "BOTH_FAIL") anyFail = true;
      if (a === "BLOCKED" || b === "BLOCKED" || r.comparison === "INCONCLUSIVE" ||
          (a === "FAIL" && r.baseline && r.baseline.observerHealthy === false) ||
          (b === "FAIL" && r.clientOnly && r.clientOnly.observerHealthy === false) ||
          (a == null && b == null && !r.manual)) anyIncomplete = true;
    });
    var level = anyFail ? 1 : anyIncomplete ? 2 : anyManualPending ? 3 : 4;
    return { level: level, text: HEADLINES[level - 1] };
  }

  /* ------------------------------------------------------------------ small utilities */
  function hex(bytes) { var s = ""; for (var i = 0; i < bytes.length; i++) s += ("0" + bytes[i].toString(16)).slice(-2); return s; }
  function randomHex(nBytes) {
    var a = new Uint8Array(nBytes);
    if (W.crypto && W.crypto.getRandomValues) W.crypto.getRandomValues(a);
    else for (var i = 0; i < nBytes; i++) a[i] = Math.floor(Math.random() * 256);
    return hex(a);
  }
  function strSeed(s) {
    var h = 1779033703 ^ s.length;
    for (var i = 0; i < s.length; i++) { h = Math.imul(h ^ s.charCodeAt(i), 3432918353); h = (h << 13) | (h >>> 19); }
    return (h ^ (h >>> 16)) >>> 0;
  }
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  /* Synthetic, deterministic 64-hex "digest" for demo data (NOT a real hash). */
  function fakeDigest(seed) {
    var r = mulberry32(strSeed(seed)), out = "";
    for (var i = 0; i < 8; i++) out += ("00000000" + Math.floor(r() * 4294967296).toString(16)).slice(-8);
    return "sha256:" + out;
  }
  function nowUtc() { return new Date().toISOString().replace(/\.\d{3}Z$/, "Z"); }
  function clockTs() { return new Date().toISOString().slice(11, 23); }
  function shortDigest(d) { return d ? String(d).replace(/^sha256:/, "").slice(0, 8) + "…" : "unknown"; }
  function catalog(id) { return CRITERIA[id] || { id: id, label: id, code: id, manual: false }; }

  /* ------------------------------------------------------------------ storage (sessionStorage, safe) */
  function ssGet(k) { try { return W.sessionStorage.getItem(k); } catch (e) { return null; } }
  function ssSet(k, v) { try { W.sessionStorage.setItem(k, v); return true; } catch (e) { return false; } }
  function saveResult(result) {
    if (!result || !result.runId) return false;
    ssSet("ad.last", result.runId);
    return ssSet("ad.result." + result.runId, JSON.stringify(result));
  }
  function loadResult(runId) {
    var raw = ssGet("ad.result." + runId);
    if (!raw) return null;
    try { return JSON.parse(raw); } catch (e) { return null; }
  }
  function lastRunId() { return ssGet("ad.last"); }
  function loadHistory(runId) { var raw = ssGet("ad.history." + runId); if (!raw) return null; try { return JSON.parse(raw); } catch (e) { return null; } }
  function saveHistory(runId, entries) { return ssSet("ad.history." + runId, JSON.stringify(entries)); }

  /* ------------------------------------------------------------------ secret detector (never echo) */
  var SECRET_PATTERNS = [
    /-----BEGIN [A-Z ]*(PRIVATE KEY|CERTIFICATE)/i,
    /\bsk-[A-Za-z0-9_-]{16,}/,
    /\bAKIA[0-9A-Z]{16}\b/,
    /\bgh[pousr]_[A-Za-z0-9]{20,}/,
    /\bxox[abprs]-[A-Za-z0-9-]{10,}/,
    /\bAIza[0-9A-Za-z_-]{30,}/,
    /\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\./,
    /\bbearer\s+[A-Za-z0-9._~+\/-]{16,}/i,
    /\b(pass(word|wd)?|passphrase|secret|api[_ -]?key|access[_ -]?key|private[_ -]?key|auth[_ -]?token|token|otp|cvv|pin)\b\s*[:=]/i,
    /\b(my|the|our)\s+(password|passphrase|secret key|api key|token)\b/i,
    /[A-Za-z0-9+\/_-]{40,}={0,2}/
  ];
  function looksSecret(s) {
    if (typeof s !== "string") return false;
    for (var i = 0; i < SECRET_PATTERNS.length; i++) if (SECRET_PATTERNS[i].test(s)) return true;
    return false;
  }

  /* ------------------------------------------------------------------ redaction */
  function maskAddr(s) {
    return String(s).replace(/([A-Za-z0-9._-])([A-Za-z0-9._-]*?)([A-Za-z0-9._-])?@([A-Za-z0-9.-]+)/g, function (m, a, mid, z, dom) {
      return a + "***" + (z || "") + "@" + dom;
    });
  }
  function redact(value) {
    if (typeof value === "string") return maskAddr(value);
    if (Array.isArray(value)) return value.map(redact);
    if (value && typeof value === "object") {
      var out = {};
      Object.keys(value).forEach(function (k) { out[k] = redact(value[k]); });
      return out;
    }
    return value;
  }

  /* ------------------------------------------------------------------ result normalisation */
  function normSide(s) {
    if (s == null) return null;
    if (typeof s === "string") return { outcome: s, correlationId: null, profileDigest: null, observerHealthy: null, reason: null, evidenceIds: [] };
    return {
      outcome: s.outcome == null ? null : String(s.outcome).toUpperCase(),
      correlationId: s.correlationId || null,
      profileDigest: s.profileDigest || null,
      observerHealthy: typeof s.observerHealthy === "boolean" ? s.observerHealthy : null,
      reason: s.reason || null,
      evidenceIds: Array.isArray(s.evidenceIds) ? s.evidenceIds.slice() : []
    };
  }
  function normRow(r) {
    var cat = catalog(r.criterion);
    var a = normSide(r.baseline), b = normSide(r.clientOnly);
    var manual = !!(r.manual || cat.manual);
    var pending = !!(r.pending || (manual && (!a || a.outcome == null) && (!b || b.outcome == null)));
    var comparison = r.comparison;
    // Live rows keep the backend's comparison: it already accounts for stale, disputed and quarantined evidence.
    if (!r.lockComparison && !pending && a && b && OUTCOMES.indexOf(a.outcome) >= 0 && OUTCOMES.indexOf(b.outcome) >= 0) comparison = deriveComparison(a, b);
    if (pending) comparison = "PENDING";
    if (COMPARISONS.indexOf(comparison) < 0 && comparison !== "PENDING") comparison = "INCONCLUSIVE";
    return {
      criterion: r.criterion,
      label: r.label || cat.label,
      code: r.code || cat.code,
      manual: manual,
      pending: pending,
      baseline: a,
      clientOnly: b,
      comparison: comparison,
      reasonCodes: Array.isArray(r.reasonCodes) ? r.reasonCodes.slice() : [],
      explanation: r.explanation || "",
      timing: r.timing || null,
      status: r.status || null,
      supporting: !!r.supporting
    };
  }
  /* Accepts a raw (live or demo) result and returns the shape the UI uses. The
     headline is always re-derived locally with the 4-level precedence. */
  function normalizeResult(raw, extra) {
    extra = extra || {};
    var rows = (raw.rows || []).map(normRow);
    var head = deriveHeadline(rows, { stale: !!raw.stale, incomplete: !!raw.incomplete });
    var tier = TIERS.indexOf(raw.provenanceTier) >= 0 ? raw.provenanceTier : "SUMMARY ONLY";
    return {
      runId: raw.runId || extra.runId || "run_unknown",
      checkId: raw.checkId || extra.checkId || null,
      headline: head.text,
      headlineLevel: head.level,
      serverHeadline: raw.headline || null,
      rows: rows,
      observedUtc: raw.observedUtc || nowUtc(),
      buildDigestShort: raw.buildDigestShort || shortDigest(raw.buildDigest),
      buildDigest: raw.buildDigest || null,
      criterionRevision: raw.criterionRevision || "unknown",
      provenanceTier: tier,
      stale: !!raw.stale,
      incomplete: !!raw.incomplete,
      limitations: Array.isArray(raw.limitations) ? raw.limitations.slice() : [],
      synthetic: raw.synthetic != null ? !!raw.synthetic : tier === "SIMULATION",
      context: raw.context || extra.context || null,
      windowSeconds: raw.windowSeconds || null,
      source: raw.source || extra.source || null
    };
  }

  /* ------------------------------------------------------------------ demo provider */
  var DEMO_TEXT = {
    pass: {
      "health":  "The storefront answered its health check inside the window.",
      "R-01":    "The test order was still listed after both copies restarted.",
      "R-02":    "One matching receipt reached the independent mail inbox inside the window.",
      "R-05":    "The decoded payment QR named the buyer's UPI ID.",
      "R-02-fc": "With email disconnected, the app showed an honest error and sent nothing."
    },
    codesPass: { "health": "HEALTH_OK", "R-01": "STATE_RETAINED", "R-02": "RECEIPT_MATCHED_IN_WINDOW", "R-05": "PAYEE_MATCH", "R-02-fc": "HONEST_FAILURE_SHOWN" }
  };

  function outcomesFor(target, scenario) {
    var o = { "health": ["PASS", "PASS"], "R-01": ["PASS", "PASS"], "R-02": ["PASS", "PASS"], "R-05": ["PASS", "PASS"], "R-02-fc": ["PASS", "PASS"] };
    if (target !== "app1") return o;
    if (scenario === "upi-dev-hardcoded") o["R-05"] = ["FAIL", "FAIL"];
    else if (scenario === "agency-fallback") o["R-02"] = ["PASS", "FAIL"];
    else if (scenario === "fake-success") { o["R-02"] = ["FAIL", "FAIL"]; o["R-02-fc"] = ["FAIL", "FAIL"]; }
    else if (scenario === "volatile-store") o["R-01"] = ["FAIL", "FAIL"];
    else if (scenario === "observer-down") { o["R-02"] = ["BLOCKED", "BLOCKED"]; o["R-02-fc"] = ["BLOCKED", "BLOCKED"]; }
    return o;
  }

  function demoReason(crit, outcome, copy, scenario, ctx) {
    if (outcome === "PASS") return DEMO_TEXT.pass[crit];
    if (outcome === "BLOCKED") return "The independent receipt reader was unreachable, so the receipt count is unknown.";
    if (crit === "R-05") return "The decoded payment QR named dev-agency@testupi, not " + ctx.vpa + ".";
    if (crit === "R-01") return "The test order was missing after restart, with a healthy observer.";
    if (crit === "R-02" && scenario === "fake-success") return "The screen reported success, but the independent mail inbox saw no receipt during the window.";
    if (crit === "R-02") return "No matching receipt reached the independent mail inbox during the window, with a healthy observer.";
    if (crit === "R-02-fc") return "With email disconnected, the app still told the customer it had worked.";
    return "The observer recorded a result that did not match the expectation.";
  }
  function demoCode(crit, outcome, scenario) {
    if (outcome === "PASS") return DEMO_TEXT.codesPass[crit];
    if (outcome === "BLOCKED") return "OBSERVER_UNAVAILABLE";
    if (crit === "R-05") return "PAYEE_MISMATCH";
    if (crit === "R-01") return "STATE_LOST_ON_RESTART";
    if (crit === "R-02" && scenario === "fake-success") return "CLAIM_NOT_CORROBORATED";
    if (crit === "R-02-fc") return "SUCCESS_SHOWN_WITHOUT_EMAIL";
    return "NO_MATCH_IN_WINDOW";
  }
  function demoExplanation(crit, comparison, scenario) {
    var by = {
      "R-05": {
        BOTH_FAIL: "In both copies the payment QR named a different payee than your UPI ID. Treat it as a repair request.",
        BOTH_PASS: "In both copies the payment QR named your UPI ID."
      },
      "R-02": {
        CLIENT_GAP: "Receipts arrived with your developer's accounts connected but not with only yours. Treat it as a repair request.",
        BOTH_FAIL: scenario === "fake-success" ? "The app said the email was sent, but the independent inbox saw nothing in either copy." : "No receipt reached the independent inbox in either copy.",
        BOTH_PASS: "Customers get a receipt with or without your developer's accounts.",
        INCONCLUSIVE: "The receipt inbox could not be read, so this check cannot be decided yet."
      },
      "R-02-fc": {
        BOTH_FAIL: "With email disconnected the app still showed success instead of a clear error. Treat it as a repair request.",
        BOTH_PASS: "When email is disconnected the app says so plainly instead of pretending.",
        INCONCLUSIVE: "The receipt inbox could not be read, so this check cannot be decided yet."
      },
      "R-01": {
        BOTH_FAIL: "Test orders were gone after both copies restarted. Treat it as a repair request.",
        BOTH_PASS: "Orders are still there after a restart, in both copies."
      },
      "health": { BOTH_PASS: "The storefront opens in both copies." }
    };
    return (by[crit] && by[crit][comparison]) || "See the technical report for the observer's notes.";
  }

  function demoTiming(crit, outcomes, rng) {
    var cfg = { "health": [3, 12], "R-02": [5, 20], "R-05": [4, 15], "R-02-fc": [5, 20], "R-01": [8, 24] }[crit];
    if (!cfg) return null;
    function arr(o) {
      if (o !== "PASS") return [];
      var span = cfg[0] * 0.75;
      return [Math.round((0.35 + rng() * span * 0.8) * 10) / 10];
    }
    return { windowSeconds: cfg[0], lateHorizonSeconds: cfg[1], arrivals: { baseline: arr(outcomes[0]), clientOnly: arr(outcomes[1]) } };
  }

  function demoResult(cfg, ids) {
    var rng = mulberry32(strSeed(ids.runId));
    var out = outcomesFor(cfg.target, cfg.scenario);
    var vpa = cfg.vpa || "buyer-store@testupi";
    var ctx = { vpa: vpa };
    var digest = fakeDigest("build:" + cfg.target + ":" + (cfg.scenario || "clean"));
    var profA = fakeDigest("profile:A"), profB = fakeDigest("profile:B");
    var short = ids.runId.slice(4, 8);
    var rows = CRITERIA_ORDER.map(function (id) {
      var cat = catalog(id);
      if (cat.manual) {
        return {
          criterion: id, label: cat.label, code: cat.code, manual: true, pending: true,
          baseline: null, clientOnly: null, comparison: "PENDING", reasonCodes: ["MANUAL_PENDING"],
          explanation: "A named person has to follow the README on a clean machine and record the result. AfterDev cannot do this part for you."
        };
      }
      var pair = out[id];
      var unhealthy = pair[0] === "BLOCKED";
      function side(copy, o, prof) {
        return {
          outcome: o,
          correlationId: "ord-" + short + "-" + id.toLowerCase().replace(/[^a-z0-9]/g, "") + "-" + copy,
          profileDigest: prof,
          observerHealthy: o !== "BLOCKED",
          reason: demoReason(id, o, copy, cfg.scenario, ctx),
          evidenceIds: ["sim-" + short + "-" + id.toLowerCase().replace(/[^a-z0-9]/g, "") + "-" + copy]
        };
      }
      var A = side("A", pair[0], profA), B = side("B", pair[1], profB);
      var cmp = deriveComparison(A, B);
      var codes = [demoCode(id, pair[0], cfg.scenario)];
      if (pair[1] !== pair[0]) codes.push(demoCode(id, pair[1], cfg.scenario));
      return {
        criterion: id, label: cat.label, code: cat.code, manual: false, pending: false,
        baseline: A, clientOnly: B, comparison: cmp, reasonCodes: codes,
        explanation: demoExplanation(id, cmp, cfg.scenario),
        timing: demoTiming(id, pair, rng)
      };
    });
    var head = deriveHeadline(rows, { stale: false });
    return {
      runId: ids.runId, checkId: ids.checkId,
      headline: head.text,
      rows: rows,
      observedUtc: nowUtc(),
      buildDigestShort: shortDigest(digest),
      buildDigest: digest,
      criterionRevision: "demo-v1",
      provenanceTier: "SIMULATION",
      stale: false,
      synthetic: true,
      windowSeconds: 5,
      limitations: [
        "No checking server was connected, so this run was simulated in your browser. Your real app was not built, started or observed.",
        "No payment was made or settled, and no real bank, UPI network or mail provider was involved.",
        "Whether every agency account, key and domain has really been handed over. This check looks at behaviour, not ownership records.",
        "Code quality, security review, performance under load, and hosting or renewal ownership.",
        "Setting the app up from its README: a person has to try that by hand and record the result."
      ],
      context: {
        target: cfg.target, targetLabel: (TARGETS[cfg.target] || {}).label || cfg.target,
        scenario: cfg.target === "app1" ? cfg.scenario : null,
        scenarioLabel: cfg.target === "app1" && SCENARIOS[cfg.scenario] ? SCENARIOS[cfg.scenario].label : null,
        business: cfg.business || null, expectedVpa: vpa
      },
      source: "demo"
    };
  }

  /* Timeline of neutral events. Never contains pass/fail words. */
  function demoTimeline(cfg, ids, rng) {
    var ev = [], t = 0;
    function j(base, spread) { return Math.max(60, Math.round(base + (rng() * 2 - 1) * spread)); }
    function step(id, status, at) { ev.push({ at: at, kind: "step", step: id, status: status }); }
    function log(lane, text, at) { ev.push({ at: at, kind: "log", lane: lane, text: text }); }
    var short = ids.runId.slice(4, 12), digest = fakeDigest("build:" + cfg.target + ":" + (cfg.scenario || "clean"));
    var sd = shortDigest(digest).replace("…", "");
    var down = cfg.target === "app1" && cfg.scenario === "observer-down";

    /* 1 build */
    step("build", "running", t);
    log("both", "builder  pinning toolchain, reading lockfile", t + j(250, 80));
    log("both", "builder  build #1 started from release tag", t + j(600, 120));
    log("both", "builder  build #2 started from release tag", t + j(950, 120));
    ev.push({ at: t + j(1350, 150), kind: "digest", digest: digest });
    log("both", "builder  both digests compared: sha256:" + sd + "…", t + j(1450, 100));
    t += j(1750, 200); step("build", "done", t);

    /* 2/3 start copies */
    t += j(120, 40); step("startA", "running", t);
    log("A", "app-A    :4101 booting with agency accounts attached", t + j(260, 60));
    t += j(200, 60); step("startB", "running", t);
    log("B", "app-B    :4102 booting with agency accounts removed", t + j(260, 60));
    log("A", "app-A    :4101 waiting for /health", t + j(520, 80));
    log("B", "app-B    :4102 waiting for /health", t + j(620, 80));
    var tA = t + j(900, 150); step("startA", "done", tA);
    var tB = t + j(1050, 150); step("startB", "done", tB);
    t = Math.max(tA, tB);

    /* 4 order */
    t += j(140, 40); step("order", "running", t);
    log("A", "app-A    POST /orders corr " + short.slice(0, 4) + "-A", t + j(220, 50));
    log("B", "app-B    POST /orders corr " + short.slice(0, 4) + "-B", t + j(300, 50));
    log("both", "ledger   2 correlation ids recorded", t + j(560, 60));
    t += j(850, 120); step("order", "done", t);

    /* 5 inbox */
    t += j(100, 30); step("inbox", "running", t);
    log("A", "sink-A   :7101 listening, window open", t + j(180, 50));
    log("B", "sink-B   :7102 waiting for receipt…", t + j(300, 50));
    if (down) {
      log("B", "sink-B   :7102 no heartbeat, retrying…", t + j(760, 80));
      log("A", "sink-A   :7101 no heartbeat, retrying…", t + j(880, 80));
      log("both", "observer reader unreachable, giving up on this step", t + j(1350, 80));
    } else {
      log("A", "sink-A   :7101 still watching", t + j(800, 80));
      log("B", "sink-B   :7102 still watching", t + j(950, 80));
      log("both", "observer window closed, late horizon still open", t + j(1350, 80));
    }
    t += j(1550, 200); step("inbox", down ? "unfinished" : "done", t);

    /* 6 qr */
    t += j(100, 30); step("qr", "running", t);
    log("A", "camera   frame captured from checkout, copy A", t + j(220, 50));
    log("B", "camera   frame captured from checkout, copy B", t + j(340, 50));
    log("both", "decoder  one payload per frame read", t + j(600, 60));
    t += j(820, 120); step("qr", "done", t);

    /* 7 restart */
    t += j(100, 30); step("restart", "running", t);
    log("A", "app-A    stop signal sent", t + j(200, 50));
    log("B", "app-B    stop signal sent", t + j(280, 50));
    log("A", "app-A    :4101 booting again", t + j(620, 70));
    log("B", "app-B    :4102 booting again", t + j(720, 70));
    t += j(1050, 150); step("restart", "done", t);

    /* 8 reread */
    t += j(100, 30); step("reread", "running", t);
    log("A", "app-A    GET /orders", t + j(220, 50));
    log("B", "app-B    GET /orders", t + j(320, 50));
    log("both", "ledger   2 order listings recorded", t + j(560, 60));
    t += j(800, 120); step("reread", "done", t);

    /* 9 compare */
    t += j(100, 30); step("compare", "running", t);
    log("both", "compare  reading observer ledgers", t + j(220, 50));
    log("both", "compare  pairing copy A and copy B by correlation id", t + j(520, 60));
    t += j(800, 120); step("compare", "done", t);
    ev.push({ at: t + 120, kind: "end" });
    ev.sort(function (x, y) { return x.at - y.at; });
    return ev;
  }

  function demoRun(cfg, handlers) {
    var ids = { checkId: "chk_" + randomHex(4), runId: "run_" + randomHex(4) };
    var rng = mulberry32(strSeed(ids.runId + "t"));
    var timeline = demoTimeline(cfg, ids, rng);
    var timers = [], cancelled = false, startedAt = 0, perf = (W.performance && W.performance.now) ? W.performance : Date;
    var digest = fakeDigest("build:" + cfg.target + ":" + (cfg.scenario || "clean"));
    var handle = {
      mode: "demo", checkId: ids.checkId, runId: ids.runId,
      cancel: function () { cancelled = true; timers.forEach(clearTimeout); timers = []; }
    };
    startedAt = perf.now();
    setTimeout(function () {
      if (cancelled) return;
      if (handlers.onStart) handlers.onStart({ checkId: ids.checkId, runId: ids.runId, buildDigest: digest, mode: "demo" });
      timeline.forEach(function (e) {
        timers.push(setTimeout(function () {
          if (cancelled) return;
          if (e.kind === "end") {
            var res = normalizeResult(demoResult(cfg, ids), { source: "demo" });
            if (handlers.onResult) handlers.onResult(res);
            return;
          }
          var out = { at: Math.round(perf.now() - startedAt), ts: clockTs(), kind: e.kind, step: e.step, status: e.status, lane: e.lane, text: e.text, digest: e.digest };
          if (handlers.onEvent) handlers.onEvent(out);
        }, e.at));
      });
    }, 0);
    return handle;
  }

  /* ------------------------------------------------------------------ live provider */
  // Same origin: the backend serves this site, so the API lives under the same host and port.
  var BASE = "/api/v1";

  /* Scoped credentials live in this closure only: never in storage, a URL, the DOM or a log.
     A page reload forgets them, which is intended. */
  var session = { checkId: null, handoverId: null, buyerToken: null, capability: null, sourceKind: null };
  function forgetSession() { session = { checkId: null, handoverId: null, buyerToken: null, capability: null, sourceKind: null }; }

  function apiError(kind, message, status) { var e = new Error(message); e.kind = kind; e.status = status || null; return e; }
  function http(method, path, body, bearer) {
    var opts = { method: method, headers: { "Accept": "application/json" }, credentials: "same-origin", cache: "no-store", referrerPolicy: "no-referrer" };
    if (bearer) opts.headers["Authorization"] = "Bearer " + bearer;
    if (body !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
    var p;
    try { p = W.fetch(BASE + path, opts); } catch (e) { return Promise.reject(apiError("unreachable", "The AfterDev backend could not be reached.")); }
    return p.then(function (res) {
      if (!res.ok) {
        return res.json().catch(function () { return null; }).then(function (j) {
          // The backend's own detail is a short fixed sentence; show it only if it cannot be a credential.
          var detail = j && typeof j.detail === "string" && j.detail.length < 160 && !looksSecret(j.detail) ? " " + j.detail + "." : "";
          var kind = res.status === 401 || res.status === 403 ? "auth" : res.status === 409 ? "conflict" : "http";
          throw apiError(kind, "The backend answered with status " + res.status + "." + detail, res.status);
        });
      }
      return res.json().catch(function () { throw apiError("parse", "The backend sent something that was not JSON."); });
    }, function () { throw apiError("unreachable", "The AfterDev backend could not be reached."); });
  }
  function enc(s) { return encodeURIComponent(s); }

  /* Steps the runner reports (Project/runner/execution/orchestrator.py PROGRESS_STEPS).
     Live mode shows these instead of the simulation's finer-grained steps. */
  var LIVE_STEPS = [
    { id: "health",      label: "Starting both copies and opening the website", lane: "both" },
    { id: "order",       label: "Placing a test order and watching receipt inboxes", lane: "both" },
    { id: "payment",     label: "Reading the payment QR and payment callback",  lane: "both" },
    { id: "restart",     label: "Restarting both copies",                      lane: "both" },
    { id: "client_only", label: "Checking with only your accounts",            lane: "B" },
    { id: "evaluate",    label: "Comparing results",                           lane: "both" }
  ];
  var LIVE_STEP_STATE = { pending: "pending", running: "running", done: "done", could_not_finish: "unfinished" };
  var RUN_TERMINAL = { COMPLETED: true, ABORTED: true, ERRORED: true };
  var RUN_LIMIT_MS = 20 * 60 * 1000;
  // Owned test storefronts the backend can run today (gap 6 adds real apps through the isolated provider).
  var REHEARSAL_SOURCE = { app1: "fixture-upi-dev-hardcoded", app2: "fixture-healthy" };

  /* ---- buyer: create the check. Only the business name is sent; the UPI ID, receipt
     email and links stay in this browser tab until the backend agrees to store them. */
  function handoverLink(capability) {
    return W.location.origin + W.location.pathname + "?mode=live#handover=" + capability;
  }
  function liveCreateCheck(cfg) {
    forgetSession();
    return http("POST", "/checks", { businessName: cfg.business || null }).then(function (chk) {
      if (!chk || !chk.checkId || !chk.buyerToken || !chk.handoverCapability) throw apiError("parse", "The backend did not return a complete check.");
      // chk.developerToken is dropped on purpose: the developer gets their own by opening the link.
      session = { checkId: chk.checkId, handoverId: chk.handoverId, buyerToken: chk.buyerToken, capability: chk.handoverCapability, sourceKind: null };
      return { checkId: chk.checkId, handoverId: chk.handoverId, link: handoverLink(chk.handoverCapability), expiresAtEpoch: chk.expiresAtEpoch || null };
    });
  }
  function needSession() {
    return session.checkId && session.buyerToken ? null :
      apiError("session", "This tab no longer holds the check's access. Start again from step 01.");
  }
  function liveHandoverStatus() {
    var e = needSession(); if (e) return Promise.reject(e);
    return http("GET", "/checks/" + enc(session.checkId), undefined, session.buyerToken).then(function (h) {
      if (!(h && h.handoverSubmitted)) return { submitted: false };
      return http("GET", "/handovers/" + enc(session.handoverId), undefined, session.buyerToken).then(function (ho) {
        var handle = ho && ho.submission && ho.submission.sourceHandle;
        var src = (ho && ho.sources || []).filter(function (x) { return x.sourceHandle === handle; })[0];
        session.sourceKind = src ? src.kind : null;
        return { submitted: true, sourceHandle: handle || null, sourceKind: session.sourceKind };
      });
    });
  }

  /* ---- developer: exchange the one-use capability, then pick a registered source. */
  var dev = { handoverId: null, token: null };
  function devExchange(capability) {
    dev = { handoverId: null, token: null };
    return http("POST", "/handovers/exchange", { capability: capability }).then(function (x) {
      if (!x || !x.developerToken || !x.handoverId) throw apiError("parse", "The backend did not return a developer session.");
      dev = { handoverId: x.handoverId, token: x.developerToken };
      return devLoad();
    });
  }
  function devLoad() {
    return http("GET", "/handovers/" + enc(dev.handoverId), undefined, dev.token).then(function (h) {
      return { handoverId: h.id, submitted: !!h.submission, sources: (h.sources || []).slice(), agencyResourceNames: (h.agencyResourceNames || []).slice() };
    });
  }
  function devSubmit(source, agencyResourceNames) {
    if (!dev.token) return Promise.reject(apiError("session", "Open the handover link again to continue."));
    return http("PUT", "/handovers/" + enc(dev.handoverId), {
      sourceHandle: source.sourceHandle, sourceRef: source.sourceRef, recipeId: source.recipeId,
      agencyResourceNames: (agencyResourceNames || []).slice(0, 3)
    }, dev.token).then(function (r) { dev = { handoverId: null, token: null }; return r; });
  }

  /* ---- rehearsal (labelled in the UI): the buyer's tab plays the developer and hands over an
     owned test storefront, using the capability it was given. */
  function liveRehearsalHandover(target) {
    var e = needSession(); if (e) return Promise.reject(e);
    var resume = dev.token && dev.handoverId === session.handoverId;
    if (!session.capability && !resume) return Promise.reject(apiError("conflict", "The handover link was already used. Ask your developer to submit, or start again."));
    var cap = session.capability;
    session.capability = null;
    var want = REHEARSAL_SOURCE[target] || REHEARSAL_SOURCE.app2;
    return (resume ? devLoad() : devExchange(cap)).then(function (h) {
      var src = h.sources.filter(function (s) { return s.sourceHandle === want; })[0];
      if (!src) throw apiError("http", "The backend does not offer the test storefront " + want + ".");
      return devSubmit(src, h.agencyResourceNames).then(function () { session.sourceKind = src.kind; return { sourceHandle: src.sourceHandle, rehearsal: true }; });
    });
  }

  function liveGetResult(runId, extra) {
    var e = needSession(); if (e) return Promise.reject(e);
    return http("GET", "/runs/" + enc(runId) + "/result", undefined, session.buyerToken).then(function (raw) {
      var mapped = fromBackendResult(raw, runId);
      mapped.synthetic = session.sourceKind === "fixture";
      var res = normalizeResult(mapped, { runId: runId, source: "live", checkId: (extra && extra.checkId) || session.checkId, context: extra && extra.context });
      return applyServerHeadline(res, mapped);
    });
  }

  /* ---- buyer: start a run and poll it with the bearer header. EventSource cannot send
     headers and the token must never go in a query string. */
  function liveRun(cfg, handlers) {
    var cancelled = false, finished = false, pollTimer = null, seen = {};
    var handle = { mode: "live", checkId: session.checkId, runId: null, cancel: function () {
      if (cancelled || finished) return;
      cancelled = true; clearTimeout(pollTimer);
      if (handle.runId && session.buyerToken) http("POST", "/runs/" + enc(handle.runId) + "/cancel", undefined, session.buyerToken).catch(function () {});
    } };
    function fail(e) { if (cancelled || finished) return; finished = true; clearTimeout(pollTimer); if (handlers.onError) handlers.onError(e); }
    function emitSteps(run) {
      (run.steps || []).forEach(function (s) {
        var st = LIVE_STEP_STATE[s.state];
        if (!st || seen[s.step] === st) return;
        seen[s.step] = st;
        if (handlers.onEvent) handlers.onEvent({ kind: "step", step: s.step, status: st, ts: clockTs(), at: 0 });
        if (st !== "pending" && handlers.onEvent) handlers.onEvent({ kind: "log", lane: "both", text: "runner   " + s.step + " " + s.state.replace(/_/g, " "), ts: clockTs(), at: 0 });
      });
    }
    function poll(runId, startedAt) {
      if (cancelled || finished) return;
      if (Date.now() - startedAt > RUN_LIMIT_MS) return fail(apiError("timeout", "The run took longer than 20 minutes. It may still be running on the backend."));
      http("GET", "/runs/" + enc(runId), undefined, session.buyerToken).then(function (run) {
        if (cancelled || finished) return;
        emitSteps(run);
        if (!RUN_TERMINAL[run.state]) { pollTimer = setTimeout(function () { poll(runId, startedAt); }, 1500); return; }
        if (run.state !== "COMPLETED") return fail(apiError("run", "The runner stopped with state " + run.state + "."));
        finished = true;
        var context = cfg.rehearsal ? { targetLabel: "Rehearsal · owned test storefront · Demo data · synthetic" } :
          session.sourceKind === "fixture" ? { targetLabel: "Owned test storefront · Demo data · synthetic" } : null;
        liveGetResult(runId, { checkId: run.checkId, context: context }).then(function (res) { if (!cancelled && handlers.onResult) handlers.onResult(res); },
          function (e) {
            finished = false;
            fail(e && e.status === 404 ? apiError("run", "The run finished but no result was published. The independent evaluator may have rejected the evidence.") : e);
          });
      }, fail);
    }
    var e = needSession();
    if (e) { setTimeout(function () { fail(e); }, 0); return handle; }
    http("POST", "/checks/" + enc(session.checkId) + "/runs", { rehearsal: !!cfg.rehearsal }, session.buyerToken)
      .then(function (run) {
        var runId = run && (run.runId || run.id);
        if (cancelled) {
          if (runId) http("POST", "/runs/" + enc(runId) + "/cancel", undefined, session.buyerToken).catch(function () {});
          return;
        }
        if (!runId) throw apiError("parse", "The backend did not return a run id.");
        handle.runId = runId;
        if (handlers.onStart) handlers.onStart({ checkId: session.checkId, runId: runId, buildDigest: null, mode: "live" });
        poll(runId, Date.now());
      })
      .catch(fail);
    return handle;
  }

  /* ------------------------------------------------------------------ mode + public run API */
  function currentMode() {
    try { return /[?&]mode=live\b/.test(W.location.search) ? "live" : "demo"; } catch (e) { return "demo"; }
  }
  function run(cfg, handlers) {
    handlers = handlers || {};
    return currentMode() === "live" ? liveRun(cfg, handlers) : demoRun(cfg, handlers);
  }
  /* Result for a known run id (report page). The browser keeps the result it was shown; a new
     tab has no credentials, so live mode only asks the backend while this tab holds them. */
  function fetchResult(runId) {
    var cached = loadResult(runId);
    if (cached) return Promise.resolve(cached);
    if (currentMode() === "live" && !needSession()) return liveGetResult(runId);
    return Promise.resolve(null);
  }
  function liveHistory(checkId) {
    var e = needSession(); if (e) return Promise.reject(e);
    return http("GET", "/checks/" + enc(checkId) + "/history", undefined, session.buyerToken);
  }
  var DECISION_KIND = { ACCEPT: "accept", DEFER: "defer", ACCEPT_WITH_EXCEPTIONS: "exceptions" };
  function postDecision(checkId, decision) {
    if (currentMode() !== "live" || needSession()) return Promise.resolve({ ok: true, local: true });
    // Backend Decision model: {decision, note, runId}; extra fields are refused, so fold them into the note.
    var parts = [];
    if (decision.decidedBy) parts.push("Decided by " + decision.decidedBy + ".");
    if (decision.exceptions && decision.exceptions.length) parts.push("Exceptions: " + decision.exceptions.join("; ") + ".");
    if (decision.note) parts.push(decision.note);
    return http("POST", "/checks/" + enc(checkId) + "/decisions", {
      decision: DECISION_KIND[decision.decision] || "defer", note: parts.join(" ").slice(0, 2000), runId: decision.runId || null
    }, session.buyerToken);
  }
  function hasSession() { return !needSession(); }
  /* Backend result view (Project/runner/evidence/verdict_applier.py build_view) -> the shape
     normalizeResult reads. Rows carry outcomes as strings (baselineOutcome / clientOnlyOutcome);
     R-04 is a "human" row with humanStatus; rows with required:false are supporting
     diagnostics and do not count toward the headline. */
  var SERVER_LEVEL = { needs_fixing: 1, could_not_finish: 2, ready_with_notes: 3, all_passed: 4 };
  function backendRow(r) {
    var human = r.kind === "human";
    // The backend's row status already applies stale, disputed, superseded and quarantined
    // evidence (verdict_applier.status). An UNFINISHED row never reads as a pass or a fail.
    var unfinished = r.status === "UNFINISHED";
    var a, b;
    if (human) {
      var hs = r.humanStatus && r.humanStatus !== "PENDING" ? String(r.humanStatus).toUpperCase() : null;
      if (hs && unfinished) hs = "BLOCKED";
      a = hs ? { outcome: hs } : null; b = hs ? { outcome: hs } : null;
    } else {
      a = { outcome: unfinished && r.baselineOutcome !== "BLOCKED" && r.baselineOutcome != null ? "BLOCKED" : r.baselineOutcome || null };
      b = { outcome: unfinished && r.clientOnlyOutcome !== "BLOCKED" && r.clientOnlyOutcome != null ? "BLOCKED" : r.clientOnlyOutcome || null };
    }
    var why = [];
    if (r.stale) why.push("the evidence is out of date");
    if (r.disputed) why.push("you disputed it");
    if (r.superseded) why.push("a newer run replaced it");
    if (r.evidenceQuarantined || r.comparisonQuarantined) why.push("its evidence was set aside");
    var explanation = r.explanation || "";
    if (unfinished && why.length) explanation = (explanation ? explanation + " " : "") + "Not counted as a pass or a fail because " + why.join(", ") + ".";
    var known = !!CRITERIA[r.criterion];
    return {
      criterion: r.criterion,
      label: known ? null : (r.criterion + (r.label ? " · " + r.label : "")),
      manual: human,
      pending: human && (!r.humanStatus || r.humanStatus === "PENDING") && !unfinished,
      baseline: a, clientOnly: b,
      comparison: unfinished ? "INCONCLUSIVE" : r.comparison || (human ? "PENDING" : "INCONCLUSIVE"),
      lockComparison: true,
      reasonCodes: Array.isArray(r.reasonCodes) ? r.reasonCodes : [],
      explanation: explanation,
      required: r.required !== false,
      supporting: r.required === false,
      status: r.status || null
    };
  }
  function fromBackendResult(raw, runId) {
    var all = (raw.rows || []).map(backendRow);
    return {
      runId: raw.runId || runId,
      rows: all.filter(function (r) { return r.required; }),
      supportingRows: all.filter(function (r) { return !r.required; }),
      observedUtc: raw.observedUtc,
      buildDigestShort: raw.buildDigestShort || null,
      buildDigest: raw.buildDigest || null,
      criterionRevision: Array.isArray(raw.criterionRevision) ? raw.criterionRevision.join(", ") : raw.criterionRevision,
      provenanceTier: raw.provenanceTier,
      stale: !!raw.stale,
      incomplete: !(raw.rows || []).length,
      limitations: Array.isArray(raw.limitations) ? raw.limitations : [],
      headline: raw.headline || null,
      headlineKey: raw.headlineKey || null,
      synthetic: false
    };
  }
  /* Live headline: the backend applies the full verdict map (required set, advisory rows,
     provenance minimum, R-02-fc client-only rule), so its headlineKey is used. The local
     derivation is the fallback when the key is missing, and a disagreement is recorded. */
  function applyServerHeadline(res, mapped) {
    var server = SERVER_LEVEL[mapped.headlineKey];
    res.localHeadlineLevel = res.headlineLevel;
    if (server) { res.headlineLevel = server; res.headline = HEADLINES[server - 1]; }
    res.headlineMismatch = !!server && server !== res.localHeadlineLevel;
    res.serverHeadlineKey = mapped.headlineKey || null;
    res.supportingRows = mapped.supportingRows.map(normRow);
    return res;
  }

  /* ------------------------------------------------------------------ SHA-256 hash chain */
  function sha256Hex(str) {
    var subtle = W.crypto && W.crypto.subtle;
    if (!subtle) return Promise.reject(new Error("crypto.subtle is not available in this context."));
    return subtle.digest("SHA-256", new TextEncoder().encode(str)).then(function (buf) { return hex(new Uint8Array(buf)); });
  }
  function canonicalEntry(e, prev) { return JSON.stringify([e.seq, e.type, e.utc, e.actor, e.detail, prev]); }
  function chainBuild(entries) {
    var out = [], prev = ZERO_HASH;
    return entries.reduce(function (p, e, i) {
      return p.then(function () {
        var x = { seq: i + 1, type: e.type, utc: e.utc, actor: e.actor, detail: e.detail, note: e.note || null };
        return sha256Hex(canonicalEntry(x, prev)).then(function (h) { x.prevHash = prev; x.hash = h; prev = h; out.push(x); });
      });
    }, Promise.resolve()).then(function () { return out; });
  }
  function chainAppend(entries, e) {
    var last = entries.length ? entries[entries.length - 1].hash : ZERO_HASH;
    var x = { seq: entries.length + 1, type: e.type, utc: e.utc || nowUtc(), actor: e.actor, detail: e.detail, note: e.note || null };
    return sha256Hex(canonicalEntry(x, last)).then(function (h) { x.prevHash = last; x.hash = h; return x; });
  }
  /* Recomputes every hash. Returns {ok, count, brokenAt} (brokenAt is a seq number). */
  function chainVerify(entries) {
    var prev = ZERO_HASH, broken = null;
    return entries.reduce(function (p, e, i) {
      return p.then(function () {
        if (broken) return;
        return sha256Hex(canonicalEntry(e, prev)).then(function (h) {
          if (e.prevHash !== prev || e.hash !== h || e.seq !== i + 1) broken = e.seq || (i + 1);
          prev = e.hash;
        });
      });
    }, Promise.resolve()).then(function () { return { ok: broken === null, count: entries.length, brokenAt: broken }; });
  }
  function seedHistory(result) {
    var t0 = result.observedUtc || nowUtc();
    var base = [
      { type: "RUN_REQUESTED", utc: t0, actor: "buyer (browser)", detail: "Check requested for " + ((result.context && result.context.targetLabel) || "the selected build") + "." },
      { type: "BUILD_PINNED", utc: t0, actor: "builder", detail: "Same release built twice. Digest " + (result.buildDigestShort || "unknown") + "." },
      { type: "OBSERVATIONS_RECORDED", utc: t0, actor: "observers", detail: result.rows.filter(function (r) { return !r.manual; }).length + " automated checks observed from outside the app." },
      { type: "RESULT_PUBLISHED", utc: t0, actor: "comparer", detail: "Headline: " + result.headline + ". Provenance tier " + result.provenanceTier + "." }
    ];
    return base;
  }

  /* ------------------------------------------------------------------ pair -> result */
  function pairToResult(pair) {
    var row = {
      criterion: pair.criterion, baseline: pair.baseline, clientOnly: pair.clientOnly,
      explanation: pair.baseline.reason === pair.clientOnly.reason ? pair.baseline.reason : "Copy A: " + pair.baseline.reason + " Copy B: " + pair.clientOnly.reason,
      reasonCodes: [], timing: { windowSeconds: pair.windowSeconds, lateHorizonSeconds: null, arrivals: null }
    };
    var res = normalizeResult({
      runId: pair.pairId, rows: [row], observedUtc: pair.startedUtc,
      buildDigest: pair.artifact, criterionRevision: pair.revision,
      provenanceTier: pair.mode === "simulation" ? "SIMULATION" : "SUMMARY ONLY",
      incomplete: true, limitations: pair.limitations.slice(), synthetic: pair.mode === "simulation",
      windowSeconds: pair.windowSeconds
    }, { source: "import" });
    res.imported = { plan: pair.plan, environment: pair.environment, artifact: pair.artifact, mode: pair.mode, pairId: pair.pairId };
    res.scopeNote = "One criterion (" + pair.criterion + ") from a single pair file. The buyer headline needs the full set of agreed checks, so a lone file is treated as incomplete.";
    return res;
  }

  /* ------------------------------------------------------------------ strict importer */
  function strictParse(text) {
    var errors = [], i = 0, n = text.length, depth = 0;
    function lc(pos) {
      var line = 1, col = 1;
      for (var k = 0; k < pos && k < n; k++) { if (text.charCodeAt(k) === 10) { line++; col = 1; } else col++; }
      return "line " + line + ", column " + col;
    }
    function fatal(msg, pos) { var e = new Error(msg + " (" + lc(pos == null ? i : pos) + ")"); e.fatal = true; throw e; }
    function ws() { while (i < n) { var c = text.charCodeAt(i); if (c === 32 || c === 9 || c === 10 || c === 13) i++; else break; } }
    function parseString() {
      var start = i; i++; var out = "";
      while (true) {
        if (i >= n) fatal("Unterminated string", start);
        var c = text[i];
        if (c === '"') { i++; return out; }
        if (c.charCodeAt(0) < 32) fatal("Raw control character inside a string", i);
        if (c === "\\") {
          var d = text[i + 1];
          if (d === '"' || d === "\\" || d === "/") { out += d; i += 2; }
          else if (d === "b") { out += "\b"; i += 2; } else if (d === "f") { out += "\f"; i += 2; }
          else if (d === "n") { out += "\n"; i += 2; } else if (d === "r") { out += "\r"; i += 2; }
          else if (d === "t") { out += "\t"; i += 2; }
          else if (d === "u") {
            var h = text.slice(i + 2, i + 6);
            if (!/^[0-9a-fA-F]{4}$/.test(h)) fatal("Bad \\u escape", i);
            out += String.fromCharCode(parseInt(h, 16)); i += 6;
          } else fatal("Bad escape sequence", i);
        } else { out += c; i++; }
      }
    }
    var NUM = /-?(0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?/y;
    function parseNumber() {
      NUM.lastIndex = i; var m = NUM.exec(text);
      if (!m || m.index !== i) fatal("Invalid number", i);
      var lit = m[0], v = Number(lit), where = lc(i); i += lit.length;
      if (!isFinite(v)) errors.push("Number " + lit.slice(0, 24) + " is out of range (" + where + ").");
      else if (Number.isInteger(v) && !Number.isSafeInteger(v)) errors.push("Integer " + lit.slice(0, 24) + " is larger than the safe range and would lose precision (" + where + ").");
      return v;
    }
    function parseValue() {
      ws();
      if (i >= n) fatal("Unexpected end of file");
      var c = text[i];
      if (c === "{") {
        if (++depth > 64) fatal("Nested too deeply");
        i++; var obj = Object.create(null); ws();
        if (text[i] === "}") { i++; depth--; return obj; }
        while (true) {
          ws();
          if (text[i] !== '"') fatal("Expected a quoted key", i);
          var kpos = i, key = parseString(); ws();
          if (text[i] !== ":") fatal("Expected ':' after key", i);
          i++;
          if (key in obj) errors.push("Duplicate key \"" + key.slice(0, 40) + "\" (" + lc(kpos) + ").");
          obj[key] = parseValue(); ws();
          if (text[i] === ",") { i++; continue; }
          if (text[i] === "}") { i++; depth--; return obj; }
          fatal("Expected ',' or '}'", i);
        }
      }
      if (c === "[") {
        if (++depth > 64) fatal("Nested too deeply");
        i++; var arr = []; ws();
        if (text[i] === "]") { i++; depth--; return arr; }
        while (true) {
          arr.push(parseValue()); ws();
          if (text[i] === ",") { i++; continue; }
          if (text[i] === "]") { i++; depth--; return arr; }
          fatal("Expected ',' or ']'", i);
        }
      }
      if (c === '"') return parseString();
      if (text.startsWith("true", i)) { i += 4; return true; }
      if (text.startsWith("false", i)) { i += 5; return false; }
      if (text.startsWith("null", i)) { i += 4; return null; }
      if (text.startsWith("NaN", i)) { errors.push("NaN is not valid JSON (" + lc(i) + ")."); i += 3; return null; }
      if (text.startsWith("-Infinity", i)) { errors.push("-Infinity is not valid JSON (" + lc(i) + ")."); i += 9; return null; }
      if (text.startsWith("Infinity", i)) { errors.push("Infinity is not valid JSON (" + lc(i) + ")."); i += 8; return null; }
      if (c === "-" || (c >= "0" && c <= "9")) return parseNumber();
      fatal("Unexpected character", i);
    }
    try {
      var value = parseValue(); ws();
      if (i < n) fatal("Unexpected content after the end of the JSON value", i);
      return { value: value, errors: errors };
    } catch (e) {
      if (!e.fatal) throw e;
      errors.push("Not valid JSON: " + e.message + ".");
      return { value: undefined, errors: errors };
    }
  }

  var RE_ID = /^[A-Za-z0-9_.-]{1,100}$/;
  var RE_DIGEST = /^sha256:[0-9a-f]{64}$/;
  var RE_TIME = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(\.\d{1,9})?Z$/;
  var SIDE_KEYS = ["correlationId", "profileDigest", "outcome", "observerHealthy", "reason", "evidenceIds"];
  var TOP_KEYS = ["schemaVersion", "mode", "pairId", "criterion", "revision", "artifact", "plan", "environment", "startedUtc", "windowSeconds", "baseline", "clientOnly", "comparison", "limitations"];

  function show(v) {
    if (typeof v === "string") return JSON.stringify(v.length > 36 ? v.slice(0, 36) + "…" : v);
    if (v && typeof v === "object") return Array.isArray(v) ? "an array" : "an object";
    return String(v);
  }
  function isObj(v) { return v !== null && typeof v === "object" && !Array.isArray(v); }
  function validDate(m) {
    var y = +m[1], mo = +m[2], d = +m[3], h = +m[4], mi = +m[5], s = +m[6];
    var dim = [31, (y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0)) ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    return mo >= 1 && mo <= 12 && d >= 1 && d <= dim[mo - 1] && h <= 23 && mi <= 59 && s <= 59;
  }
  function validateSide(s, path, errs) {
    if (!isObj(s)) { errs.push(path + ": must be an object."); return false; }
    var ok = true;
    Object.keys(s).forEach(function (k) { if (SIDE_KEYS.indexOf(k) < 0) { errs.push(path + ": unknown field \"" + k.slice(0, 40) + "\" is not allowed."); ok = false; } });
    SIDE_KEYS.forEach(function (k) { if (!(k in s)) { errs.push(path + "." + k + ": required field is missing."); ok = false; } });
    if ("correlationId" in s && !(typeof s.correlationId === "string" && RE_ID.test(s.correlationId))) { errs.push(path + ".correlationId: must be 1 to 100 letters, digits, dot, dash or underscore (got " + show(s.correlationId) + ")."); ok = false; }
    if ("profileDigest" in s && !(typeof s.profileDigest === "string" && RE_DIGEST.test(s.profileDigest))) { errs.push(path + ".profileDigest: must look like sha256: followed by 64 lowercase hex characters."); ok = false; }
    if ("outcome" in s && OUTCOMES.indexOf(s.outcome) < 0) { errs.push(path + ".outcome: must be one of PASS, FAIL, BLOCKED (got " + show(s.outcome) + ")."); ok = false; }
    if ("observerHealthy" in s && typeof s.observerHealthy !== "boolean") { errs.push(path + ".observerHealthy: must be true or false."); ok = false; }
    if ("reason" in s && !(typeof s.reason === "string" && /\S/.test(s.reason) && s.reason.length <= 1024)) { errs.push(path + ".reason: must be a non-empty string of at most 1024 characters."); ok = false; }
    if ("evidenceIds" in s) {
      if (!Array.isArray(s.evidenceIds) || s.evidenceIds.length < 1) { errs.push(path + ".evidenceIds: must be a list with at least one id."); ok = false; }
      else {
        var seen = {};
        s.evidenceIds.forEach(function (id, idx) {
          if (!(typeof id === "string" && RE_ID.test(id))) { errs.push(path + ".evidenceIds[" + idx + "]: must be 1 to 100 letters, digits, dot, dash or underscore."); ok = false; }
          else if (seen[id]) { errs.push(path + ".evidenceIds: duplicate id " + show(id) + "."); ok = false; }
          seen[id] = true;
        });
      }
    }
    return ok;
  }
  function validatePair(p) {
    var errs = [];
    if (!isObj(p)) return ["The file must contain one JSON object."];
    Object.keys(p).forEach(function (k) { if (TOP_KEYS.indexOf(k) < 0) errs.push("Unknown field \"" + k.slice(0, 40) + "\" is not allowed."); });
    TOP_KEYS.forEach(function (k) { if (!(k in p)) errs.push(k + ": required field is missing."); });
    if ("schemaVersion" in p && p.schemaVersion !== "1.0") errs.push("schemaVersion: must be exactly \"1.0\" (got " + show(p.schemaVersion) + ").");
    if ("mode" in p && p.mode !== "simulation" && p.mode !== "local_fixture") errs.push("mode: must be \"simulation\" or \"local_fixture\" (got " + show(p.mode) + ").");
    ["pairId", "criterion", "revision"].forEach(function (k) {
      if (k in p && !(typeof p[k] === "string" && RE_ID.test(p[k]))) errs.push(k + ": must be 1 to 100 letters, digits, dot, dash or underscore (got " + show(p[k]) + ").");
    });
    ["artifact", "plan", "environment"].forEach(function (k) {
      if (k in p && !(typeof p[k] === "string" && RE_DIGEST.test(p[k]))) errs.push(k + ": must look like sha256: followed by 64 lowercase hex characters.");
    });
    if ("startedUtc" in p) {
      var m = typeof p.startedUtc === "string" ? RE_TIME.exec(p.startedUtc) : null;
      if (!m || !validDate(m)) errs.push("startedUtc: must be a real UTC date-time ending in Z, like 2026-12-15T10:02:00Z (got " + show(p.startedUtc) + ").");
    }
    if ("windowSeconds" in p && !(typeof p.windowSeconds === "number" && Number.isSafeInteger(p.windowSeconds) && p.windowSeconds >= 1)) errs.push("windowSeconds: must be a whole number of seconds, 1 or more (got " + show(p.windowSeconds) + ").");
    var aOk = "baseline" in p ? validateSide(p.baseline, "baseline", errs) : false;
    var bOk = "clientOnly" in p ? validateSide(p.clientOnly, "clientOnly", errs) : false;
    if ("comparison" in p) {
      if (COMPARISONS.indexOf(p.comparison) < 0) errs.push("comparison: must be one of " + COMPARISONS.join(", ") + " (got " + show(p.comparison) + ").");
      else if (aOk && bOk) {
        var d = deriveComparison(p.baseline, p.clientOnly);
        if (d !== p.comparison) errs.push("comparison: the file says " + p.comparison + " but outcomes " + p.baseline.outcome + " / " + p.clientOnly.outcome + " derive " + d + ".");
      }
    }
    if ("limitations" in p) {
      if (!Array.isArray(p.limitations) || p.limitations.length < 1) errs.push("limitations: must be a list with at least one statement.");
      else {
        var seen = {};
        p.limitations.forEach(function (l, idx) {
          if (!(typeof l === "string" && /\S/.test(l) && l.length <= 1024)) errs.push("limitations[" + idx + "]: must be a non-empty string of at most 1024 characters.");
          else if (seen[l]) errs.push("limitations: duplicate statement at position " + idx + ".");
          seen[l] = true;
        });
      }
    }
    return errs;
  }
  function importPair(text) {
    if (typeof text !== "string") return { ok: false, errors: ["No file text was supplied."] };
    if (text.length > 262144) return { ok: false, errors: ["The file is larger than 256 KB, which is far beyond a pair file. Nothing was read."] };
    if (text.charCodeAt(0) === 0xFEFF) return { ok: false, errors: ["The file starts with a byte-order mark (BOM). Save it as plain UTF-8 without BOM."] };
    var parsed = strictParse(text);
    var errors = parsed.errors.slice();
    if (parsed.value === undefined) return { ok: false, errors: errors };
    validatePair(parsed.value).forEach(function (e) { errors.push(e); });
    if (errors.length) return { ok: false, errors: errors };
    return { ok: true, pair: parsed.value };
  }

  /* ------------------------------------------------------------------ shared UI helpers (browser only) */
  var SVGNS = "http://www.w3.org/2000/svg";
  function svgEl(tag, attrs, children) {
    var n = document.createElementNS(SVGNS, tag);
    if (attrs) Object.keys(attrs).forEach(function (k) { if (attrs[k] != null && attrs[k] !== false) n.setAttribute(k, String(attrs[k])); });
    (children || []).forEach(function (c) { if (c) n.appendChild(c); });
    return n;
  }
  /* Small status glyphs. Never colour alone: always paired with text by stamp(). */
  function glyph(kind, size) {
    var s = size || 14;
    var svg = svgEl("svg", { viewBox: "0 0 16 16", width: s, height: s, "aria-hidden": "true", focusable: "false", "class": "glyph glyph-" + kind });
    var a = { fill: "none", stroke: "currentColor", "stroke-width": "2", "stroke-linecap": "square" };
    if (kind === "pass") svg.appendChild(svgEl("path", Object.assign({ d: "M2.5 8.5 6.5 12.5 13.5 3.5" }, a)));
    else if (kind === "fail") svg.appendChild(svgEl("path", Object.assign({ d: "M3 3 13 13 M13 3 3 13" }, a)));
    else if (kind === "blocked") { svg.appendChild(svgEl("path", Object.assign({ d: "M8 1.8 14.2 8 8 14.2 1.8 8Z" }, a, { "stroke-width": "1.6" }))); svg.appendChild(svgEl("path", Object.assign({ d: "M5.5 8h5" }, a, { "stroke-width": "1.6" }))); }
    else if (kind === "pending") svg.appendChild(svgEl("rect", Object.assign({ x: 3, y: 3, width: 10, height: 10 }, a, { "stroke-width": "1.6" })));
    else if (kind === "running") { svg.appendChild(svgEl("circle", Object.assign({ cx: 8, cy: 8, r: 5.5, opacity: ".3" }, a, { "stroke-width": "1.6" }))); svg.appendChild(svgEl("path", Object.assign({ d: "M8 2.5A5.5 5.5 0 0 1 13.5 8" }, a, { "stroke-width": "1.8" }))); }
    else if (kind === "done") svg.appendChild(svgEl("rect", { x: 3, y: 3, width: 10, height: 10, fill: "currentColor" }));
    else if (kind === "unfinished") svg.appendChild(svgEl("path", Object.assign({ d: "M8 2 14 8 8 14 2 8Z" }, a, { "stroke-width": "1.6", "stroke-dasharray": "2.4 2" })));
    else if (kind === "human") { svg.appendChild(svgEl("circle", Object.assign({ cx: 8, cy: 5.2, r: 2.6 }, a, { "stroke-width": "1.6" }))); svg.appendChild(svgEl("path", Object.assign({ d: "M2.8 14c.6-3 2.6-4.4 5.2-4.4s4.6 1.4 5.2 4.4" }, a, { "stroke-width": "1.6" }))); }
    else svg.appendChild(svgEl("circle", Object.assign({ cx: 8, cy: 8, r: 3 }, a)));
    return svg;
  }
  var STAMP_MAP = {
    PASS:    { cls: "stamp-ok",      glyph: "pass",    text: "Passed" },
    FAIL:    { cls: "stamp-fail",    glyph: "fail",    text: "Failed" },
    BLOCKED: { cls: "stamp-warn",    glyph: "blocked", text: "Could not check" },
    PENDING: { cls: "stamp-neutral", glyph: "human",   text: "Human to record" }
  };
  function stamp(outcome, extraClass) {
    var m = STAMP_MAP[outcome] || STAMP_MAP.PENDING;
    var node = document.createElement("span");
    node.className = "stamp " + m.cls + (extraClass ? " " + extraClass : "");
    node.appendChild(glyph(m.glyph, 13));
    var t = document.createElement("span"); t.textContent = m.text; node.appendChild(t);
    return node;
  }
  function copyText(text) {
    if (W.navigator && W.navigator.clipboard && W.navigator.clipboard.writeText) {
      return W.navigator.clipboard.writeText(text).then(function () { return true; }, function () { return legacyCopy(text); });
    }
    return Promise.resolve(legacyCopy(text));
  }
  function legacyCopy(text) {
    try {
      var ta = document.createElement("textarea");
      ta.value = text; ta.setAttribute("readonly", ""); ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
      document.body.appendChild(ta); ta.select();
      var ok = document.execCommand("copy");
      document.body.removeChild(ta);
      return ok;
    } catch (e) { return false; }
  }
  var COMPARISON_TEXT = {
    BOTH_PASS: "Same in both copies",
    CLIENT_GAP: "Works with your developer, breaks without",
    REVERSE_GAP: "Works only without your developer's accounts",
    BOTH_FAIL: "Broken in both copies",
    INCONCLUSIVE: "Could not compare",
    PENDING: "Waiting for a named human"
  };

  /* ------------------------------------------------------------------ export */
  W.ADApi = {
    version: "1.0",
    mode: currentMode(),
    BASE: BASE,
    OUTCOMES: OUTCOMES, COMPARISONS: COMPARISONS, HEADLINES: HEADLINES, TIERS: TIERS,
    CRITERIA: CRITERIA, CRITERIA_ORDER: CRITERIA_ORDER, STEPS: currentMode() === "live" ? LIVE_STEPS : STEPS, TARGETS: TARGETS, SCENARIOS: SCENARIOS,
    live: { createCheck: liveCreateCheck, handoverStatus: liveHandoverStatus, rehearsalHandover: liveRehearsalHandover,
            developerOpen: devExchange, developerSubmit: devSubmit, forget: forgetSession, hasSession: hasSession },
    COMPARISON_TEXT: COMPARISON_TEXT, ZERO_HASH: ZERO_HASH,
    deriveComparison: deriveComparison, deriveHeadline: deriveHeadline, isConfirmedFail: isConfirmedFail,
    outcomesFor: outcomesFor,
    run: run, fetchResult: fetchResult, history: liveHistory, postDecision: postDecision,
    normalizeResult: normalizeResult,
    importPair: importPair, strictParse: strictParse, validatePair: validatePair, pairToResult: pairToResult,
    chain: { build: chainBuild, append: chainAppend, verify: chainVerify, canonical: canonicalEntry, seed: seedHistory },
    sha256Hex: sha256Hex,
    store: { saveResult: saveResult, loadResult: loadResult, lastRunId: lastRunId, loadHistory: loadHistory, saveHistory: saveHistory },
    looksSecret: looksSecret, redact: redact,
    util: { randomHex: randomHex, shortDigest: shortDigest, nowUtc: nowUtc, catalog: catalog, fakeDigest: fakeDigest },
    ui: { svg: svgEl, glyph: glyph, stamp: stamp, copyText: copyText }
  };
})(typeof globalThis !== "undefined" ? globalThis : this);
