"use strict";

const $ = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));

// Sample the reflection across one ridge once, then bend it around each card.
function reflection() {
  const table = new Float32Array(4097 * 3);
  const gaussian = x => Math.exp(-x * x);
  for (let i = 0; i <= 4096; i++) {
    const d = i / 4096 - .5;
    const gleam = gaussian(d * 140) * 61 + gaussian(d * 23) * 55;
    const fold = 78 * gaussian((d - .07) * 9) + 31 * gaussian((d + .1) * 15);
    const ridges = (Math.sin(450 * d + 20 * Math.sin(7 * d)) + 1) * 10 * gaussian((d - .07) * 4);
    const sheen = gleam + fold + ridges;
    const cool = Math.sin(19 * d) * gaussian(d * 7);
    table[i * 3] = sheen * (.94 - .05 * cool);
    table[i * 3 + 1] = sheen * (.99 + .05 * cool);
    table[i * 3 + 2] = sheen * (1.1 - .04 * cool);
  }
  return table;
}

// Pointer motion only moves the finished surfaces.
function drawFoil(canvas, index) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const width = canvas.width = Math.min(600, Math.max(270, Math.ceil(canvas.clientWidth * 2)));
  const height = canvas.height = Math.round(width * 1.5);
  const image = ctx.createImageData(width, height);
  const pixels = image.data;
  const { cos, sqrt, exp, max, min } = Math;
  const radius = (x, y) => sqrt(x * x + y * y);
  const gaussian = x => exp(-x * x);
  const foil = reflection();
  const glowX = Float32Array.from({length: width}, (_, i) => gaussian((i / width - .16) * 2));
  const angles = [[.72,3.1],[.56,6],[.87,5]];
  const [center, spread] = angles[index - 2] || [0,0];
  const lightX = Float32Array.from({length: width}, (_, i) => gaussian((i / width - center) * spread));
  let seed = 37;
  for (let row = 0; row < height; row++) {
    const y = row / width;
    const glowY = gaussian(y * 4);
    const sweep = .29 * cos(4.7 * y + .45) + .42 * y;
    const sideLight = .35 + .54 * gaussian((y - .51) * 4);
    for (let col = 0; col < width; col++) {
      const x = col / width;
      let d, light;
      switch (index) {
        case 0:
          d = radius(x - .49, y - .81) - .41;
          light = .35 + .45 * x;
          break;
        case 1:
          d = x - .43 + sweep;
          light = sideLight;
          break;
        case 2:
          d = radius(x - 1.37, (y - 1.12) * 1.1) - 1.02;
          light = .26 + .95 * lightX[col];
          break;
        case 3:
          d = radius((x - .2) * .8, y - .96 + .33 * x) - .47;
          light = .23 + .59 * lightX[col];
          break;
        default:
          d = radius(x - .28, (y - 1.06) * 1.1) - .76;
          light = .25 + .4 * lightX[col];
      }
      const sample = 3 * Math.round(min(1, max(0, d + .5)) * 4096);
      const glow = glowX[col] * glowY;
      seed = (1664525 * seed + 1013904223) >>> 0;
      const grain = (seed / 4294967296 - .5) * 8;
      const base = 9 + 34 * glow + 13 * max(0, 1 - y * 1.5) + grain;
      const offset = (row * width + col) * 4;
      pixels[offset] = base + foil[sample] * light;
      pixels[offset + 1] = base + 1 + foil[sample + 1] * light;
      pixels[offset + 2] = base + 5 + foil[sample + 2] * light;
      pixels[offset + 3] = 255;
    }
  }
  ctx.putImageData(image, 0, 0);
}

function landing() {
  const menu = $("#menu");
  const links = $("#links");
  function toggle(open) {
    menu.setAttribute("aria-expanded", String(open));
    links.classList.toggle("open", open);
    if (open) links.querySelector("a").focus({ preventScroll: true });
  }
  menu.addEventListener("click", () => toggle(!links.classList.contains("open")));
  document.addEventListener("click", event => {
    if (!menu.contains(event.target)) toggle(false);
  });
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && links.classList.contains("open")) {
      toggle(false);
      menu.focus();
    }
  });

  const fan = $(".fan");
  const stage = $(".stage");
  const tilt = matchMedia("(hover: hover) and (prefers-reduced-motion: no-preference)");
  stage.addEventListener("pointermove", event => {
    if (!tilt.matches) return;
    const rect = stage.getBoundingClientRect();
    fan.style.setProperty("--pitch", (0.5 - (event.clientY - rect.top) / rect.height) * 7 + "deg");
    fan.style.setProperty("--yaw", ((event.clientX - rect.left) / rect.width - 0.5) * 9 + "deg");
  });
  stage.addEventListener("pointerleave", () => {
    fan.style.removeProperty("--pitch");
    fan.style.removeProperty("--yaw");
  });

  const nodes = all(".layer-btn");
  const videos = all(".layer-vid");
  const dots = all(".cinema-dots i");
  const track = $("#checks");
  const sticky = $(".checks-sticky");
  const countEl = $("#layer-count");
  const barEl = $("#layer-bar");
  const cinemaLabel = $("#cinema-label");
  let activeLayer = -1;
  let clickLockUntil = 0;

  function illuminate(index, syncBar = true) {
    if (index < 0 || index >= nodes.length) return;
    if (index === activeLayer) return;
    activeLayer = index;
    nodes.forEach((node, i) => {
      node.setAttribute("aria-pressed", String(i === index));
    });
    dots.forEach((dot, i) => dot.classList.toggle("is-on", i === index));
    videos.forEach((vid, i) => {
      const on = i === index;
      vid.classList.toggle("is-active", on);
      if (on) {
        try { vid.currentTime = 0; } catch {}
        vid.play().catch(() => {});
      } else {
        vid.pause();
      }
    });
    if (countEl) countEl.textContent = "0" + (index + 1) + " / 0" + nodes.length;
    if (cinemaLabel) cinemaLabel.textContent = nodes[index].dataset.label || "";
    if (syncBar && barEl) barEl.style.width = ((index + 1) / nodes.length * 100) + "%";
  }

  function jumpToLayer(index) {
    illuminate(index, true);
    const range = track.offsetHeight - sticky.offsetHeight;
    if (range > 40) {
      clickLockUntil = performance.now() + 650;
      const targetTop = track.offsetTop + range * ((index + 0.35) / nodes.length);
      window.scrollTo({ top: targetTop, behavior: "smooth" });
    }
  }

  nodes.forEach((node, index) => {
    node.addEventListener("click", () => jumpToLayer(index));
  });
  all("[data-layer]").forEach(link => {
    link.addEventListener("click", event => {
      event.preventDefault();
      jumpToLayer(Number(link.dataset.layer));
    });
  });

  // Scroll-driven hero card fan expansion + 4-layer video showcase progression
  let rafId = 0;
  function onScrollFrame() {
    rafId = 0;
    const heroRect = $(".hero").getBoundingClientRect();
    const heroProgress = Math.min(1, Math.max(0, -heroRect.top / Math.max(1, heroRect.height * 0.65)));
    fan.style.setProperty("--spread", (1 + heroProgress * 0.14).toFixed(4));

    const range = track.offsetHeight - sticky.offsetHeight;
    if (range > 40 && performance.now() >= clickLockUntil) {
      const p = Math.min(1, Math.max(0, -track.getBoundingClientRect().top / range));
      const idx = Math.min(nodes.length - 1, Math.floor(p * nodes.length));
      if (barEl) barEl.style.width = (Math.min(1, Math.max(0.25, 0.25 + p * 0.75)) * 100).toFixed(1) + "%";
      if (idx !== activeLayer) illuminate(idx, false);
    }
  }
  function scheduleScroll() {
    if (!rafId) rafId = requestAnimationFrame(onScrollFrame);
  }
  window.addEventListener("scroll", scheduleScroll, { passive: true });
  window.addEventListener("resize", scheduleScroll, { passive: true });
  illuminate(0, true);
  scheduleScroll();

  function openAnswer() {
    const item = all(".questions details").find(el => "#" + el.id === location.hash);
    if (item) item.open = true;
  }
  window.addEventListener("hashchange", openAnswer);
  openAnswer();
  all(".plastic canvas").forEach(drawFoil);
}

const previews = {
  issues: {
    title: ["Fix these issues", "before paying"],
    rows: [
      ["Website opens", "passed"],
      ["Test order saved after restart", "passed"],
      ["Payment QR points to a different UPI ID", "failed"],
      ["Confirmation emails stop without your developer", "failed"]
    ],
    guidance: "Ask your developer to correct the payment address and connect an email account you control. Repeat both checks before you decide whether to pay.",
    message: "Hi, could you please update the payment QR to use my UPI ID and send receipts through an email account I control? Please let me know when we can repeat the test without your accounts before I approve the final payment. Thank you!"
  },
  clean: {
    title: ["All agreed checks", "passed"],
    rows: [
      ["Website opens", "passed"],
      ["Test order saved after restart", "passed"],
      ["Payment QR matches your UPI ID", "passed"],
      ["Confirmation emails arrive without your developer", "passed"]
    ],
    guidance: "AfterDev never releases money automatically. Review and approve your final payment only when you are ready."
  },
  blocked: {
    title: ["We couldn't finish", "checking"],
    rows: [
      ["Website opens", "pending"],
      ["Test order saved after restart", "pending"],
      ["Payment QR matches your UPI ID", "pending"],
      ["Confirmation emails arrive without your developer", "pending"]
    ],
    guidance: "We couldn't reach the test website. Ask your developer to check the link and restore access. None of these checks has passed. Try again before you decide whether to pay.",
    message: "Hi, we couldn't reach the test website. Could you please confirm the link and restore access so we can repeat the handover checks? Thank you!"
  }
};

function finding([label, state, detail]) {
  const ns = "http://www.w3.org/2000/svg";
  const row = document.createElement("li");
  const icon = document.createElementNS(ns, "svg");
  const symbol = document.createElementNS(ns, "use");
  const textWrap = document.createElement("div");
  const titleEl = document.createElement("div");
  const status = document.createElement("span");
  const iconId = state === "passed" ? "#passed" : state === "failed" ? "#failed" : "#pending";
  symbol.setAttribute("href", iconId);
  icon.setAttribute("aria-hidden", "true");
  icon.append(symbol);
  row.className = state;
  titleEl.textContent = label;
  textWrap.append(titleEl);
  if (detail) {
    const sub = document.createElement("small");
    sub.style.display = "block";
    sub.style.color = "var(--text)";
    sub.style.fontSize = "11px";
    sub.style.marginTop = "2px";
    sub.textContent = detail;
    textWrap.append(sub);
  }
  const labelsMap = {
    passed: "Passed",
    failed: "Failed",
    pending: "Not checked",
    notes: "Passed with notes",
    human_pending: "Human review pending"
  };
  status.textContent = labelsMap[state] || "Not checked";
  row.append(icon, textWrap, status);
  return row;
}

function setProgressRowState(li, state) {
  const normalized = ["pending", "running", "done", "could_not_finish"].includes(state) ? state : "pending";
  li.dataset.state = normalized;
  li.classList.toggle("done", normalized === "done");
  const useEl = li.querySelector("use");
  if (useEl) {
    const sym = normalized === "done" ? "#done-neutral"
      : normalized === "running" ? "#running"
      : normalized === "could_not_finish" ? "#failed"
      : "#pending";
    useEl.setAttribute("href", sym);
  }
  const stateEl = li.querySelector(".step-state");
  if (stateEl) {
    stateEl.textContent = {
      pending: "Pending",
      running: "Running",
      done: "Done",
      could_not_finish: "Could not finish"
    }[normalized];
  }
}

async function copyText(text, button, fallback) {
  const feedback = button.closest(".sheet").querySelector(".feedback");
  try {
    await navigator.clipboard.writeText(text);
    if (feedback) feedback.textContent = "Copied. Ready to paste.";
  } catch {
    if (fallback) {
      fallback.value = text;
      fallback.hidden = false;
      fallback.focus();
      fallback.select();
    }
    if (feedback) feedback.textContent = "Copy the selected text using your device's Copy command.";
  }
}

function splitHeadline(text) {
  const words = String(text || "").trim().split(/\s+/);
  if (words.length <= 2) return [words[0] || "", words.slice(1).join(" ")];
  const mid = Math.ceil(words.length / 2);
  return [words.slice(0, mid).join(" "), words.slice(mid).join(" ")];
}

function walkthrough() {
  const api = window.AfterDevAPI;
  const steps = all(".steps li");
  const screens = all("main section");
  const form = $("#intake-form");
  const note = $("#copy-note");
  const fallback = $("#note-fallback");
  const address = $("#address");
  const demoTabs = $("#demo-verdict-tabs");
  const resultModeBadge = $("#result-mode-badge");
  const resultMeta = $("#result-meta");
  const resultLimitations = $("#result-limitations");
  const limitationsList = $("#limitations-list");
  const decisionBox = $("#decision-box");
  const retestBtn = $("#retest-btn");
  const progressActions = $("#progress-actions");
  const progressBanner = $("#progress-banner");
  const progressError = $("#progress-error");

  let message = "";
  let backendLive = false;
  let specs = { labels: null, verdictMap: null };
  let activeCheckId = null;
  let activeBuyerToken = null;
  let activeHandoverId = null;
  let activeDevToken = null;
  let activeRunId = null;
  let streamAbort = null;

  function show(screen, step) {
    screens.forEach(section => { section.hidden = section !== screen; });
    steps.forEach((item, i) => {
      if (i + 1 === step) item.setAttribute("aria-current", "step");
      else item.removeAttribute("aria-current");
    });
    window.scrollTo({ top: 0, behavior: "instant" });
    const heading = screen.querySelector("h1");
    if (heading) heading.focus({ preventScroll: true });
  }

  function updateReportLinks(runId, checkId) {
    all("#reports-nav a[data-report]").forEach(a => {
      const base = a.dataset.report;
      if (runId && checkId) {
        a.href = base + "?run=" + encodeURIComponent(runId) + "&check=" + encodeURIComponent(checkId);
      } else {
        a.href = base;
      }
    });
    const rnote = $("#reports-note");
    if (rnote) {
      rnote.textContent = runId
        ? "Linked directly to live run " + runId.slice(0, 14) + " — view paired results, raw sealed segments, resource controls, and hash-chained history."
        : "For your developer or auditor — view test details, compare both checks, review the timeline, or import a report. These examples are separate from the preview above.";
    }
  }

  function renderDemoVerdict(key) {
    const data = previews[key] || previews.issues;
    if (demoTabs) demoTabs.hidden = false;
    if (resultModeBadge) resultModeBadge.textContent = "Illustrative preview · SIMULATION (no real run)";
    if (resultMeta) resultMeta.hidden = true;
    if (resultLimitations) resultLimitations.hidden = true;
    if (decisionBox) decisionBox.hidden = true;
    if (retestBtn) retestBtn.hidden = true;
    const line = document.createElement("span");
    line.textContent = data.title[1];
    $("#result h1").replaceChildren(data.title[0] + " ", line);
    $(".findings").replaceChildren(...data.rows.map(finding));
    $(".guidance p").textContent = data.guidance;
    message = data.message || "";
    note.hidden = !message;
    fallback.hidden = true;
    $("#result-feedback").textContent = "";
    $(".reports").open = false;
    updateReportLinks(null, null);
    all("[data-result]").forEach(tab => {
      tab.setAttribute("aria-pressed", String(tab.dataset.result === key));
    });
  }

  function renderLiveResult(res) {
    if (demoTabs) demoTabs.hidden = true;
    const check = api.crossCheckHeadline(res, specs.verdictMap);
    const tier = res.provenanceTier || "SUMMARY ONLY";
    const staleTag = res.stale ? " · STALE (retest required)" : "";
    if (resultModeBadge) {
      resultModeBadge.textContent = "Live evaluation · " + tier + staleTag + (check.matches ? "" : " · CROSS-CHECK NOTICE");
    }

    const [p1, p2] = splitHeadline(res.headline || "We couldn't finish checking");
    const line = document.createElement("span");
    line.textContent = p2;
    $("#result h1").replaceChildren(p1 + (p2 ? " " : ""), line);

    // Metadata chips (observedUtc, buildDigestShort, provenanceTier, stale)
    if (resultMeta) {
      resultMeta.hidden = false;
      const chips = [
        { text: "Provenance: " + tier, warn: false },
        { text: "Build: " + (res.buildDigestShort || "unknown"), warn: false },
        { text: "Observed: " + (res.observedUtc || "unknown"), warn: false }
      ];
      if (res.stale) chips.push({ text: "STALE — resource or build changed", warn: true });
      if (Array.isArray(res.invalidatedCriteria) && res.invalidatedCriteria.length) {
        chips.push({ text: "Invalidated: " + res.invalidatedCriteria.join(", "), warn: true });
      }
      resultMeta.replaceChildren(...chips.map(c => {
        const el = document.createElement("span");
        el.className = "meta-chip" + (c.warn ? " is-warn" : "");
        el.textContent = c.text;
        return el;
      }));
    }

    // Per-criterion rows using Claude's viewer-labels.json
    const findingRows = (res.rows || []).map(row => {
      const label = api.labelForCriterion(row.criterion, specs.labels) + (row.label ? " (" + row.label + ")" : "");
      let uiState = "pending";
      if (row.status === "PASSED") uiState = "passed";
      else if (row.status === "PASSED_WITH_NOTES") uiState = "notes";
      else if (row.status === "FAILED") uiState = "failed";
      else if (row.status === "PENDING_HUMAN") uiState = "human_pending";
      const detailParts = [];
      if (row.comparison) detailParts.push(row.comparison);
      if (row.stale) detailParts.push("STALE");
      if (row.explanation) detailParts.push(row.explanation);
      else if (Array.isArray(row.reasonCodes) && row.reasonCodes.length) {
        detailParts.push(row.reasonCodes.map(c => api.labelForReason(c, specs.labels)).join(" · "));
      }
      return finding([label, uiState, detailParts.join(" — ")]);
    });
    $(".findings").replaceChildren(...findingRows);

    $(".guidance p").textContent = res.subline || "Review each row and its limitations before making a payment decision.";

    if (resultLimitations && limitationsList) {
      const lims = Array.isArray(res.limitations) && res.limitations.length ? res.limitations : ["Synthetic test identities only."];
      limitationsList.replaceChildren(...lims.map(l => {
        const li = document.createElement("li");
        li.textContent = l;
        return li;
      }));
      resultLimitations.hidden = false;
    }

    message = api.buildDeveloperFixBrief(res, specs.labels);
    note.hidden = !message;
    fallback.hidden = true;
    $("#result-feedback").textContent = "";
    if (decisionBox) decisionBox.hidden = !activeBuyerToken;
    if (retestBtn) retestBtn.hidden = !activeBuyerToken || !activeRunId;
    $(".reports").open = false;
    updateReportLinks(activeRunId, activeCheckId);
  }

  function runDemo(key) {
    const rows = all("#progress-list li");
    rows.forEach(row => setProgressRowState(row, "pending"));
    if (progressBanner) progressBanner.textContent = "Illustrative preview · SIMULATION (neutral step display, no real orders)";
    if (progressActions) progressActions.hidden = true;
    if (progressError) progressError.textContent = "";
    show($("#progress"), 2);
    rows.forEach((row, i) => {
      setTimeout(() => setProgressRowState(row, "running"), 80 + i * 320);
      setTimeout(() => setProgressRowState(row, "done"), 260 + i * 320);
    });
    setTimeout(() => {
      renderDemoVerdict(key);
      show($("#result"), 3);
    }, 2200);
  }

  async function refreshShareHandoverStatus() {
    if (!activeCheckId || !activeBuyerToken) return;
    const statusEl = $("#handover-status-text");
    const runBtn = $("#start-live-run");
    const errEl = $("#live-run-error");
    if (errEl) errEl.textContent = "";
    try {
      const info = await api.getCheck(activeCheckId, activeBuyerToken);
      if (info.businessName) $("#project").textContent = info.businessName;
      if (info.handoverSubmitted) {
        statusEl.textContent = "Developer test build submitted. Ready to run paired handover verification.";
        runBtn.disabled = false;
      } else {
        statusEl.textContent = "Waiting for developer to submit a registered test build via the handover link.";
        runBtn.disabled = true;
      }
    } catch (err) {
      if (errEl) errEl.textContent = err.message;
    }
  }

  async function monitorLiveRun(runId) {
    activeRunId = runId;
    const rows = all("#progress-list li");
    rows.forEach(row => setProgressRowState(row, "pending"));
    if (progressBanner) progressBanner.textContent = "Live run " + runId.slice(0, 14) + " — neutral progress only until independent oracle evaluation finishes";
    if (progressActions) progressActions.hidden = false;
    if (progressError) progressError.textContent = "";
    show($("#progress"), 2);

    const applySteps = stepList => {
      if (!Array.isArray(stepList)) return;
      for (const s of stepList) {
        const li = $("#progress-list li[data-step='" + s.step + "']");
        if (li) setProgressRowState(li, s.state);
      }
    };

    if (streamAbort) streamAbort.abort();
    streamAbort = new AbortController();

    // Start SSE stream; also poll periodically as fallback
    const ssePromise = api.streamRunEvents(runId, activeBuyerToken, ev => {
      if (ev && ev.step && ev.state) {
        const li = $("#progress-list li[data-step='" + ev.step + "']");
        if (li) setProgressRowState(li, ev.state);
      }
    }, streamAbort.signal).catch(() => {});

    let finalRun = null;
    while (true) {
      try {
        const runState = await api.getRun(runId, activeBuyerToken);
        applySteps(runState.steps);
        if (["COMPLETED", "ABORTED", "ERRORED"].includes(runState.state)) {
          finalRun = runState;
          break;
        }
      } catch (err) {
        if (progressError) progressError.textContent = "Lost contact with local AfterDev service: " + err.message;
        return;
      }
      await new Promise(r => setTimeout(r, 450));
    }

    streamAbort.abort();
    await ssePromise;
    if (progressActions) progressActions.hidden = true;

    if (finalRun.state !== "COMPLETED") {
      rows.forEach(row => {
        if (row.dataset.state === "running" || row.dataset.state === "pending") {
          setProgressRowState(row, "could_not_finish");
        }
      });
      if (progressError) {
        progressError.textContent = finalRun.state === "ABORTED"
          ? "Check was cancelled before completion. No verdict was published."
          : "Execution ended without a published oracle verdict (the publication gate refused or the standalone oracle was unavailable). This is never replaced with sample data.";
      }
      return;
    }

    try {
      const res = await api.getResult(runId, activeBuyerToken);
      api.sessions.save(activeCheckId, { lastRunId: runId });
      renderLiveResult(res);
      show($("#result"), 3);
    } catch (err) {
      if (progressError) progressError.textContent = "Could not load published result: " + err.message;
    }
  }

  async function openDeveloperFlow(capability) {
    const devForm = $("#dev-submit-form");
    const devFeedback = $("#dev-feedback");
    const devSample = $("#dev-sample-link");
    const devReturn = $("#dev-return-buyer");
    const sourceSel = $("#dev-source");
    const recipeSel = $("#dev-recipe");

    $("#reference").textContent = "Exchanging one-time handover link...";
    show($("#developer"), 1);

    if (!backendLive) {
      $("#reference").textContent = "Handover preview reference " + capability.slice(0, 8).toUpperCase() + " (local API offline)";
      if (devForm) devForm.hidden = true;
      return;
    }

    try {
      const ex = await api.exchangeHandover(capability);
      activeHandoverId = ex.handoverId;
      activeCheckId = ex.checkId;
      activeDevToken = ex.developerToken;
      api.sessions.save(activeCheckId, { handoverId: activeHandoverId, developerToken: activeDevToken });
      // Strip one-time capability from URL immediately
      try { history.replaceState(null, "", "check.html"); } catch {}

      const info = await api.getHandover(activeHandoverId, activeDevToken);
      $("#reference").textContent = "Handover " + activeHandoverId.slice(0, 14) + " · Select a pre-registered build source and recipe.";
      const sources = Array.isArray(info.sources) ? info.sources : [];
      sourceSel.replaceChildren(...sources.map(s => {
        const handle = s.sourceHandle || s.handle;
        const recipe = s.recipeId || s.recipe;
        const refVal = s.sourceRef || s.ref || "v1.1";
        const opt = document.createElement("option");
        opt.value = handle;
        opt.textContent = handle + " (" + s.kind + " · " + recipe + " @ " + refVal + ")";
        opt.dataset.recipe = recipe;
        opt.dataset.ref = refVal;
        return opt;
      }));

      const recipes = Array.from(new Set(sources.map(s => s.recipeId || s.recipe)));
      recipeSel.replaceChildren(...recipes.map(r => {
        const opt = document.createElement("option");
        opt.value = r;
        opt.textContent = r;
        return opt;
      }));

      if (Array.isArray(info.agencyResourceNames) && info.agencyResourceNames.length) {
        const fs = $("#dev-agency-fieldset");
        if (fs) {
          const leg = document.createElement("legend");
          leg.textContent = "Agency resource names removed in Copy B (names only, never secrets)";
          fs.replaceChildren(leg, ...info.agencyResourceNames.map(name => {
            const lbl = document.createElement("label");
            lbl.className = "inline-check";
            const cb = document.createElement("input");
            cb.type = "checkbox";
            cb.name = "agency";
            cb.value = name;
            cb.checked = true;
            const sp = document.createElement("span");
            sp.textContent = name;
            lbl.append(cb, sp);
            return lbl;
          }));
        }
      }

      const syncSource = () => {
        const chosen = sourceSel.selectedOptions[0];
        if (!chosen) return;
        if (chosen.dataset.recipe) recipeSel.value = chosen.dataset.recipe;
        if (chosen.dataset.ref) $("#dev-ref").value = chosen.dataset.ref;
      };
      sourceSel.addEventListener("change", syncSource);
      syncSource();

      devForm.hidden = false;
      if (devSample) devSample.hidden = true;
      const saved = api.sessions.load(activeCheckId);
      if (devReturn && saved && saved.buyerToken) {
        activeBuyerToken = saved.buyerToken;
        devReturn.hidden = false;
      }
    } catch (err) {
      $("#reference").textContent = "Handover link could not be verified.";
      if (devFeedback) devFeedback.textContent = err.message;
    }
  }

  form.addEventListener("submit", async event => {
    event.preventDefault();
    const errEl = $("#intake-error");
    if (errEl) errEl.textContent = "";
    const biz = $("#business").value.trim();

    if (backendLive) {
      try {
        const created = await api.createCheck(biz);
        activeCheckId = created.checkId;
        activeBuyerToken = created.buyerToken;
        activeHandoverId = created.handoverId;
        api.sessions.save(activeCheckId, {
          checkId: activeCheckId,
          buyerToken: activeBuyerToken,
          handoverId: activeHandoverId,
          businessName: created.businessName || biz
        });
        const url = new URL("check.html", location.href);
        url.hash = "handover=" + created.handoverCapability;
        address.value = url.href;
        $("#local-warning").hidden = !["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
        $("#project").textContent = created.businessName || biz;
        $("#share-feedback").textContent = "";
        $("#open-handover-local").hidden = false;
        $("#live-run-box").hidden = false;
        show($("#share"), 1);
        await refreshShareHandoverStatus();
        return;
      } catch (err) {
        // Never silently fall back to simulation on live API error!
        if (errEl) errEl.textContent = "Could not create live check: " + err.message;
        return;
      }
    }

    // Offline static preview fallback (only when no local backend exists at startup)
    const token = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, "0")).join("");
    const url = new URL("check.html", location.href);
    url.hash = "handover=" + token;
    address.value = url.href;
    $("#local-warning").hidden = false;
    $("#project").textContent = biz + " (offline preview)";
    $("#share-feedback").textContent = "";
    $("#open-handover-local").hidden = true;
    $("#live-run-box").hidden = true;
    show($("#share"), 1);
  });

  $("#open-handover-local").addEventListener("click", () => {
    const m = /#handover=([A-Za-z0-9_-]+)/.exec(address.value);
    if (m) openDeveloperFlow(m[1]);
  });

  $("#dev-submit-form").addEventListener("submit", async event => {
    event.preventDefault();
    const feedback = $("#dev-feedback");
    feedback.textContent = "";
    const agencies = all("#dev-submit-form input[name=agency]:checked").map(el => el.value);
    const submission = {
      sourceHandle: $("#dev-source").value,
      sourceRef: $("#dev-ref").value.trim(),
      recipeId: $("#dev-recipe").value,
      agencyResourceNames: agencies
    };
    try {
      await api.submitHandover(activeHandoverId, submission, activeDevToken);
      feedback.textContent = "Test build registered. Execution waits for the buyer to start the check.";
      const saved = api.sessions.load(activeCheckId);
      if (saved && saved.buyerToken) {
        activeBuyerToken = saved.buyerToken;
        $("#dev-return-buyer").hidden = false;
      }
    } catch (err) {
      feedback.textContent = "Submission rejected: " + err.message;
    }
  });

  $("#dev-return-buyer").addEventListener("click", async () => {
    show($("#share"), 1);
    await refreshShareHandoverStatus();
  });

  $("#refresh-handover-status").addEventListener("click", refreshShareHandoverStatus);

  $("#start-live-run").addEventListener("click", async () => {
    const errEl = $("#live-run-error");
    if (errEl) errEl.textContent = "";
    try {
      const queued = await api.startRun(activeCheckId, {
        rehearsal: $("#opt-rehearsal").checked,
        diagnostics: $("#opt-diagnostics").checked,
        wave: 2
      }, activeBuyerToken);
      await monitorLiveRun(queued.runId);
    } catch (err) {
      if (errEl) errEl.textContent = err.message;
    }
  });

  $("#cancel-run-btn").addEventListener("click", async () => {
    if (!activeRunId || !activeBuyerToken) return;
    try { await api.cancelRun(activeRunId, activeBuyerToken); } catch {}
  });

  retestBtn.addEventListener("click", async () => {
    if (!activeRunId || !activeBuyerToken) return;
    try {
      const queued = await api.retestRun(activeRunId, activeBuyerToken);
      await monitorLiveRun(queued.runId);
    } catch (err) {
      $("#result-feedback").textContent = "Could not start retest: " + err.message;
    }
  });

  $("#save-decision-btn").addEventListener("click", async () => {
    const fb = $("#decision-feedback");
    fb.textContent = "";
    if (!activeCheckId || !activeBuyerToken) return;
    try {
      const rec = await api.recordDecision(activeCheckId, {
        decision: $("#decision-choice").value,
        note: $("#decision-note").value.trim(),
        runId: activeRunId
      }, activeBuyerToken);
      fb.textContent = "Decision recorded (" + rec.decision + ") at " + rec.recordedUtc + " in your append-only history. No payment was triggered.";
    } catch (err) {
      fb.textContent = "Could not record decision: " + err.message;
    }
  });

  address.addEventListener("click", () => address.select());
  $("#copy-link").addEventListener("click", event => copyText(address.value, event.currentTarget, address));
  note.addEventListener("click", () => copyText(message, note, fallback));
  all("[data-demo]").forEach(button => button.addEventListener("click", () => runDemo(button.dataset.demo)));
  all("[data-result]").forEach(tab => tab.addEventListener("click", () => renderDemoVerdict(tab.dataset.result)));
  all("[data-back]").forEach(button => button.addEventListener("click", () => {
    show($("#intake"), 1);
    if (location.search) {
      try { history.replaceState(null, "", "check.html"); }
      catch { location.replace("check.html"); }
    }
  }));

  (async function bootCheck() {
    backendLive = api ? await api.isBackendAvailable() : false;
    if (backendLive) {
      specs = await api.loadSpecs();
      const noteEl = $("#intake-mode-note");
      if (noteEl) noteEl.textContent = "Connected to local AfterDev service on " + location.origin + ". Synthetic test IDs only; no real money moves.";
    } else {
      const noteEl = $("#intake-mode-note");
      if (noteEl) noteEl.textContent = "Static preview mode (local service not detected). Sample checks use synthetic data.";
    }

    const params = new URLSearchParams(location.search);
    const demo = params.get("demo");
    const runParam = params.get("run");
    const checkParam = params.get("check");
    const ref = /^#handover=([A-Za-z0-9_-]{16,200})$/.exec(location.hash);

    if (ref) {
      await openDeveloperFlow(ref[1]);
    } else if (runParam && checkParam && backendLive) {
      const saved = api.sessions.load(checkParam);
      if (saved && saved.buyerToken) {
        activeCheckId = checkParam;
        activeBuyerToken = saved.buyerToken;
        activeRunId = runParam;
        try {
          const res = await api.getResult(runParam, activeBuyerToken);
          renderLiveResult(res);
          show($("#result"), 3);
        } catch (err) {
          $("#intake-error").textContent = "Could not load run " + runParam + ": " + err.message;
        }
      }
    } else if (demo === "issues" || demo === "clean") {
      runDemo(demo);
    }
  })();
}

if ($("#intake")) walkthrough();
else landing();
