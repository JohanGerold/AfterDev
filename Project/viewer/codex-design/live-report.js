/* ==========================================================================
   AfterDev · Live Technical Report Hydrator for Monochrome Pages 01-06
   Activates ONLY when ?run=<runId>&check=<checkId> is present (keeps demo &
   JSON import intact). Zero HTML string sinks: createElement + textContent.
   ========================================================================== */
"use strict";

(function () {
  function el(tag, attrs, ...kids) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === "class") node.className = v;
        else if (k === "text") node.textContent = v;
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2).toLowerCase(), v);
        else if (v === true) node.setAttribute(k, "");
        else node.setAttribute(k, String(v));
      }
    }
    for (const k of kids.flat(Infinity)) {
      if (k == null || k === false) continue;
      node.append(k instanceof Node ? k : document.createTextNode(String(k)));
    }
    return node;
  }

  function preserveQueryLinks(runId, checkId) {
    const suffix = "?run=" + encodeURIComponent(runId) + "&check=" + encodeURIComponent(checkId);
    document.querySelectorAll(".site-nav a[href$='.html']").forEach(a => {
      const base = a.getAttribute("href").split("?")[0];
      a.setAttribute("href", base + suffix);
    });
  }

  function updateHeaderBadge(text, isWarn) {
    document.querySelectorAll(".proto-badge, .proto-strip").forEach(b => {
      b.textContent = text;
      b.classList.toggle("is-live-warn", Boolean(isWarn));
    });
  }

  function mountPanel(container) {
    const mainWrap = document.querySelector("main .wrap");
    if (!mainWrap) return;
    const head = mainWrap.querySelector(".page-head");
    if (head && head.nextSibling) mainWrap.insertBefore(container, head.nextSibling);
    else mainWrap.prepend(container);
  }

  function renderErrorBanner(title, detail) {
    const box = el("section", { class: "live-panel is-error", role: "alert" },
      el("h2", { text: title }),
      el("p", { text: detail }),
      el("p", { class: "live-muted", text: "Live mode never falls back silently to simulated demo data." })
    );
    mountPanel(box);
  }

  function renderResultOverview(result, checkId, runId, labels, pairChecks) {
    const rows = (result.rows || []).map(row => {
      const pCheck = pairChecks[row.criterion];
      const badgeText = row.status === "PASSED" ? "PASS"
        : row.status === "FAILED" ? "FAIL"
        : row.status === "PASSED_WITH_NOTES" ? "PASS (NOTES)"
        : row.status === "PENDING_HUMAN" ? "R-04 PENDING"
        : "UNFINISHED";
      return el("tr", null,
        el("td", { text: row.criterion + " (" + row.revision + ")" }),
        el("td", { text: window.AfterDevAPI.labelForCriterion(row.criterion, labels) }),
        el("td", { text: row.baselineOutcome || row.humanStatus || "-" }),
        el("td", { text: row.clientOnlyOutcome || "-" }),
        el("td", { text: row.comparison || badgeText }),
        el("td", { text: row.stale ? "STALE" : "FRESH" }),
        el("td", { text: pCheck ? (pCheck.ok ? "v1.0 valid" : "INVALID") : (row.kind === "composite" ? "Composite" : row.kind === "human" ? "Human" : "Omitted") })
      );
    });

    return el("section", { class: "live-panel" },
      el("div", { class: "live-panel-head" },
        el("div", null,
          el("p", { class: "live-eyebrow", text: "LIVE ORACLE-VERIFIED RUN · " + (result.provenanceTier || "LEDGER-CONSISTENT") }),
          el("h2", { text: result.headline || "Live handover run" }),
          el("p", { class: "live-muted", text: "Run " + runId + " · Build " + (result.buildDigestShort || "unknown") + " · Observed " + (result.observedUtc || "unknown") + (result.stale ? " · STALE" : "") })
        ),
        el("a", { class: "live-btn", href: "check.html?run=" + encodeURIComponent(runId) + "&check=" + encodeURIComponent(checkId), text: "Back to buyer verdict" })
      ),
      el("div", { class: "live-table-wrap" },
        el("table", { class: "live-table" },
          el("thead", null,
            el("tr", null,
              el("th", { text: "Criterion" }),
              el("th", { text: "Plain-English Check (viewer-labels.json)" }),
              el("th", { text: "Copy A" }),
              el("th", { text: "Copy B" }),
              el("th", { text: "Comparison" }),
              el("th", { text: "Freshness" }),
              el("th", { text: "Browser v1.0 Check" })
            )
          ),
          el("tbody", null, rows)
        )
      )
    );
  }

  /** CodeRabbit-inspired Tabbed Raw-Evidence Inspector backed by sealed segments (Page 05). */
  function renderEvidenceInspector(runId, token, ledger) {
    const segments = Array.isArray(ledger && ledger.segments) ? ledger.segments : [];
    const tabs = [
      { id: "pay", label: "Payment & QR", match: s => /\/(pay|qr-render)\//.test(s.path) },
      { id: "smtp", label: "SMTP Receipts", match: s => /\/smtp-(client|agency)\//.test(s.path) },
      { id: "http", label: "HTTP Proxy", match: s => /\/http-proxy\//.test(s.path) },
      { id: "storage", label: "Restart & Storage", match: s => /\/(storage|control|health)\//.test(s.path) },
      { id: "seals", label: "All Raw Seals (" + segments.length + ")", match: () => true }
    ];

    const listEl = el("div", { class: "live-seg-list" });
    const preEl = el("pre", { class: "live-code", text: "Select any sealed segment above to inspect its raw JSONL records." });
    const tabButtons = [];

    async function loadSegment(seg) {
      preEl.textContent = "Loading sealed segment " + seg.path + " (" + seg.sha256.slice(0, 12) + ")...";
      try {
        const raw = await window.AfterDevAPI.getSegmentRaw(runId, seg.sha256, token);
        preEl.textContent = "# " + seg.path + "\n# sha256: " + seg.sha256 + "\n\n" + raw;
      } catch (err) {
        preEl.textContent = "Failed to load segment: " + err.message;
      }
    }

    function activateTab(tabId) {
      tabButtons.forEach(b => b.setAttribute("aria-selected", String(b.dataset.tab === tabId)));
      const tab = tabs.find(t => t.id === tabId) || tabs[0];
      const filtered = segments.filter(tab.match);
      if (!filtered.length) {
        listEl.replaceChildren(el("p", { class: "live-muted", text: "No sealed segments recorded for this channel in this run." }));
        return;
      }
      listEl.replaceChildren(...filtered.map(seg =>
        el("button", {
          type: "button",
          class: "live-seg-btn",
          onClick: () => loadSegment(seg)
        },
          el("strong", { text: seg.path }),
          el("span", { text: "sha256:" + seg.sha256.slice(0, 16) + "..." })
        )
      ));
      loadSegment(filtered[0]);
    }

    const bar = el("div", { class: "live-tabs", role: "tablist" }, ...tabs.map(t => {
      const btn = el("button", {
        type: "button",
        role: "tab",
        class: "live-tab",
        text: t.label,
        onClick: () => activateTab(t.id)
      });
      btn.dataset.tab = t.id;
      tabButtons.push(btn);
      return btn;
    }));

    const panel = el("section", { class: "live-panel" },
      el("p", { class: "live-eyebrow", text: "SEALED RAW-BYTE EVIDENCE INSPECTOR" }),
      el("h2", { text: "Inspect independent observer segments" }),
      el("p", { class: "live-muted", text: "Input digest: " + (ledger && ledger.inputDigest ? ledger.inputDigest : "unavailable") + " · Every segment below was sealed independently by its observer." }),
      bar,
      listEl,
      preEl
    );
    activateTab("pay");
    return panel;
  }

  /** Live D2 Resource Controls, Shadow Report, R-04 Review, Disputes & Chain (Page 06). */
  function renderHistoryAndD2Panel(checkId, runId, token, initialResources, initialShadow, initialHistory) {
    const statusMsg = el("p", { class: "live-muted", role: "status" });
    const resList = el("div", { class: "live-res-grid" });
    const shadowBox = el("div", { class: "live-shadow-box" });
    const histList = el("ol", { class: "live-history-list" });

    function drawResources(data) {
      const resMap = (data && data.resources) || {};
      const names = Object.keys(resMap).sort();
      resList.replaceChildren(...names.map(name => {
        const item = resMap[name];
        return el("div", { class: "live-res-card" },
          el("div", null,
            el("strong", { text: name }),
            el("span", { class: "live-muted", text: " · gen " + item.generation + " · " + (item.connected ? "Connected" : "Disconnected") })
          ),
          el("div", { class: "live-res-actions" },
            el("button", {
              type: "button",
              class: "live-btn",
              text: item.connected ? "Disconnect" : "Reconnect",
              onClick: async () => {
                statusMsg.textContent = "Updating " + name + "...";
                try {
                  const next = await window.AfterDevAPI.toggleResource(checkId, name, !item.connected, token, true);
                  drawResources(next);
                  statusMsg.textContent = name + " changed (generation incremented). Prior dependent evidence is now STALE until retested.";
                  await refreshAll();
                } catch (err) { statusMsg.textContent = err.message; }
              }
            }),
            el("button", {
              type: "button",
              class: "live-btn",
              text: "Silent drift (E10)",
              onClick: async () => {
                statusMsg.textContent = "Recording silent drift on " + name + " (notify=false)...";
                try {
                  await window.AfterDevAPI.toggleResource(checkId, name, !item.connected, token, false);
                  statusMsg.textContent = "Authoritative state changed without notification. Click Reconcile to recover lost event (E10).";
                  await refreshAll();
                } catch (err) { statusMsg.textContent = err.message; }
              }
            })
          )
        );
      }));
    }

    function drawShadow(report) {
      const r = report || {};
      shadowBox.replaceChildren(
        el("h3", { text: "D2 Shadow-Mode Planner Comparison" }),
        el("p", {
          class: "live-muted",
          text: "Total compared runs: " + (r.totalRuns || 0)
            + " · Predicted skips: " + (r.predictedSkips || 0)
            + " · Confirmed safe skips: " + (r.confirmedSafeSkips || 0)
            + " · Unsafe omissions: " + (r.unsafeOmissions || 0)
        })
      );
    }

    function drawHistory(entries) {
      const list = Array.isArray(entries) ? entries : [];
      histList.replaceChildren(...list.slice().reverse().map(e =>
        el("li", null,
          el("strong", { text: "#" + e.sequence + " · " + e.eventType }),
          el("span", { class: "live-muted", text: " (" + e.actorId + " · " + e.occurredUtc + ") · hash " + String(e.entryHash || "").slice(0, 14) + "..." })
        )
      ));
    }

    async function refreshAll() {
      try {
        const [r, s, h] = await Promise.all([
          window.AfterDevAPI.getResources(checkId, token),
          window.AfterDevAPI.getShadowReport(checkId, token),
          window.AfterDevAPI.getHistory(checkId, token)
        ]);
        drawResources(r);
        drawShadow(s);
        drawHistory(h.entries);
      } catch (err) {
        statusMsg.textContent = err.message;
      }
    }

    drawResources(initialResources);
    drawShadow(initialShadow);
    drawHistory(initialHistory && initialHistory.entries);

    // R-04 Human Review & Dispute inputs
    const reviewerIn = el("input", { class: "live-input", placeholder: "Named clean-machine reviewer (e.g. Friend 1)", maxlength: "120" });
    const r04Status = el("select", { class: "live-input" },
      el("option", { value: "PASS", text: "R-04 PASS (clean setup succeeded)" }),
      el("option", { value: "FAIL", text: "R-04 FAIL (setup instructions failed)" }),
      el("option", { value: "BLOCKED", text: "R-04 BLOCKED (could not complete)" })
    );
    const r04Note = el("input", { class: "live-input", placeholder: "Observed setup notes / missing steps", maxlength: "500" });
    const disputeNote = el("input", { class: "live-input", placeholder: "Reason for disputing a criterion", maxlength: "500" });

    return el("section", { class: "live-panel" },
      el("p", { class: "live-eyebrow", text: "D2 RESOURCE GENERATIONS · SHADOW PLANNER · HASH-CHAINED AUDIT LOG" }),
      el("h2", { text: "Live resource control and append-only history" }),
      el("div", { class: "live-toolbar" },
        el("button", {
          type: "button",
          class: "live-btn",
          text: "Reconcile authoritative state (E10)",
          onClick: async () => {
            try {
              const rec = await window.AfterDevAPI.reconcile(checkId, token);
              statusMsg.textContent = "Reconciliation complete. Changed resources: " + (rec.changed && rec.changed.length ? rec.changed.join(", ") : "none") + ".";
              await refreshAll();
            } catch (err) { statusMsg.textContent = err.message; }
          }
        })
      ),
      statusMsg,
      resList,
      shadowBox,
      el("div", { class: "live-forms-grid" },
        el("div", { class: "live-subbox" },
          el("h3", { text: "Record Human R-04 Clean-Machine Review" }),
          reviewerIn,
          r04Status,
          r04Note,
          el("button", {
            type: "button",
            class: "live-btn",
            text: "Append R-04 review",
            onClick: async () => {
              try {
                await window.AfterDevAPI.recordR04(checkId, {
                  runId,
                  reviewer: reviewerIn.value.trim(),
                  status: r04Status.value,
                  note: r04Note.value.trim()
                }, token);
                statusMsg.textContent = "R-04 human review appended to hash chain.";
                await refreshAll();
              } catch (err) { statusMsg.textContent = err.message; }
            }
          })
        ),
        el("div", { class: "live-subbox" },
          el("h3", { text: "Append Dispute (Never Erases Prior Entry)" }),
          disputeNote,
          el("button", {
            type: "button",
            class: "live-btn",
            text: "Append dispute",
            onClick: async () => {
              try {
                await window.AfterDevAPI.recordDispute(checkId, {
                  runId,
                  criterion: "*",
                  note: disputeNote.value.trim()
                }, token);
                statusMsg.textContent = "Dispute appended to hash chain. Affected verdict is now marked disputed.";
                await refreshAll();
              } catch (err) { statusMsg.textContent = err.message; }
            }
          })
        )
      ),
      el("h3", { text: "Append-Only SHA-256 History Chain" }),
      histList
    );
  }

  async function bootLiveReport() {
    const api = window.AfterDevAPI;
    if (!api) return;
    const params = new URLSearchParams(location.search);
    const runId = params.get("run");
    const checkId = params.get("check") || api.sessions.latestId();
    if (!runId || !checkId) return; // Keep standalone demo / JSON import mode untouched

    preserveQueryLinks(runId, checkId);
    const saved = api.sessions.load(checkId);
    const token = saved && (saved.buyerToken || saved.developerToken);
    if (!token) {
      updateHeaderBadge("LIVE RUN · AUTHORIZATION REQUIRED", true);
      renderErrorBanner("Live session token not found in this browser tab", "Open this report from check.html in the same browser session to view live run " + runId + ".");
      return;
    }

    try {
      const [{ labels }, result, ledger] = await Promise.all([
        api.loadSpecs(),
        api.getResult(runId, token),
        api.getLedger(runId, token).catch(() => null)
      ]);

      // Fetch raw pair bytes and independently validate in browser via window.AfterDevValidator
      const pairChecks = {};
      if (window.AfterDevValidator && ledger && ledger.pairs) {
        await Promise.all(Object.keys(ledger.pairs).map(async crit => {
          try {
            const raw = await api.getPairRaw(runId, crit, token);
            pairChecks[crit] = window.AfterDevValidator.analyze(raw);
          } catch {
            pairChecks[crit] = { ok: false };
          }
        }));
      }

      updateHeaderBadge("LIVE RUN · " + (result.provenanceTier || "LEDGER-CONSISTENT") + (result.stale ? " · STALE" : ""), Boolean(result.stale));

      const page = document.body.dataset.page;
      if (page === "evidence") {
        mountPanel(renderEvidenceInspector(runId, token, ledger));
      } else if (page === "history" && saved.buyerToken) {
        const [resources, shadow, history] = await Promise.all([
          api.getResources(checkId, saved.buyerToken).catch(() => null),
          api.getShadowReport(checkId, saved.buyerToken).catch(() => null),
          api.getHistory(checkId, saved.buyerToken).catch(() => null)
        ]);
        mountPanel(renderHistoryAndD2Panel(checkId, runId, saved.buyerToken, resources, shadow, history));
      } else {
        mountPanel(renderResultOverview(result, checkId, runId, labels, pairChecks));
      }
    } catch (err) {
      updateHeaderBadge("LIVE RUN · LOAD FAILED", true);
      renderErrorBanner("Could not load live run " + runId, err.message);
    }
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", bootLiveReport);
  else bootLiveReport();
})();
