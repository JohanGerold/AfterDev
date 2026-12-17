/* ==========================================================================
   AfterDev · report.js — the technical report ("forensic dossier").
   Sources: sessionStorage (?run=), or a strictly imported v1.0 pair file.
   All dynamic DOM goes through AD.el / createElementNS / textContent.
   ========================================================================== */
(function () {
  "use strict";
  var AD = window.AD, API = window.ADApi, el = AD.el, ui = API.ui, svg = ui.svg;
  var LIVE = API.mode === "live";

  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function short(d) { if (!d) return "—"; return d.length > 30 ? d.slice(0, 15) + "…" + d.slice(-8) : d; }
  function announce(t) { $("#announce").textContent = t; }

  /* Mirrors of data/examples/*.json so the samples also work when the page is
     opened straight from disk (file:// cannot fetch). Over http the real files
     are fetched first. */
  /*__SAMPLES_START__*/
  var SAMPLES = [
    { file: "01-pass-pass.json", a: "PASS", b: "PASS", cmp: "BOTH_PASS",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-1\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:01:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-1-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"PASS\",\"observerHealthy\":true,\"reason\":\"One matching receipt during the complete five-second simulated window.\",\"evidenceIds\":[\"sim-1-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-1-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"PASS\",\"observerHealthy\":true,\"reason\":\"One matching receipt during the complete five-second simulated window.\",\"evidenceIds\":[\"sim-1-client\"]},\"comparison\":\"BOTH_PASS\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" },
    { file: "02-pass-fail.json", a: "PASS", b: "FAIL", cmp: "CLIENT_GAP",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-2\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:02:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-2-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"PASS\",\"observerHealthy\":true,\"reason\":\"One matching receipt during the complete five-second simulated window.\",\"evidenceIds\":[\"sim-2-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-2-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"FAIL\",\"observerHealthy\":true,\"reason\":\"No matching receipt during the five-second simulated window with a healthy observer.\",\"evidenceIds\":[\"sim-2-client\"]},\"comparison\":\"CLIENT_GAP\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" },
    { file: "03-fail-pass.json", a: "FAIL", b: "PASS", cmp: "REVERSE_GAP",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-3\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:03:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-3-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"FAIL\",\"observerHealthy\":true,\"reason\":\"No matching receipt during the five-second simulated window with a healthy observer.\",\"evidenceIds\":[\"sim-3-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-3-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"PASS\",\"observerHealthy\":true,\"reason\":\"One matching receipt during the complete five-second simulated window.\",\"evidenceIds\":[\"sim-3-client\"]},\"comparison\":\"REVERSE_GAP\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" },
    { file: "04-fail-fail.json", a: "FAIL", b: "FAIL", cmp: "BOTH_FAIL",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-4\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:04:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-4-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"FAIL\",\"observerHealthy\":true,\"reason\":\"No matching receipt during the five-second simulated window with a healthy observer.\",\"evidenceIds\":[\"sim-4-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-4-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"FAIL\",\"observerHealthy\":true,\"reason\":\"No matching receipt during the five-second simulated window with a healthy observer.\",\"evidenceIds\":[\"sim-4-client\"]},\"comparison\":\"BOTH_FAIL\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" },
    { file: "05-blocked-blocked.json", a: "BLOCKED", b: "BLOCKED", cmp: "INCONCLUSIVE",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-5\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:05:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-5-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"BLOCKED\",\"observerHealthy\":false,\"reason\":\"Independent reader unavailable. Receipt count unknown.\",\"evidenceIds\":[\"sim-5-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-5-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"BLOCKED\",\"observerHealthy\":false,\"reason\":\"Independent reader unavailable. Receipt count unknown.\",\"evidenceIds\":[\"sim-5-client\"]},\"comparison\":\"INCONCLUSIVE\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" },
    { file: "06-fail-blocked.json", a: "FAIL", b: "BLOCKED", cmp: "INCONCLUSIVE",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-6\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:06:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-6-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"FAIL\",\"observerHealthy\":true,\"reason\":\"No matching receipt during the five-second simulated window with a healthy observer.\",\"evidenceIds\":[\"sim-6-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-6-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"BLOCKED\",\"observerHealthy\":false,\"reason\":\"Independent reader unavailable. Receipt count unknown.\",\"evidenceIds\":[\"sim-6-client\"]},\"comparison\":\"INCONCLUSIVE\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" },
    { file: "07-pass-blocked.json", a: "PASS", b: "BLOCKED", cmp: "INCONCLUSIVE",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-7\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:07:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-7-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"PASS\",\"observerHealthy\":true,\"reason\":\"One matching receipt during the complete five-second simulated window.\",\"evidenceIds\":[\"sim-7-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-7-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"BLOCKED\",\"observerHealthy\":false,\"reason\":\"Independent reader unavailable. Receipt count unknown.\",\"evidenceIds\":[\"sim-7-client\"]},\"comparison\":\"INCONCLUSIVE\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" },
    { file: "08-blocked-fail.json", a: "BLOCKED", b: "FAIL", cmp: "INCONCLUSIVE",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-8\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:08:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-8-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"BLOCKED\",\"observerHealthy\":false,\"reason\":\"Independent reader unavailable. Receipt count unknown.\",\"evidenceIds\":[\"sim-8-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-8-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"FAIL\",\"observerHealthy\":true,\"reason\":\"No matching receipt during the five-second simulated window with a healthy observer.\",\"evidenceIds\":[\"sim-8-client\"]},\"comparison\":\"INCONCLUSIVE\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" },
    { file: "09-blocked-pass.json", a: "BLOCKED", b: "PASS", cmp: "INCONCLUSIVE",
      text: "{\"schemaVersion\":\"1.0\",\"mode\":\"simulation\",\"pairId\":\"pair-9\",\"criterion\":\"R-02\",\"revision\":\"demo-v1\",\"artifact\":\"sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196\",\"plan\":\"sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354\",\"environment\":\"sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5\",\"startedUtc\":\"2026-12-15T10:09:00Z\",\"windowSeconds\":5,\"baseline\":{\"correlationId\":\"ord-9-baseline\",\"profileDigest\":\"sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24\",\"outcome\":\"BLOCKED\",\"observerHealthy\":false,\"reason\":\"Independent reader unavailable. Receipt count unknown.\",\"evidenceIds\":[\"sim-9-baseline\"]},\"clientOnly\":{\"correlationId\":\"ord-9-client\",\"profileDigest\":\"sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d\",\"outcome\":\"PASS\",\"observerHealthy\":true,\"reason\":\"One matching receipt during the complete five-second simulated window.\",\"evidenceIds\":[\"sim-9-client\"]},\"comparison\":\"INCONCLUSIVE\",\"limitations\":[\"Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.\"]}" }
  ];
  /*__SAMPLES_END__*/

  var current = null;      // the result on screen
  var history = [];        // hash-chained entries
  var pristine = null;     // copy of history while a tamper demo is active
  var timingKey = null;
  var sectionObserver = null;

  /* ------------------------------------------------------------ importer */
  var importer = $("#importer"), drop = $("#drop"), fileInput = $("#file");
  var quarantine = $("#quarantine"), qErrors = $("#q-errors"), qFile = $("#q-file");
  var samplesList = $("#samples"), samplesNote = $("#samples-note");

  function showQuarantine(name, errors) {
    clear(qErrors);
    errors.slice(0, 40).forEach(function (e) { qErrors.appendChild(el("li", { text: e })); });
    if (errors.length > 40) qErrors.appendChild(el("li", { text: (errors.length - 40) + " more problems not listed." }));
    qFile.textContent = name;
    quarantine.hidden = false;
    quarantine.focus({ preventScroll: true });
    quarantine.scrollIntoView({ block: "center", behavior: AD.reduced ? "auto" : "smooth" });
  }
  $("#q-dismiss").addEventListener("click", function () { quarantine.hidden = true; fileInput.focus(); });

  function ingest(name, text) {
    var r = API.importPair(text);
    if (!r.ok) { showQuarantine(name, r.errors); return; }
    quarantine.hidden = true;
    var result = API.pairToResult(r.pair);
    result.fileName = name;
    result.runId = "import-" + result.runId;
    API.store.saveResult(result);
    try { window.history.replaceState(null, "", "report.html?run=" + encodeURIComponent(result.runId) + (LIVE ? "&mode=live" : "")); } catch (e) { /* file:// */ }
    openResult(result, true);
  }

  /* Bytes are decoded by hand so a byte-order mark is not silently stripped. */
  function decode(name, buffer) {
    if (buffer.byteLength > 262144) return showQuarantine(name, ["The file is larger than 256 KB, which is far beyond a pair file. Nothing was read."]);
    var text;
    try { text = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true }).decode(buffer); }
    catch (e) { return showQuarantine(name, ["The file is not valid UTF-8 text."]); }
    ingest(name, text);
  }
  function readFile(file) {
    if (!file) return;
    if (file.size > 262144) return showQuarantine(file.name, ["The file is larger than 256 KB, which is far beyond a pair file. Nothing was read."]);
    file.arrayBuffer().then(function (buf) { decode(file.name, buf); }, function () { showQuarantine(file.name, ["The file could not be read."]); });
  }
  fileInput.addEventListener("change", function () { readFile(fileInput.files[0]); fileInput.value = ""; });
  ["dragenter", "dragover"].forEach(function (n) { drop.addEventListener(n, function (e) { e.preventDefault(); drop.classList.add("is-over"); }); });
  ["dragleave", "drop"].forEach(function (n) { drop.addEventListener(n, function () { drop.classList.remove("is-over"); }); });
  drop.addEventListener("drop", function (e) {
    e.preventDefault();
    readFile(e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0]);
  });
  window.addEventListener("dragover", function (e) { e.preventDefault(); });
  window.addEventListener("drop", function (e) { e.preventDefault(); });

  function loadSample(s) {
    samplesNote.textContent = "";
    var overHttp = /^https?:$/.test(window.location.protocol);
    function embedded() {
      samplesNote.textContent = "Loaded the built-in copy of " + s.file + " (the folder could not be fetched).";
      ingest(s.file, s.text);
    }
    if (!overHttp || !window.fetch) return embedded();
    window.fetch("data/examples/" + s.file).then(function (res) {
      if (!res.ok) throw new Error("status");
      return res.arrayBuffer();
    }).then(function (buf) { decode(s.file, buf); }, embedded);
  }
  SAMPLES.forEach(function (s) {
    samplesList.appendChild(el("li", null, [
      el("button", { type: "button", class: "sample", "data-cursor": "Open", onclick: function () { loadSample(s); } }, [
        el("span", { class: "sample-n", text: s.file.slice(0, 2) }),
        el("span", { class: "sample-pair", text: s.a + " / " + s.b }),
        el("span", { class: "sample-cmp", text: s.cmp })
      ])
    ]));
  });
  samplesList.appendChild(el("li", null, [
    el("button", { type: "button", class: "sample sample-bad", "data-cursor": "Test", onclick: function () {
      var bad = "{\"schemaVersion\":\"1.0\",\"schemaVersion\":\"2.0\",\"windowSeconds\":NaN}";
      ingest("malformed-example.json", bad);
    } }, [
      el("span", { class: "sample-n", text: "!!" }),
      el("span", { class: "sample-pair", text: "Malformed file" }),
      el("span", { class: "sample-cmp", text: "See quarantine" })
    ])
  ]));

  /* ------------------------------------------------------------ empty state */
  function showEmpty(message) {
    $("#dossier").hidden = true;
    $("#empty").hidden = false;
    $("#importer-home-empty").appendChild(importer);
    var notice = $("#notice");
    notice.hidden = !message;
    notice.textContent = message || "";
    var last = API.store.lastRunId(), btn = $("#btn-last");
    if (last && API.store.loadResult(last)) {
      btn.hidden = false;
      btn.onclick = function () { openResult(API.store.loadResult(last), true); };
    }
    requestAnimationFrame(function () { $("#empty").classList.add("is-in-view"); });
  }

  /* ------------------------------------------------------------ section helper */
  var SECTIONS = [];
  function sheet(id, num, navLabel, title, canvas, children, lead) {
    SECTIONS.push({ id: id, num: num, label: navLabel });
    var head = el("header", { class: "sheet-head" }, [
      el("p", { class: "spec" }, [el("b", { text: "[ " + num + " ]" }), navLabel]),
      title ? el("h2", { class: "sheet-title", id: "t-" + id, tabindex: "-1", text: title }) : null,
      lead ? el("p", { class: "sheet-lead", text: lead }) : null
    ]);
    return el("section", { class: "sheet " + canvas, id: id, "aria-labelledby": title ? "t-" + id : null }, [
      el("span", { class: "crop tl" }), el("span", { class: "crop tr" }),
      head
    ].concat(children));
  }

  /* ------------------------------------------------------------ 01 verdict */
  var HEAD_PARTS = {
    1: ["Fix these ", "issues", " before paying"],
    2: ["We couldn't ", "finish", " checking"],
    3: ["Ready to review, ", "with notes", ""],
    4: ["All agreed ", "checks", " passed"]
  };
  function whoActs(r) {
    var lvl = r.headlineLevel;
    var t = {
      1: { dev: "Repair the flagged checks and submit a new release tag.", admin: "Send the repair request. Keep the payment decision open.", rev: "Read the evidence if anyone disagrees about a result.", on: "dev" },
      2: { dev: "Nothing to repair yet. Confirm the release builds and starts.", admin: "Clear the observer or build problem, then run the check again.", rev: "Treat nothing here as decided.", on: "admin" },
      3: { dev: "Make sure the README steps are current.", admin: "Name a person to set the app up from the README and record R-04.", rev: "Read the notes, then decide.", on: "admin" },
      4: { dev: "No repair requested by this run.", admin: "Confirm ownership of domain, hosting and accounts separately.", rev: "Read the dossier and record a decision below.", on: "rev" }
    }[lvl];
    return [
      { key: "dev", role: "Agency developer", text: t.dev, active: t.on === "dev" },
      { key: "admin", role: "Client admin", text: t.admin, active: t.on === "admin" },
      { key: "rev", role: "Reviewer", text: t.rev, active: t.on === "rev" }
    ];
  }
  function verdictSection(r) {
    var p = HEAD_PARTS[r.headlineLevel];
    var metas = [
      ["Run", r.runId.replace(/^import-/, "")],
      ["Provenance", r.provenanceTier],
      ["Observed (UTC)", r.observedUtc],
      ["Build", r.buildDigestShort],
      ["Criteria", r.criterionRevision],
      ["Freshness", r.stale ? "Stale: build or criteria moved on" : "Current for this build"]
    ];
    var acts = el("ol", { class: "acts" });
    whoActs(r).forEach(function (a) {
      acts.appendChild(el("li", { class: "act" + (a.active ? " is-on" : ""), "aria-current": a.active ? "true" : null }, [
        el("span", { class: "act-flag", text: a.active ? "Acts next" : "Standing by" }),
        el("strong", { text: a.role }),
        el("p", { text: a.text })
      ]));
    });
    return sheet("s-verdict", "01", "Verdict", null, "cv-ink blueprint", [
      el("h1", { class: "verdict verdict-" + r.headlineLevel, id: "t-s-verdict", tabindex: "-1" }, [p[0], el("em", { class: "t-serif", text: p[1] }), p[2]]),
      r.scopeNote ? el("p", { class: "scope-note" }, [ui.glyph("blocked", 16), el("span", { text: r.scopeNote })]) : null,
      el("dl", { class: "meta-band" }, metas.map(function (m) { return el("div", null, [el("dt", { text: m[0] }), el("dd", { text: m[1] })]); })),
      r.synthetic ? el("p", { class: "synthetic-note", text: "Demo data · synthetic" }) : null,
      el("h3", { class: "label acts-title", text: "Who acts next" }),
      acts
    ]);
  }

  /* ------------------------------------------------------------ 02 provenance */
  var TIER_TEXT = {
    "SIMULATION": "Generated in a browser or taken from a format example. It shows what a report looks like. It observes no real app.",
    "SUMMARY ONLY": "Outcomes are reported without the observer ledger behind them. You are reading a summary.",
    "LEDGER-CONSISTENT": "The summary agrees with the append-only observer ledger it was built from.",
    "REVIEWED": "A named human has read the evidence and put their name to that review."
  };
  function ladderSection(r) {
    var at = API.TIERS.indexOf(r.provenanceTier);
    var list = el("ol", { class: "ladder" });
    API.TIERS.forEach(function (t, i) {
      list.appendChild(el("li", { class: "rung" + (i === at ? " is-here" : i < at ? " is-below" : ""), "aria-current": i === at ? "step" : null }, [
        el("span", { class: "rung-n", text: String(i + 1) }),
        el("span", { class: "rung-flag", text: i === at ? "This report" : i < at ? "Passed through" : "Not reached" }),
        el("strong", { text: t }),
        el("p", { text: TIER_TEXT[t] })
      ]));
    });
    return sheet("s-ladder", "02", "Provenance", "How much weight it carries", "cv-bone", [list,
      el("p", { class: "fineprint", text: "No rung on this ladder is a promise about the future behaviour of the app." })]);
  }

  /* ------------------------------------------------------------ 03 comparison */
  function kv(k, v, title) {
    return el("div", null, [el("dt", { text: k }), el("dd", { text: v == null || v === "" ? "—" : v, title: title || null })]);
  }
  function sideColumn(name, sub, s, manual) {
    if (!s || !s.outcome) {
      return el("div", { class: "doss-side" }, [
        el("div", { class: "doss-side-head" }, [el("h4", { text: name }), ui.stamp(manual ? "PENDING" : "BLOCKED")]),
        el("p", { class: "doss-reason", text: manual ? "No observation. A named human records this check." : "No observation recorded." })
      ]);
    }
    var health = s.observerHealthy == null ? "Not stated" : s.observerHealthy ? "Healthy" : "Unreachable";
    var ev = el("ul", { class: "chips" });
    (s.evidenceIds || []).forEach(function (id) { ev.appendChild(el("li", { text: id })); });
    return el("div", { class: "doss-side" }, [
      el("div", { class: "doss-side-head" }, [el("h4", null, [name, el("small", { text: sub })]), ui.stamp(s.outcome)]),
      el("p", { class: "doss-reason", text: s.reason || "No reason recorded." }),
      el("dl", { class: "kv" }, [
        kv("Correlation ID", s.correlationId),
        kv("Profile digest", short(s.profileDigest), s.profileDigest),
        el("div", null, [el("dt", { text: "Observer" }), el("dd", { class: "observer" }, [
          ui.glyph(s.observerHealthy ? "done" : "unfinished", 11), el("span", { text: health })
        ])])
      ]),
      el("p", { class: "label", text: "Evidence IDs" }),
      (s.evidenceIds && s.evidenceIds.length) ? ev : el("p", { class: "doss-reason", text: "None listed." })
    ]);
  }
  function compareSection(r) {
    var cards = r.rows.map(function (row, i) {
      var flagged = API.isConfirmedFail(row.baseline) || API.isConfirmedFail(row.clientOnly);
      var codes = el("ul", { class: "chips chips-codes" });
      (row.reasonCodes || []).forEach(function (c) { codes.appendChild(el("li", { text: c })); });
      return el("article", { class: "doss" + (flagged ? " is-flagged" : ""), "data-reveal": "" }, [
        el("header", { class: "doss-head" }, [
          el("span", { class: "doss-n", text: ("0" + (i + 1)).slice(-2) }),
          el("h3", { text: row.label }),
          el("span", { class: "code", text: row.code })
        ]),
        el("div", { class: "doss-pair" }, [
          sideColumn("Copy A", "with your developer", row.baseline, row.manual),
          sideColumn("Copy B", "only you", row.clientOnly, row.manual)
        ]),
        el("footer", { class: "doss-foot" }, [
          el("code", { class: "cmp", text: row.comparison }),
          el("span", { text: API.COMPARISON_TEXT[row.comparison] || "" }),
          codes
        ])
      ]);
    });
    var extra = r.imported ? el("dl", { class: "kv kv-row" }, [
      kv("Pair ID", r.imported.pairId), kv("Mode", r.imported.mode), kv("Artifact", short(r.imported.artifact), r.imported.artifact),
      kv("Plan", short(r.imported.plan), r.imported.plan), kv("Environment", short(r.imported.environment), r.imported.environment)
    ]) : null;
    return sheet("s-compare", "03", "A against B", "Copy A against Copy B", "cv-ink", [extra].concat(cards));
  }

  /* ------------------------------------------------------------ 04 timing */
  var timingHost = null;
  function drawTiming() {
    if (!timingHost || !current) return;
    var row = current.rows.filter(function (r) { return r.criterion === timingKey; })[0];
    if (!row || !row.timing) return;
    var t = row.timing, W = t.windowSeconds, known = !!t.lateHorizonSeconds, H = known ? t.lateHorizonSeconds : W * 2;
    var width = Math.max(300, Math.round(timingHost.clientWidth || 900));
    var narrow = width < 600;
    var left = narrow ? 34 : 92, right = width - 16, height = 300;
    function x(s) { return left + (s / H) * (right - left); }
    var root = svg("svg", { viewBox: "0 0 " + width + " " + height, width: width, height: height, "class": "timing-svg", role: "img",
      "aria-label": "Timing for " + row.label + ". Window " + W + " seconds" + (known ? ", late horizon " + H + " seconds." : ", late horizon not recorded.") });
    function text(px, py, str, cls, anchor) {
      var n = svg("text", { x: px, y: py, "class": cls || "tm-t", "text-anchor": anchor || "start" });
      n.textContent = str; root.appendChild(n); return n;
    }
    function line(x1, y1, x2, y2, cls) { root.appendChild(svg("line", { x1: x1, y1: y1, x2: x2, y2: y2, "class": cls || "tm-rule" })); }
    function dim(x1, x2, y, label) {
      line(x1, y, x2, y, "tm-dim");
      line(x1, y - 7, x1, y + 7, "tm-dim"); line(x2, y - 7, x2, y + 7, "tm-dim");
      root.appendChild(svg("path", { d: "M" + x1 + " " + y + "l9 -4v8z", "class": "tm-arrow" }));
      root.appendChild(svg("path", { d: "M" + x2 + " " + y + "l-9 -4v8z", "class": "tm-arrow" }));
      text((x1 + x2) / 2, y - 8, label, "tm-t tm-strong", "middle");
    }
    var defs = svg("defs", null, [svg("pattern", { id: "hatch", width: 8, height: 8, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" }, [
      svg("line", { x1: 0, y1: 0, x2: 0, y2: 8, "class": "tm-hatch" })])]);
    root.appendChild(defs);

    dim(x(0), x(W), 40, (narrow ? "W " : "Window W = ") + W + " s");
    root.appendChild(svg("rect", { x: x(0), y: 60, width: x(W) - x(0), height: 170, "class": "tm-window" }));
    root.appendChild(svg("rect", { x: x(W), y: 60, width: x(H) - x(W), height: 170, fill: "url(#hatch)" }));
    line(x(W), 52, x(W), 238, "tm-edge");
    line(x(H), 52, x(H), 238, "tm-edge tm-dashed");

    [["A", row.baseline, t.arrivals && t.arrivals.baseline, 108], ["B", row.clientOnly, t.arrivals && t.arrivals.clientOnly, 184]].forEach(function (l) {
      var name = l[0], side = l[1], arr = l[2], y = l[3];
      line(x(0), y, x(H), y, "tm-lane");
      text(0, y + 4, narrow ? name : "Copy " + name, "tm-t tm-strong");
      var outcome = side && side.outcome;
      if (outcome === "BLOCKED") {
        text(x(0) + 10, y - 12, narrow ? "observer unreachable" : "observer unreachable: arrival count unknown", "tm-t tm-warn");
      } else if (!t.arrivals) {
        text(x(0) + 10, y - 12, narrow ? "no timestamps in file" : "file carries no arrival timestamps · outcome " + (outcome || "unknown"), "tm-t");
      } else if (!arr || !arr.length) {
        text(x(0) + 10, y - 12, outcome === "PASS" ? "arrival time not recorded" : "nothing arrived", "tm-t" + (outcome === "FAIL" ? " tm-signal" : ""));
      } else {
        arr.forEach(function (s) {
          var px = x(Math.min(s, H)), late = s > W;
          root.appendChild(svg("path", { d: late ? "M" + (px - 7) + " " + (y - 7) + "l14 14m0 -14l-14 14" : "M" + px + " " + (y - 10) + "l10 10l-10 10l-10 -10z", "class": late ? "tm-late" : "tm-mark" }));
          text(px + 14, y - 10, s + " s" + (late ? " · late" : ""), "tm-t tm-strong");
        });
      }
    });

    var step = H <= 10 ? 1 : H <= 20 ? (narrow ? 5 : 2) : (narrow ? 8 : 4);
    for (var s = 0; s <= H; s += step) {
      line(x(s), 232, x(s), 238, "tm-rule");
      text(x(s), 254, s + "s", "tm-t", s === 0 ? "start" : s >= H ? "end" : "middle");
    }
    line(x(0), 232, x(H), 232, "tm-rule");
    if (known) dim(x(0), x(H), 286, (narrow ? "H " : "Late horizon H = ") + H + " s");
    else text(right, 282, "Late horizon H not recorded in this file", "tm-t", "end");

    var play = svg("g", { "class": "tm-play" }, [svg("line", { x1: x(0), y1: 56, x2: x(0), y2: 232, "class": "tm-playline" })]);
    play.style.setProperty("--span", (x(H) - x(0)) + "px");
    root.appendChild(play);

    clear(timingHost);
    timingHost.appendChild(root);
  }
  function timingSection(r) {
    var rows = r.rows.filter(function (x) { return x.timing; });
    if (!rows.length) {
      timingHost = null;
      return sheet("s-timing", "04", "Timing", "When things arrived", "cv-bone",
        [el("p", { class: "fineprint", text: "This run carries no timing information." })]);
    }
    var preferred = rows.filter(function (x) { return x.criterion === "R-02"; })[0] || rows[0];
    timingKey = preferred.criterion;
    var tabs = el("div", { class: "tabs", role: "group", "aria-label": "Choose a check to plot" });
    rows.forEach(function (row) {
      tabs.appendChild(el("button", { type: "button", class: "tab", "aria-pressed": row.criterion === timingKey ? "true" : "false", onclick: function (e) {
        timingKey = row.criterion;
        $$(".tab", tabs).forEach(function (b) { b.setAttribute("aria-pressed", "false"); });
        e.currentTarget.setAttribute("aria-pressed", "true");
        drawTiming();
      } }, [el("span", { class: "tab-code", text: row.code }), el("span", { text: row.label })]));
    });
    timingHost = el("div", { class: "timing-host" });
    return sheet("s-timing", "04", "Timing", "When things arrived", "cv-bone", [tabs,
      el("figure", { class: "timing-fig" }, [timingHost,
        el("figcaption", { text: "W is the window in which the expected event must arrive. H is the late horizon the observer keeps watching, so a late arrival is recorded as late instead of being lost." })])]);
  }

  /* ------------------------------------------------------------ 05 truth table */
  function truthSection(r) {
    var table = [
      ["PASS", "PASS", "BOTH_PASS"], ["PASS", "FAIL", "CLIENT_GAP"], ["FAIL", "PASS", "REVERSE_GAP"],
      ["FAIL", "FAIL", "BOTH_FAIL"], ["BLOCKED", "any", "INCONCLUSIVE"], ["any", "BLOCKED", "INCONCLUSIVE"]
    ];
    var hits = table.map(function () { return []; });
    r.rows.forEach(function (row) {
      var a = row.baseline && row.baseline.outcome, b = row.clientOnly && row.clientOnly.outcome;
      if (!a || !b) return;
      for (var i = 0; i < table.length; i++) {
        if ((table[i][0] === "any" || table[i][0] === a) && (table[i][1] === "any" || table[i][1] === b)) { hits[i].push(row.code); break; }
      }
    });
    var tbody = el("tbody");
    table.forEach(function (t, i) {
      var on = hits[i].length > 0;
      tbody.appendChild(el("tr", { class: on ? "is-on" : "" }, [
        el("td", { text: t[0] }), el("td", { text: t[1] }), el("td", { class: "tt-cmp", text: t[2] }),
        el("td", { class: "tt-hit", text: on ? "This run: " + hits[i].join(", ") : "—" })
      ]));
    });
    var prec = el("ol", { class: "precedence" });
    ["Any confirmed failure", "Else anything blocked, stale or incomplete", "Else automated checks passed, R-04 pending", "Else"].forEach(function (cond, i) {
      var on = r.headlineLevel === i + 1;
      prec.appendChild(el("li", { class: on ? "is-on" : "", "aria-current": on ? "true" : null }, [
        el("span", { class: "prec-n", text: String(i + 1) }),
        el("span", { class: "prec-cond", text: cond }),
        el("strong", { text: API.HEADLINES[i] }),
        on ? el("span", { class: "prec-flag", text: "Applies here" }) : null
      ]));
    });
    return sheet("s-truth", "05", "Truth table", "How two outcomes become one", "cv-ink", [
      el("div", { class: "tt-scroll" }, [el("table", { class: "tt" }, [
        el("caption", { class: "sr-only", text: "Comparison derived from the outcomes of Copy A and Copy B" }),
        el("thead", null, [el("tr", null, ["Copy A", "Copy B", "Comparison", "Here"].map(function (h) { return el("th", { scope: "col", text: h }); }))]),
        tbody
      ])]),
      el("h3", { class: "label acts-title", text: "Headline precedence" }),
      prec
    ]);
  }

  /* ------------------------------------------------------------ 06 untested */
  function untestedSection(r) {
    var list = el("ul", { class: "untested" });
    var items = r.limitations.slice();
    r.rows.forEach(function (row) {
      if (row.manual && row.pending) items.push(row.code + ": " + row.label + ". Not recorded yet.");
      else if (row.comparison === "INCONCLUSIVE") items.push(row.code + ": " + row.label + ". Could not be decided in this run.");
    });
    if (r.imported) items.push("Every agreed check other than " + r.rows[0].code + ". This file holds only one.");
    if (!items.length) items.push("The source did not list its limitations.");
    items.forEach(function (t) { list.appendChild(el("li", null, [el("p", { text: t })])); });
    return sheet("s-untested", "06", "Untested", "What remains untested", "cv-bone", [list]);
  }

  /* ------------------------------------------------------------ 07 history */
  var timelineNode = null, chainStatus = null, tamperBtn = null;
  function renderTimeline() {
    if (!timelineNode) return;
    clear(timelineNode);
    if (!history.length) { timelineNode.appendChild(el("li", { class: "tl-empty", text: "No entries yet." })); return; }
    history.forEach(function (e) {
      timelineNode.appendChild(el("li", { class: "tl-item" + (e.type === "DECISION_RECORDED" ? " is-decision" : ""), "data-seq": String(e.seq) }, [
        el("span", { class: "tl-seq", text: ("0" + e.seq).slice(-2) }),
        el("div", { class: "tl-body" }, [
          el("p", { class: "tl-type" }, [el("strong", { text: e.type }), el("time", { text: e.utc })]),
          el("p", { class: "tl-detail", text: e.detail }),
          el("p", { class: "tl-actor", text: "By " + e.actor }),
          el("p", { class: "tl-hash" }, [
            el("span", { text: "prev " + String(e.prevHash).slice(0, 12) }),
            el("span", { text: "hash " + String(e.hash).slice(0, 12), title: e.hash })
          ])
        ])
      ]));
    });
  }
  function setChainStatus(kind, text) {
    clear(chainStatus);
    if (!text) return;
    var cls = kind === "ok" ? "stamp-ok" : kind === "fail" ? "stamp-fail" : "stamp-neutral";
    chainStatus.appendChild(el("span", { class: "stamp " + cls }, [ui.glyph(kind === "ok" ? "pass" : kind === "fail" ? "fail" : "pending", 13), el("span", { text: text })]));
  }
  function verifyChain() {
    setChainStatus("wait", "Recomputing");
    API.chain.verify(history).then(function (v) {
      $$(".tl-item", timelineNode).forEach(function (li) {
        li.classList.toggle("is-broken", v.brokenAt != null && +li.getAttribute("data-seq") >= v.brokenAt);
      });
      if (v.ok) setChainStatus("ok", "Chain consistent · " + v.count + " entries");
      else setChainStatus("fail", "Chain breaks at entry " + v.brokenAt);
    }, function (err) { setChainStatus("wait", err.message); });
  }
  function restoreChain() {
    if (!pristine) return;
    history = pristine; pristine = null;
    tamperBtn.textContent = "Try editing entry 2";
    tamperBtn.setAttribute("aria-pressed", "false");
    renderTimeline();
    setChainStatus(null, "");
  }
  function historySection() {
    timelineNode = el("ol", { class: "timeline" });
    chainStatus = el("span", { class: "chain-status", role: "status", "aria-live": "polite" });
    tamperBtn = el("button", { class: "btn btn-line btn-sm", type: "button", "aria-pressed": "false", text: "Try editing entry 2", onclick: function () {
      if (pristine) { restoreChain(); return; }
      if (history.length < 2) return;
      pristine = history;
      history = history.map(function (e, i) { var c = Object.assign({}, e); if (i === 1) c.detail = c.detail + " [edited after the fact]"; return c; });
      tamperBtn.textContent = "Undo the edit";
      tamperBtn.setAttribute("aria-pressed", "true");
      renderTimeline();
      setChainStatus("wait", "Entry 2 was edited. Now press Verify chain.");
    } });
    return sheet("s-history", "07", "History", "Append-only history", "cv-ink", [
      el("div", { class: "chain-bar" }, [
        el("button", { class: "btn btn-solid btn-sm", type: "button", text: "Verify chain", onclick: verifyChain }),
        tamperBtn, chainStatus
      ]),
      timelineNode
    ], "Each entry carries a SHA-256 hash over its own content and the hash before it, computed in your browser. Change one line and every hash after it stops matching.");
  }
  function loadHistory(r) {
    history = []; pristine = null;
    renderTimeline();
    var runId = r.runId;
    function done(entries) {
      if (!current || current.runId !== runId) return;
      history = entries; renderTimeline();
    }
    function failed(err) {
      if (!current || current.runId !== runId) return;
      clear(timelineNode);
      timelineNode.appendChild(el("li", { class: "tl-empty", text: "History could not be loaded. " + (err && err.message ? err.message : "") }));
    }
    if (LIVE && r.source === "live" && r.checkId && API.live.hasSession()) {
      API.history(r.checkId).then(function (raw) {
        var list = Array.isArray(raw) ? raw : (raw.entries || raw.history || []);
        return API.chain.build(list.map(function (e) {
          return { type: String(e.type || e.event || "ENTRY"), utc: e.utc || e.observedUtc || e.at || "", actor: String(e.actor || e.decidedBy || "backend"), detail: String(e.detail || e.note || e.decision || "") };
        }));
      }).then(done, failed);
      return;
    }
    var stored = API.store.loadHistory(runId);
    if (stored && stored.length) return done(stored);
    var seed = r.imported ? [
      { type: "FILE_IMPORTED", utc: API.util.nowUtc(), actor: "you (browser)", detail: "Pair file " + (r.fileName || r.imported.pairId) + " passed the strict importer." },
      { type: "PAIR_READ", utc: r.observedUtc, actor: "importer", detail: r.rows[0].code + " reads " + r.rows[0].comparison + ". Provenance tier " + r.provenanceTier + "." }
    ] : API.chain.seed(r);
    API.chain.build(seed).then(function (entries) { API.store.saveHistory(runId, entries); done(entries); }, failed);
  }

  /* ------------------------------------------------------------ 08 decision */
  var DECISIONS = [
    { v: "ACCEPT", t: "Accept", d: "You have read it and you accept the handover as it stands." },
    { v: "DEFER", t: "Defer", d: "Not yet. You want repairs, a re-run or more information first." },
    { v: "ACCEPT_WITH_EXCEPTIONS", t: "Accept with named exceptions", d: "You accept, and you list exactly what stays open." }
  ];
  function decisionSection(r) {
    var open = r.rows.filter(function (row) { return row.comparison !== "BOTH_PASS"; });
    var exceptions = el("fieldset", { class: "exceptions", hidden: true }, [el("legend", { class: "label", text: "Name the exceptions" })]
      .concat(open.map(function (row) {
        return el("label", { class: "check" }, [el("input", { type: "checkbox", name: "exception", value: row.code }), el("span", null, [el("code", { text: row.code }), " " + row.label])]);
      }))
      .concat([el("div", { class: "field" }, [el("label", { for: "d-other", text: "Other exception" }), el("input", { class: "input", id: "d-other", type: "text", maxlength: "160" })])]));
    var choices = el("fieldset", { class: "choices" }, [el("legend", { class: "label", text: "Your decision" })]
      .concat(DECISIONS.map(function (d) {
        return el("label", { class: "choice" }, [
          el("input", { type: "radio", name: "decision", value: d.v, onchange: function () { exceptions.hidden = d.v !== "ACCEPT_WITH_EXCEPTIONS"; } }),
          el("span", { class: "choice-card" }, [el("strong", { text: d.t }), el("span", { text: d.d })])
        ]);
      })));
    var name = el("input", { class: "input", id: "d-name", type: "text", maxlength: "80", autocomplete: "name" });
    var note = el("textarea", { class: "input input-area", id: "d-note", rows: "3", maxlength: "600" });
    var error = el("p", { class: "d-error", role: "alert" });
    var recorded = el("div", { class: "d-recorded", role: "status", "aria-live": "polite" });
    var submit = el("button", { class: "btn btn-primary btn-lg", type: "submit", text: "Record decision" });
    [name, note].forEach(function (input) {
      input.addEventListener("input", function () {
        if (API.looksSecret(input.value)) { input.value = ""; error.textContent = "That looks like a password or key, so the field was cleared. AfterDev never needs one."; }
      });
    });

    var form = el("form", { class: "decision", novalidate: true }, [
      choices, exceptions,
      el("div", { class: "field" }, [el("label", { for: "d-name", text: "Your name (the human deciding)" }), name]),
      el("div", { class: "field" }, [el("label", { for: "d-note", text: "Note" }), note]),
      error,
      el("div", { class: "d-actions" }, [submit, recorded])
    ]);
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      error.textContent = "";
      var chosen = form.querySelector('input[name="decision"]:checked');
      var other = $("#d-other", form);
      var ex = $$('input[name="exception"]:checked', form).map(function (c) { return c.value; });
      if (other.value.trim()) ex.push(other.value.trim());
      if (!chosen) { error.textContent = "Choose a decision."; form.querySelector('input[name="decision"]').focus(); return; }
      if (chosen.value === "ACCEPT_WITH_EXCEPTIONS" && !ex.length) { error.textContent = "Name at least one exception."; return; }
      if (name.value.trim().length < 2) { error.textContent = "Enter the name of the person deciding."; name.focus(); return; }
      if ([name.value, note.value, other.value].some(API.looksSecret)) {
        name.value = ""; note.value = ""; other.value = "";
        error.textContent = "Something there looks like a password or key. The fields were cleared."; return;
      }
      if (chosen.value !== "ACCEPT_WITH_EXCEPTIONS") ex = [];
      var payload = { decision: chosen.value, note: note.value.trim(), exceptions: ex, decidedBy: name.value.trim(), runId: r.runId };
      var runId = r.runId;
      restoreChain();
      submit.disabled = true;
      var send = (r.source === "live" && r.checkId) ? API.postDecision(r.checkId, payload) : Promise.resolve();
      var localOnly = false;
      send.then(function (ack) {
        localOnly = r.source === "live" && !!(ack && ack.local);
        var detail = payload.decision + (ex.length ? " · exceptions: " + ex.join(", ") : "") + (payload.note ? " · note: " + payload.note : "");
        return API.chain.append(history, { type: "DECISION_RECORDED", actor: payload.decidedBy + " (human)", detail: detail });
      }).then(function (entry) {
        if (!current || current.runId !== runId) return;
        history = history.concat([entry]);
        API.store.saveHistory(runId, history);
        renderTimeline();
        setChainStatus(null, "");
        clear(recorded);
        recorded.appendChild(el("span", { class: "d-stamp" }, [ui.glyph("human", 18), el("span", { text: "Recorded by a human · entry " + entry.seq })]));
        // Live results opened in a new page have no buyer credentials, so nothing reached the backend.
        if (localOnly) recorded.appendChild(el("p", { class: "synthetic-note", text: "Saved in this browser only. It was not sent to the AfterDev backend, because this page does not hold the check's access." }));
        submit.disabled = false;
        note.value = "";
        announce("Decision recorded as history entry " + entry.seq + ".");
      }).catch(function (err) {
        submit.disabled = false;
        error.textContent = "The decision was not recorded. " + ((err && err.message) || "");
      });
    });

    return sheet("s-decision", "08", "Decision", "A human decides", "cv-bone", [
      el("p", { class: "statement" }, [ui.glyph("human", 26), el("span", { text: "Recording a decision never turns a failed check green and never moves money. It adds one line to the history, and payment stays in your hands, outside AfterDev." })]),
      form
    ]);
  }

  /* ------------------------------------------------------------ 09 export + import */
  function exportJson() {
    var copy = JSON.parse(JSON.stringify(current));
    if (copy.context && copy.context.business) copy.context.business = "[redacted]";
    delete copy.fileName;
    var entries = (pristine || history).map(function (e) {
      var c = Object.assign({}, e);
      if (c.type === "DECISION_RECORDED") {
        c.actor = "human (name withheld)";
        c.detail = c.detail.split(" · note: ")[0];
      }
      return c;
    });
    var out = API.redact({
      exportedUtc: API.util.nowUtc(),
      redaction: "Addresses are masked; business name, decider names and decision notes are withheld. Hashes were computed over the unredacted entries.",
      result: copy,
      history: entries
    });
    var url = URL.createObjectURL(new Blob([JSON.stringify(out, null, 2)], { type: "application/json" }));
    var a = el("a", { href: url, download: "afterdev-" + String(current.runId).replace(/[^A-Za-z0-9_.-]/g, "_") + "-redacted.json" });
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
    announce("Redacted JSON prepared for download.");
  }
  function exportSection() {
    return sheet("s-export", "09", "Export", "Take it with you", "cv-ink", [
      el("div", { class: "export-row" }, [
        el("button", { class: "btn btn-solid btn-lg", type: "button", text: "Export redacted JSON", onclick: exportJson }),
        el("button", { class: "btn btn-line btn-lg", type: "button", text: "Print dossier", onclick: function () { window.print(); } })
      ]),
      el("p", { class: "fineprint", text: "The export masks addresses and withholds the business name, decider names and decision notes." }),
      el("h3", { class: "label acts-title", text: "Lay another file on the table" }),
      el("div", { id: "importer-home-doc" })
    ], "Print or export a redacted copy.");
  }

  /* ------------------------------------------------------------ open a result */
  function openResult(result, focus) {
    if (!result || !Array.isArray(result.rows) || !HEAD_PARTS[result.headlineLevel] || !result.limitations) {
      showEmpty("The stored run for this id is not readable. Run the check again, or import a file.");
      return;
    }
    current = result;
    SECTIONS = [];
    var sheets = $("#sheets");
    // keep the importer node alive while the sheets are rebuilt
    $("#importer-home-empty").appendChild(importer);
    clear(sheets);
    [verdictSection(result), ladderSection(result), compareSection(result), timingSection(result), truthSection(result),
     untestedSection(result), historySection(), decisionSection(result), exportSection()].forEach(function (s) { sheets.appendChild(s); });

    $("#importer-home-doc").appendChild(importer);
    $("#empty").hidden = true;
    $("#dossier").hidden = false;
    $("#side-run").textContent = result.runId.replace(/^import-/, "");

    var side = $("#side-list");
    clear(side);
    SECTIONS.forEach(function (s) {
      side.appendChild(el("li", null, [el("a", { href: "#" + s.id, "data-for": s.id }, [el("span", { text: s.num }), el("span", { text: s.label })])]));
    });
    watchSections();
    loadHistory(result);
    drawTiming();
    AD.refreshReveals(sheets);
    window.scrollTo(0, 0);
    if (focus) {
      var h = $("#t-s-verdict");
      if (h) h.focus({ preventScroll: true });
    }
    announce("Report open. " + result.headline + ".");
  }

  function watchSections() {
    if (sectionObserver) sectionObserver.disconnect();
    if (!("IntersectionObserver" in window)) return;
    sectionObserver = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        $$("#side-list a").forEach(function (a) {
          var on = a.getAttribute("data-for") === e.target.id;
          if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
        });
      });
    }, { rootMargin: "-40% 0px -55% 0px" });
    $$("#sheets > .sheet").forEach(function (s) { sectionObserver.observe(s); });
  }

  var resizeTimer = null;
  window.addEventListener("resize", function () { clearTimeout(resizeTimer); resizeTimer = setTimeout(drawTiming, 120); });

  /* ------------------------------------------------------------ boot */
  var runParam = null;
  try { runParam = new URLSearchParams(window.location.search).get("run"); } catch (e) { runParam = null; }
  if (runParam) {
    API.fetchResult(runParam).then(function (r) {
      if (r) openResult(r, false);
      else showEmpty("Run " + runParam.slice(0, 40) + " is not in this browser session. Run the check again, or import a file.");
    }, function (err) {
      showEmpty("Live mode could not load this run. " + ((err && err.message) || "") + " No demo data was substituted.");
    });
  } else {
    showEmpty("");
  }
})();
