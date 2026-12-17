/* ==========================================================================
   AfterDev · check.js — the buyer journey (your app, handover, live, result)
   All dynamic DOM goes through AD.el / textContent. No pass or fail is shown
   before the result object exists.
   ========================================================================== */
(function () {
  "use strict";
  var AD = window.AD, API = window.ADApi, el = AD.el, ui = API.ui;

  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }

  var LIVE = API.mode === "live";
  var state = {
    step: 1,
    config: null,
    handle: null,
    token: 0,
    running: false,
    startedAt: 0,
    elapsed: 0,
    result: null,
    linkHex: null,
    switching: false,
    pendingStep: null
  };

  /* ------------------------------------------------------------ mode badge */
  // The mode badge was removed from the page; live mode is shown nowhere in the header.

  /* ------------------------------------------------------------ progress rail */
  var rail = $("#rail"), marker = $("#rail-marker");
  function placeRail() {
    if (!rail || !marker) return;
    var li = $('[data-rail="' + state.step + '"]');
    if (!li) return;
    marker.style.transform = "translate3d(" + li.offsetLeft + "px,0,0) scaleX(" + (li.offsetWidth / 100) + ")";
  }
  function updateRail() {
    $$("[data-rail]").forEach(function (li) {
      var n = +li.getAttribute("data-rail");
      if (n === state.step) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      li.classList.toggle("is-past", n < state.step);
    });
    placeRail();
  }
  window.addEventListener("resize", placeRail);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(placeRail);

  var nav = $("[data-nav]");
  if (nav && rail && "MutationObserver" in window) {
    new MutationObserver(function () { rail.classList.toggle("is-raised", nav.classList.contains("is-hidden")); })
      .observe(nav, { attributes: true, attributeFilter: ["class"] });
  }

  /* ------------------------------------------------------------ step transitions */
  var curtain = $("#curtain");
  var CURTAIN_CV = { 1: "cv-bone", 2: "cv-ink", 3: "cv-ink", 4: "cv-ink" };

  function swapStage(n, focus) {
    $$(".stage").forEach(function (s) {
      var on = +s.getAttribute("data-stage") === n;
      s.hidden = !on;
      s.classList.toggle("is-active", on);
      s.classList.remove("is-in-view");
    });
    var next = $("#stage-" + n);
    state.step = n;
    window.scrollTo(0, 0);
    updateRail();
    // restart the entrance choreography
    void next.offsetWidth;
    next.classList.add("is-in-view");
    if (n === 4) AD.refreshReveals(next);
    if (focus) {
      var h = next.querySelector("h1[tabindex], h2[tabindex]");
      if (h) h.focus({ preventScroll: true });
    }
  }

  function goTo(n, then) {
    if (state.switching) { state.pendingStep = [n, then]; return; }
    if (AD.reduced || !curtain.animate) { swapStage(n, true); if (then) then(); return; }
    state.switching = true;
    curtain.className = "curtain is-on " + CURTAIN_CV[n];
    curtain.style.transformOrigin = "50% 100%";
    var up = curtain.animate([{ transform: "scaleY(0)" }, { transform: "scaleY(1)" }], { duration: 420, easing: "cubic-bezier(0.76,0,0.24,1)", fill: "forwards" });
    var swapped = false;
    function mid() {
      if (swapped) return; swapped = true;
      swapStage(n, true);
      if (then) then();
      curtain.style.transformOrigin = "50% 0%";
      var down = curtain.animate([{ transform: "scaleY(1)" }, { transform: "scaleY(0)" }], { duration: 520, easing: "cubic-bezier(0.76,0,0.24,1)", fill: "forwards" });
      var ended = false;
      function end() {
        if (ended) return; ended = true;
        up.cancel(); down.cancel();
        curtain.className = "curtain";
        state.switching = false;
        if (state.pendingStep) { var p = state.pendingStep; state.pendingStep = null; goTo(p[0], p[1]); }
      }
      down.onfinish = end;
      setTimeout(end, 900); // background tabs can stall animation callbacks
    }
    up.onfinish = mid;
    setTimeout(mid, 700);
  }

  /* ------------------------------------------------------------ 01 form */
  var form = $("#app-form");
  var fields = {
    business: $("#f-business"), vpa: $("#f-vpa"), email: $("#f-email"),
    appurl: $("#f-appurl"), repo: $("#f-repo")
  };
  // The scenario picker was removed from the page. The browser simulation still
  // needs one when no live backend is connected, so App 1 uses the first trap.
  var DEFAULT_SCENARIO = Object.keys(API.SCENARIOS)[0];
  // Link fields: check each piece of the link, so a long repository path is not
  // mistaken for a key, while a token pasted into the link is still refused.
  function isSecret(name, v) {
    if (name !== "appurl" && name !== "repo") return API.looksSecret(v);
    if (/\/\/[^\/@\s]*:[^\/@\s]*@/.test(v)) return true;
    // A readable slug such as "my-shop-backend-service" is a name, not a key.
    return v.split(/[\/?#&=.:]+/).some(function (part) { return part && !/^[A-Za-z]+(-[A-Za-z0-9]+)+$/.test(part) && API.looksSecret(part); });
  }
  function webUrl(v) {
    try { var u = new URL(v.trim()); return (u.protocol === "https:" || u.protocol === "http:") && u.hostname.indexOf(".") > 0 ? u : null; }
    catch (e) { return null; }
  }

  var SECRET_MSG = "That looks like a password or key, so the field was cleared. AfterDev never needs one.";
  var VALIDATORS = {
    business: function (v) { return v.trim().length < 2 ? "Enter your business name." : ""; },
    vpa: function (v) { return /^[A-Za-z0-9._-]{2,64}@[A-Za-z][A-Za-z0-9]{1,63}$/.test(v.trim()) ? "" : "Use the name@bank form, for example yourname@okbank."; },
    email: function (v) { return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v.trim()) ? "" : "Enter an email address, for example you@example.com."; },
    appurl: function (v) { return webUrl(v) ? "" : "Enter the full link to your live app, starting with https://"; },
    repo: function (v) {
      var u = webUrl(v);
      return u && /(^|\.)github\.com$/i.test(u.hostname) && u.pathname.split("/").filter(Boolean).length >= 2 ? "" : "Enter the GitHub link to your code, for example https://github.com/owner/repo";
    }
  };
  function setError(name, msg) {
    var input = fields[name], err = $("#e-" + name);
    err.textContent = msg || "";
    if (msg) input.setAttribute("aria-invalid", "true"); else input.removeAttribute("aria-invalid");
  }
  function refuseSecret(name) {
    fields[name].value = "";
    setError(name, SECRET_MSG);
  }
  Object.keys(fields).forEach(function (name) {
    var input = fields[name];
    input.addEventListener("paste", function (e) {
      var text = e.clipboardData && e.clipboardData.getData("text");
      if (text && isSecret(name, text)) { e.preventDefault(); refuseSecret(name); }
    });
    input.addEventListener("drop", function (e) {
      var text = e.dataTransfer && e.dataTransfer.getData("text");
      if (text && isSecret(name, text)) { e.preventDefault(); refuseSecret(name); }
    });
    input.addEventListener("input", function () {
      if (isSecret(name, input.value)) { refuseSecret(name); return; }
      if (input.hasAttribute("aria-invalid") && !VALIDATORS[name](input.value)) setError(name, "");
    });
    input.addEventListener("blur", function () {
      if (input.value === "" && $("#e-" + name).textContent === SECRET_MSG) return;
      setError(name, VALIDATORS[name](input.value));
    });
  });

  function chosenTarget() { var r = form.querySelector('input[name="target"]:checked'); return r ? r.value : null; }
  $$('input[name="target"]', form).forEach(function (r) { r.addEventListener("change", function () { $("#e-target").textContent = ""; }); });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    var firstBad = null;
    Object.keys(fields).forEach(function (name) {
      var v = fields[name].value;
      var secret = isSecret(name, v);
      var msg = secret ? SECRET_MSG : VALIDATORS[name](v);
      if (secret) fields[name].value = "";
      setError(name, msg);
      if (msg && !firstBad) firstBad = fields[name];
    });
    var target = chosenTarget();
    $("#e-target").textContent = target ? "" : "Choose which build to inspect.";
    if (firstBad) { firstBad.focus(); return; }
    if (!target) { $('input[name="target"]', form).focus(); return; }
    state.config = {
      business: fields.business.value.trim(),
      vpa: fields.vpa.value.trim(),
      email: fields.email.value.trim(),
      appUrl: fields.appurl.value.trim(),
      repoUrl: fields.repo.value.trim(),
      target: target,
      scenario: target === "app1" ? DEFAULT_SCENARIO : null,
      rehearsal: false
    };
    if (!LIVE) {
      makeLink();
      resetProvides();
      goTo(2);
      return;
    }
    // Live: the backend creates the check and its one-use handover link now.
    var submitter = form.querySelector('[type="submit"]');
    if (submitter) submitter.disabled = true;
    formStatus.textContent = "Creating your check…";
    API.live.createCheck(state.config).then(function (chk) {
      formStatus.textContent = "";
      makeLink(chk.link);
      resetProvides();
      goTo(2);
    }, function (err) {
      formStatus.textContent = (err && err.kind === "unreachable")
        ? "The AfterDev backend could not be reached. Nothing was sent. Start it on 127.0.0.1:8787 and try again."
        : "We could not create the check. " + ((err && err.message) || "");
    }).then(function () { if (submitter) submitter.disabled = false; });
  });
  var formStatus = el("p", { class: "field-error form-status", role: "status", "aria-live": "polite" });
  form.appendChild(formStatus);

  /* ------------------------------------------------------------ 02 handover */
  var linkNode = $("#hand-link"), copyStatus = $("#copy-status");
  var submitBtn = $("#btn-submitted");
  var provideTimers = [];

  // Live: the link is the real one. The one-use capability sits after "#", so browsers never
  // send it to a server. It is shown shortened on screen and copied in full.
  var liveLink = null;
  function makeLink(link) {
    clear(linkNode);
    copyStatus.textContent = "";
    if (LIVE && link) {
      liveLink = link;
      var cut = link.indexOf("#");
      var hash = link.slice(cut);
      linkNode.appendChild(el("span", { class: "link-base", text: link.slice(0, cut) }));
      linkNode.appendChild(el("span", { class: "link-hash", text: hash.slice(0, 16) + "…" }));
      return;
    }
    state.linkHex = API.util.randomHex(16);
    linkNode.appendChild(el("span", { class: "link-base", text: "https://handover.afterdev.test/h" }));
    linkNode.appendChild(el("span", { class: "link-hash", text: "#" + state.linkHex }));
  }
  function fullLink() { return LIVE && liveLink ? liveLink : "https://handover.afterdev.test/h#" + state.linkHex; }
  $("#btn-copy").addEventListener("click", function () {
    ui.copyText(fullLink()).then(function (ok) {
      copyStatus.textContent = ok ? "Copied to clipboard" : "Copy failed. Select the link and copy it by hand.";
    });
  });
  linkNode.addEventListener("click", function () { $("#btn-copy").click(); });

  function resetProvides() {
    provideTimers.forEach(clearTimeout); provideTimers = [];
    submitBtn.disabled = false;
    if (rehearsalBtn) rehearsalBtn.disabled = false;
    if (handStatus) handStatus.textContent = "";
    $$("[data-provide]").forEach(function (li) {
      li.classList.remove("is-received");
      var s = $("[data-provide-state]", li);
      clear(s); s.appendChild(ui.glyph("pending", 12)); s.appendChild(el("span", { text: "Waiting" }));
    });
  }
  function receiveAll(then) {
    var items = $$("[data-provide]");
    var gap = AD.reduced ? 60 : 380;
    items.forEach(function (li, i) {
      provideTimers.push(setTimeout(function () {
        li.classList.add("is-received");
        var s = $("[data-provide-state]", li);
        clear(s); s.appendChild(ui.glyph("done", 10)); s.appendChild(el("span", { text: "Received" }));
      }, gap * (i + 1)));
    });
    provideTimers.push(setTimeout(then, gap * (items.length + 1.6)));
  }

  var handStatus = el("p", { class: "hand-sim", role: "status", "aria-live": "polite" });
  var rehearsalBtn = null;
  if (LIVE) {
    var sim = $(".hand-sim");
    if (sim) sim.textContent = "Press this once your developer has opened the link and submitted their release.";
    rehearsalBtn = el("button", { class: "btn btn-line btn-sm", type: "button", text: "Rehearsal: use AfterDev's own test storefront" });
    var side = $(".hand-actions").parentNode;
    side.appendChild(handStatus);
    side.appendChild(el("div", { class: "hand-rehearsal" }, [
      rehearsalBtn,
      el("p", { class: "hand-rehearsal-note", text: "Rehearsal only. This hands over an owned test storefront (Demo data · synthetic), not your app. Your app link and GitHub repo are not run yet." })
    ]));
    rehearsalBtn.addEventListener("click", function () {
      if (rehearsalBtn.disabled) return;
      rehearsalBtn.disabled = true; submitBtn.disabled = true;
      handStatus.textContent = "Handing over the test storefront…";
      API.live.rehearsalHandover(state.config.target).then(function () {
        state.config.rehearsal = true;
        handStatus.textContent = "Test storefront handed over.";
        receiveAll(function () { goTo(3, startRun); });
      }, function (err) {
        handStatus.textContent = "The rehearsal handover did not go through. " + ((err && err.message) || "");
        rehearsalBtn.disabled = false; submitBtn.disabled = false;
      });
    });
  }

  submitBtn.addEventListener("click", function () {
    if (submitBtn.disabled) return;
    submitBtn.disabled = true;
    if (LIVE) {
      handStatus.textContent = "Asking the backend…";
      API.live.handoverStatus().then(function (st) {
        if (st.submitted) { handStatus.textContent = "Your developer's submission was received."; receiveAll(function () { goTo(3, startRun); }); return; }
        handStatus.textContent = "Nothing has been submitted yet. Send the link to your developer, then press this again.";
        submitBtn.disabled = false;
      }, function (err) {
        handStatus.textContent = "We could not ask the backend. " + ((err && err.message) || "");
        submitBtn.disabled = false;
      });
      return;
    }
    var items = $$("[data-provide]");
    var gap = AD.reduced ? 60 : 380;
    items.forEach(function (li, i) {
      provideTimers.push(setTimeout(function () {
        li.classList.add("is-received");
        var s = $("[data-provide-state]", li);
        clear(s); s.appendChild(ui.glyph("done", 10)); s.appendChild(el("span", { text: "Received" }));
      }, gap * (i + 1)));
    });
    provideTimers.push(setTimeout(function () { goTo(3, startRun); }, gap * (items.length + 1.6)));
  });
  $("#btn-back-1").addEventListener("click", function () { resetProvides(); goTo(1); });

  /* ------------------------------------------------------------ 03 live check */
  var clockNode = $("#clock"), runIdNode = $("#run-id"), lockbar = $("#lockbar"), lockDigest = $("#lock-digest"), lockNote = $("#lock-note");
  var fault = $("#fault"), lanesNode = $("#lanes"), stepsNode = $("#steps"), announce = $("#announce");
  var btnCancel = $("#btn-cancel"), btnRetry = $("#btn-retry"), btnBack2 = $("#btn-back-2");
  var laneNodes = { A: $('[data-lane="A"]'), B: $('[data-lane="B"]') };
  var stepState = {}, stepNodes = {};

  // Copy B's phone is a clone of Copy A's wireframe: same build, same screen.
  (function () {
    var svg = $('[data-lane="A"] .device svg'), host = $("[data-device-b]");
    host.insertBefore(svg.cloneNode(true), host.firstChild);
  })();

  var STEP_WORD = { pending: "Pending", running: "Running", done: "Done", unfinished: "Could not finish" };
  API.STEPS.forEach(function (s, i) {
    var badgeNode = el("span", { class: "step-state" });
    var li = el("li", { class: "step", "data-state": "pending" }, [
      el("span", { class: "step-num", text: ("0" + (i + 1)).slice(-2) }),
      el("span", { class: "step-name", text: s.label }),
      badgeNode
    ]);
    stepNodes[s.id] = { li: li, badge: badgeNode, def: s };
    stepsNode.appendChild(li);
  });

  function setStep(id, st) {
    var n = stepNodes[id];
    if (!n) return;
    stepState[id] = st;
    n.li.setAttribute("data-state", st);
    clear(n.badge);
    n.badge.appendChild(ui.glyph(st, 12));
    n.badge.appendChild(el("span", { text: STEP_WORD[st] }));
    if (st === "running" || st === "unfinished") announce.textContent = n.def.label + ": " + STEP_WORD[st].toLowerCase();
    updateLanes();
  }
  function updateLanes() {
    ["A", "B"].forEach(function (k) {
      var active = null;
      API.STEPS.forEach(function (s) {
        if (stepState[s.id] === "running" && (s.lane === "both" || s.lane === k)) active = s;
      });
      var lane = laneNodes[k];
      lane.classList.toggle("is-running", state.running && !!active);
      $("[data-lane-state]", lane).textContent = !state.running ? "Stopped" : active ? "Running" : "Standing by";
    });
  }
  function addLog(laneKey, ts, text) {
    var box = $("[data-log]", laneNodes[laneKey]), list = $("ol", box);
    var stick = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
    list.appendChild(el("li", null, [el("time", { text: ts }), el("span", { text: text })]));
    while (list.childNodes.length > 60) list.removeChild(list.firstChild);
    if (stick) box.scrollTop = box.scrollHeight;
  }
  function formatClock(ms) {
    var t = Math.floor(ms / 100), m = Math.floor(t / 600), s = Math.floor(t / 10) % 60, d = t % 10;
    return ("0" + m).slice(-2) + ":" + ("0" + s).slice(-2) + "." + d;
  }
  AD.onFrame(function () {
    if (!state.running) return;
    var txt = formatClock(performance.now() - state.startedAt);
    if (clockNode.textContent !== txt) clockNode.textContent = txt;
  });

  function lockTo(digest) {
    var short = digest.length > 30 ? digest.slice(0, 19) + "…" + digest.slice(-6) : digest;
    lockDigest.textContent = short;
    lockDigest.setAttribute("title", digest);
    lockNote.textContent = "Built twice · one digest · feeds both copies";
    lockbar.setAttribute("data-state", "locked");
  }

  function resetLive() {
    stepState = {};
    API.STEPS.forEach(function (s) { setStep(s.id, "pending"); });
    ["A", "B"].forEach(function (k) {
      clear($("[data-log] ol", laneNodes[k]));
      $("[data-lane-state]", laneNodes[k]).textContent = "Standing by";
      laneNodes[k].classList.remove("is-running");
    });
    clockNode.textContent = "00:00.0";
    runIdNode.textContent = "—";
    lockbar.setAttribute("data-state", "building");
    lockDigest.textContent = "sha256: waiting for the build";
    lockDigest.removeAttribute("title");
    lockNote.textContent = "Feeds both copies";
    fault.hidden = true;
    lanesNode.classList.remove("is-faulted");
    btnCancel.hidden = false; btnRetry.hidden = true; btnBack2.hidden = true;
    announce.textContent = "";
  }

  function stopClock() {
    state.running = false;
    updateLanes();
  }

  function markUnfinished() {
    API.STEPS.forEach(function (s) { if (stepState[s.id] === "running") setStep(s.id, "unfinished"); });
  }

  function showFault(code, title, text, extraLink) {
    $("#fault-code").textContent = code;
    $("#fault-title").textContent = title;
    $("#fault-text").textContent = text;
    var acts = $("#fault-actions");
    clear(acts);
    if (extraLink) acts.appendChild(el("a", { class: "btn btn-line btn-sm", href: extraLink.href, text: extraLink.text }));
    fault.hidden = false;
    lanesNode.classList.add("is-faulted");
    btnCancel.hidden = true; btnRetry.hidden = false; btnBack2.hidden = false;
    fault.scrollIntoView({ block: "center", behavior: AD.reduced ? "auto" : "smooth" });
  }

  function startRun() {
    if (state.handle) state.handle.cancel();
    var token = ++state.token;
    resetLive();
    state.result = null;
    state.running = true;
    state.startedAt = performance.now();
    updateLanes();
    announce.textContent = "Check started.";
    var current = function () { return token === state.token; };

    state.handle = API.run(state.config, {
      onStart: function (info) {
        if (!current()) return;
        runIdNode.textContent = info.runId;
      },
      onEvent: function (ev) {
        if (!current()) return;
        if (ev.kind === "step") setStep(ev.step, ev.status);
        else if (ev.kind === "digest" && ev.digest) lockTo(ev.digest);
        else if (ev.kind === "log") {
          if (ev.lane === "both") { addLog("A", ev.ts, ev.text); addLog("B", ev.ts, ev.text); }
          else addLog(ev.lane, ev.ts, ev.text);
        }
      },
      onResult: function (result) {
        if (!current()) return;
        stopClock();
        btnCancel.hidden = true;
        state.result = result;
        if (result.buildDigest && lockbar.getAttribute("data-state") !== "locked") lockTo(result.buildDigest);
        API.store.saveResult(result);
        announce.textContent = "Both copies observed. Opening the result.";
        setTimeout(function () {
          if (!current()) return;
          API.chain.build(API.chain.seed(result)).then(function (entries) {
            if (!API.store.loadHistory(result.runId)) API.store.saveHistory(result.runId, entries);
          }).catch(function () {});
          renderResult(result);
          goTo(4);
        }, AD.reduced ? 200 : 900);
      },
      onError: function (err) {
        if (!current()) return;
        stopClock();
        markUnfinished();
        if (err && err.kind === "unreachable") {
          showFault("ERR · BACKEND UNREACHABLE", "Live mode could not reach the backend.",
            "Nothing was checked and no demo data was substituted. Start the AfterDev backend on 127.0.0.1:8787, then retry.",
            { href: "check.html", text: "Open the demo instead" });
        } else {
          showFault("ERR · " + String((err && err.kind) || "run").toUpperCase(), "We could not finish checking.",
            ((err && err.message) || "The run stopped unexpectedly.") + " No result was produced.", null);
        }
      }
    });
  }

  function cancelRun(silent) {
    if (state.handle) state.handle.cancel();
    state.handle = null;
    state.token++;
    var was = state.running;
    stopClock();
    if (was && !silent) {
      markUnfinished();
      announce.textContent = "Check cancelled.";
      showFault("CANCELLED BY YOU", "Check cancelled.", "No result was recorded. Retry when you are ready.", null);
    }
  }
  btnCancel.addEventListener("click", function () { cancelRun(false); btnRetry.focus(); });
  btnRetry.addEventListener("click", function () { startRun(); $("#h-3").focus({ preventScroll: true }); window.scrollTo(0, 0); });
  btnBack2.addEventListener("click", function () { cancelRun(true); goTo(1); });

  /* ------------------------------------------------------------ 04 result */
  var HEADLINE_PARTS = {
    1: ["Fix these ", "issues", " before paying"],
    2: ["We couldn't ", "finish", " checking"],
    3: ["Ready to review, ", "with notes", ""],
    4: ["All agreed ", "checks", " passed"]
  };
  var BIG_STAMP = {
    1: { cls: "is-fail", glyph: "fail",    top: "Repair request", main: "Fix first" },
    2: { cls: "is-warn", glyph: "blocked", top: "Inspection incomplete", main: "Not finished" },
    3: { cls: "is-note", glyph: "human",   top: "Human step open", main: "Review" },
    4: { cls: "is-ok",   glyph: "pass",    top: "Automated and manual", main: "Passed" }
  };
  var NEXT = {
    1: ["Send your developer the message below. Treat it as a repair request, not a dispute.",
        "Ask for a new release tag, then run this check again.",
        "Decide about payment after you have seen the new result. That decision is yours."],
    2: ["This result does not say the app is broken, and does not say it is fine.",
        "Run the check again once the observer or build problem is cleared.",
        "If it stops at the same place twice, share the message below with your developer."],
    3: ["Ask someone other than your developer to set the app up from its instructions, and note whether it worked.",
        "Write down anything you want your developer to confirm in writing.",
        "Decide about payment yourself. AfterDev does not release or hold money."],
    4: ["Keep this result with your invoice records.",
        "Confirm separately who owns the domain, hosting and accounts. This check does not cover ownership.",
        "Decide about payment yourself. AfterDev does not release or hold money."]
  };

  function outcomeWord(o) { return o === "PASS" ? "passed" : o === "FAIL" ? "failed" : o === "BLOCKED" ? "could not be checked" : "pending"; }

  function developerMessage(result) {
    var lvl = result.headlineLevel;
    var issues = result.rows.filter(function (r) {
      return !r.manual && r.comparison !== "BOTH_PASS";
    });
    var lines = ["Hi,", "",
      "Before the final invoice we ran a handover check on your latest release. We ran it twice: once with your accounts still connected, and once with only ours.", ""];
    if (issues.length) {
      lines.push(lvl === 2 ? "Some checks could not be completed, so we are not drawing a conclusion from them yet:" : "Could you help with these? We are treating them as repair requests:");
      issues.forEach(function (r) {
        var a = r.baseline && r.baseline.outcome, b = r.clientOnly && r.clientOnly.outcome;
        lines.push("- " + r.label + ": with your accounts it " + outcomeWord(a) + ", with only ours it " + outcomeWord(b) + ".");
        var reason = r.clientOnly && r.clientOnly.reason;
        if (reason) lines.push("  What we saw: " + reason);
      });
    } else {
      lines.push("The automated checks passed in both copies.");
    }
    if (result.rows.some(function (r) { return r.manual && r.pending; })) {
      lines.push("", "Still open: someone other than you will set the app up from the README. Could you make sure the steps are current?");
    }
    lines.push("", "Happy to go through it together. Thanks.");
    return lines.join("\n");
  }

  function sideCell(label, side, manual) {
    return el("div", { class: "rrow-side" }, [
      el("span", { class: "rrow-side-label", text: label }),
      ui.stamp(manual && (!side || !side.outcome) ? "PENDING" : side && side.outcome ? side.outcome : "BLOCKED")
    ]);
  }

  // One sentence a non-technical buyer can act on, per check.
  var PLAIN = {
    BOTH_PASS:    { word: "Works",           text: "This works with or without your developer." },
    CLIENT_GAP:   { word: "Breaks",          text: "This works today, but stops working once your developer's access is removed." },
    REVERSE_GAP:  { word: "Check this",      text: "This only works once your developer's accounts are removed. Ask them why." },
    BOTH_FAIL:    { word: "Broken",          text: "This does not work, even with your developer still connected." },
    INCONCLUSIVE: { word: "Not sure",        text: "We could not tell either way this time. Run the check again." },
    PENDING:      { word: "Needs a person",  text: "A person has to try this by hand. Nobody has done it yet." }
  };
  var PLAIN_GLYPH = { BOTH_PASS: "pass", CLIENT_GAP: "fail", REVERSE_GAP: "fail", BOTH_FAIL: "fail", INCONCLUSIVE: "blocked", PENDING: "human" };

  function renderResult(result) {
    var root = $("#result-root");
    clear(root);
    var lvl = result.headlineLevel;
    var parts = HEADLINE_PARTS[lvl], big = BIG_STAMP[lvl];
    var auto = result.rows.filter(function (r) { return !r.manual; });
    var cFail = auto.filter(function (r) { return API.isConfirmedFail(r.baseline) || API.isConfirmedFail(r.clientOnly); }).length;
    var cInc = auto.filter(function (r) { return r.comparison === "INCONCLUSIVE" && !(API.isConfirmedFail(r.baseline) || API.isConfirmedFail(r.clientOnly)); }).length;
    var cPass = auto.filter(function (r) { return r.comparison === "BOTH_PASS"; }).length;
    var cMan = result.rows.filter(function (r) { return r.manual && r.pending; }).length;

    var h = el("h2", { class: "verdict verdict-" + lvl, id: "h-4", tabindex: "-1" }, [
      parts[0], el("em", { class: "t-serif", text: parts[1] }), parts[2]
    ]);

    var stampBig = el("div", { class: "bigstamp " + big.cls, "aria-hidden": "true" }, [
      el("span", { class: "bigstamp-top", text: big.top }),
      el("span", { class: "bigstamp-main" }, [ui.glyph(big.glyph, 30), el("span", { text: big.main })]),
      el("span", { class: "bigstamp-sub", text: result.buildDigestShort + " · " + result.observedUtc.slice(0, 10) })
    ]);

    function tally(n, label, cls) {
      return el("div", { class: "tally " + (n ? cls : "is-zero") }, [el("span", { class: "tally-n", text: String(n) }), el("span", { class: "tally-l", text: label })]);
    }

    var hero = el("section", { class: "result-hero cv-ink", "aria-labelledby": "h-4" }, [
      el("span", { class: "crop tl" }), el("span", { class: "crop tr" }), el("span", { class: "crop bl" }), el("span", { class: "crop br" }),
      el("div", { class: "wrap" }, [
        el("p", { class: "spec" }, [el("b", { text: "[ 04 ]" }), "Result" + (result.context && result.context.targetLabel ? " · " + result.context.targetLabel : "")]),
        h,
        stampBig,
        el("div", { class: "tallies" }, [
          tally(cPass, "work without your developer", "is-ok"),
          tally(cFail, "need fixing", "is-fail"),
          tally(cInc, "we could not tell", "is-warn"),
          tally(cMan, "need a person to try", "is-note")
        ])
      ])
    ]);

    var metaBand = el("dl", { class: "meta-band" }, [
          el("div", null, [el("dt", { text: "Provenance" }), el("dd", { text: result.provenanceTier })]),
          el("div", null, [el("dt", { text: "Observed (UTC)" }), el("dd", { text: result.observedUtc })]),
          el("div", null, [el("dt", { text: "Build" }), el("dd", { text: result.buildDigestShort })]),
          el("div", null, [el("dt", { text: "Criteria" }), el("dd", { text: result.criterionRevision })]),
          el("div", null, [el("dt", { text: "Source" }), el("dd", { text: result.source === "live" ? "Live backend" : result.source === "import" ? "Imported file" : "In-browser run" })])
    ]);

    var supporting = result.supportingRows || [];
    // Advisory rows that failed are always shown to the buyer (verdict map); the rest stay in the technical details.
    var advisory = supporting.filter(function (r) { return r.status === "FAILED"; });
    var plainList = el("ul", { class: "plain-list" });
    result.rows.concat(advisory).forEach(function (r, i) {
      var key = r.manual && r.pending ? "PENDING" : r.comparison;
      var p = PLAIN[key] || PLAIN.INCONCLUSIVE;
      plainList.appendChild(el("li", { class: "plain-item is-" + key.toLowerCase().replace(/_/g, "-"), "data-reveal": "", style: { "--d": (i * 60) + "ms" } }, [
        el("span", { class: "plain-word" }, [ui.glyph(PLAIN_GLYPH[key] || "blocked", 14), el("span", { text: p.word })]),
        el("div", null, [el("h4", { text: (r.supporting ? "Supporting check · " : "") + r.label }), el("p", { text: p.text })])
      ]));
    });

    var list = el("ol", { class: "rrows" });
    result.rows.concat(supporting).forEach(function (r, i) {
      var flagged = API.isConfirmedFail(r.baseline) || API.isConfirmedFail(r.clientOnly);
      list.appendChild(el("li", { class: "rrow" + (flagged ? " is-flagged" : ""), "data-reveal": "", style: { "--d": (i * 60) + "ms" } }, [
        el("div", { class: "rrow-name" }, [el("h4", { text: r.label }), el("span", { class: "code", text: r.code + (r.supporting ? " · supporting, not in the headline" : "") })]),
        sideCell("Copy A", r.baseline, r.manual),
        sideCell("Copy B", r.clientOnly, r.manual),
        el("div", { class: "rrow-cmp" }, [el("code", { text: r.comparison }), el("span", { text: API.COMPARISON_TEXT[r.comparison] || "" })]),
        el("p", { class: "rrow-why", text: r.explanation })
      ]));
    });

    var message = developerMessage(result);
    var msgBox = el("pre", { class: "message", tabindex: "0", text: message });
    var msgStatus = el("span", { class: "copy-status", role: "status", "aria-live": "polite" });
    var copyBtn = el("button", { class: "btn btn-solid", type: "button", text: "Copy message for your developer", onclick: function () {
      ui.copyText(message).then(function (ok) { msgStatus.textContent = ok ? "Copied to clipboard" : "Copy failed. Select the text and copy it by hand."; });
    } });

    var nextList = el("ol", { class: "next-list" });
    NEXT[lvl].forEach(function (t, i) {
      nextList.appendChild(el("li", null, [el("span", { class: "next-n", text: ("0" + (i + 1)).slice(-2) }), el("p", { text: t })]));
    });

    var untested = el("ul", { class: "untested" });
    (result.limitations.length ? result.limitations : ["The backend did not list its limitations for this run."]).forEach(function (t) {
      untested.appendChild(el("li", null, [el("p", { text: t })]));
    });

    var reportHref = "report.html?run=" + encodeURIComponent(result.runId) + (LIVE ? "&mode=live" : "");

    var body = el("div", { class: "result-body cv-bone" }, [
      el("section", { class: "wrap rsec", "aria-labelledby": "h-rows" }, [
        el("div", { class: "rsec-head" }, [el("p", { class: "spec" }, [el("b", { text: "[ RESULT ]" }), "In plain words"]), el("h3", { class: "t-h2", id: "h-rows", text: "What we found" })]),
        plainList
      ]),
      el("section", { class: "wrap rsec next-grid", "aria-labelledby": "h-next" }, [
        el("div", null, [
          el("p", { class: "spec" }, [el("b", { text: "[ NEXT ]" }), "Your move"]),
          el("h3", { class: "t-h2", id: "h-next", text: "What to do next" }),
          nextList
        ]),
        el("div", { class: "msg-card" }, [
          el("div", { class: "msg-head" }, [el("span", { text: "Draft · to your developer" }), el("span", { text: "Editable after you paste" })]),
          msgBox,
          el("div", { class: "msg-actions" }, [copyBtn, msgStatus])
        ])
      ]),
      el("section", { class: "wrap rsec untested-grid", "aria-labelledby": "h-untested" }, [
        el("div", null, [
          el("p", { class: "spec" }, [el("b", { text: "[ LIMITS ]" }), "Read before you rely on it"]),
          el("h3", { class: "t-h2", id: "h-untested", text: "What this did not test" })
        ]),
        untested,
        el("p", { class: "human-note" }, [ui.glyph("human", 22), el("span", { text: "Paying is a human decision. AfterDev never moves, releases or holds money, and this result is not a payment instruction." })])
      ]),
      el("div", { class: "wrap result-actions" }, [
        el("button", { class: "btn btn-primary btn-lg", type: "button", text: "Check again", onclick: function () { goTo(3, startRun); } }),
        el("button", { class: "btn btn-line btn-lg", type: "button", text: "Change details", onclick: function () { goTo(1); } })
      ]),
      el("details", { class: "wrap tech" }, [
        el("summary", null, [el("span", { text: "Technical details" }), el("span", { class: "tech-hint", text: "Optional. For developers." })]),
        el("div", { class: "tech-body" }, [
          metaBand,
          list,
          el("a", { class: "btn btn-line", href: reportHref, onclick: function () { API.store.saveResult(result); } }, [
            "Open full technical report ", el("span", { class: "arrow", "aria-hidden": "true", text: "→" })
          ])
        ])
      ])
    ]);

    root.appendChild(hero);
    root.appendChild(body);
  }

  /* ------------------------------------------------------------ developer view (live handover link) */
  // The link carries a one-use capability after "#handover=". Read it once, take it out of the
  // address bar and history at once, and exchange it in a POST body.
  function developerView(capability) {
    $$(".stage").forEach(function (s) { s.hidden = true; });
    if (rail) rail.hidden = true;
    var status = el("p", { class: "hand-sim", role: "status", "aria-live": "polite", text: "Opening the handover…" });
    var body = el("div", { class: "dev-body" });
    var previous = $("#dev-view");
    if (previous) previous.parentNode.removeChild(previous);
    var section = el("section", { id: "dev-view", class: "stage stage-hand cv-ink is-active is-in-view", "aria-labelledby": "h-dev" }, [
      el("div", { class: "wrap" }, [
        el("p", { class: "spec" }, [el("b", { text: "[ DEV ]" }), "Developer handover"]),
        el("h2", { class: "q", id: "h-dev", tabindex: "-1", text: "Hand over your release" }),
        el("p", { class: "lede", text: "Pick the release AfterDev should run, and name the agency accounts it currently uses. Names only. Never a password, key or token." }),
        el("p", { class: "hand-sim", text: "Keep this tab open until you submit. The link works once, so reloading before you submit means the buyer must send a new one." }),
        body, status
      ])
    ]);
    $("main").appendChild(section);
    $("#h-dev").focus({ preventScroll: true });

    API.live.developerOpen(capability).then(function (h) {
      if (h.submitted) { status.textContent = "This handover was already submitted. Nothing else to do."; return; }
      if (!h.sources.length) { status.textContent = "The backend offers no sources to run."; return; }
      status.textContent = "";
      var select = el("select", { id: "dev-source", class: "input" });
      h.sources.forEach(function (s, i) {
        var label = s.sourceHandle + " · " + s.sourceRef + (s.kind === "fixture" ? " · owned test storefront (Demo data · synthetic)" : "");
        select.appendChild(el("option", { value: String(i), text: label }));
      });
      var boxes = h.agencyResourceNames.map(function (name) {
        var box = el("input", { type: "checkbox", value: name, checked: true });
        return { name: name, box: box, row: el("label", { class: "dev-check" }, [box, el("code", { text: " " + name })]) };
      });
      var send = el("button", { class: "btn btn-primary", type: "button", text: "Submit handover" });
      send.addEventListener("click", function () {
        send.disabled = true;
        status.textContent = "Submitting…";
        var chosen = h.sources[+select.value];
        var names = boxes.filter(function (b) { return b.box.checked; }).map(function (b) { return b.name; });
        API.live.developerSubmit(chosen, names).then(function () {
          clear(body);
          status.textContent = "Submitted. The buyer can start the check now. You can close this tab.";
        }, function (err) {
          status.textContent = "The submission did not go through. " + ((err && err.message) || "");
          send.disabled = false;
        });
      });
      body.appendChild(el("label", { class: "label", for: "dev-source", text: "Release to run" }));
      body.appendChild(select);
      body.appendChild(el("p", { class: "label", text: "Agency accounts this release uses (names only)" }));
      boxes.forEach(function (b) { body.appendChild(b.row); });
      body.appendChild(send);
    }, function (err) {
      status.textContent = err && err.status === 403
        ? "This handover link was already used or has expired. Ask the buyer for a new one."
        : "We could not open the handover. " + ((err && err.message) || "");
    });
  }

  function takeCapability() {
    var m = /^#handover=([A-Za-z0-9_-]{30,200})$/.exec(window.location.hash || "");
    if (!m) return null;
    try { history.replaceState(null, "", window.location.pathname + window.location.search); } catch (e) {}
    return m[1];
  }
  if (LIVE) {
    // A link pasted into an already open tab changes only the hash, without a reload.
    window.addEventListener("hashchange", function () {
      // This tab already holds a buyer check: the link belongs to the developer. Do not use it up here.
      if (API.live.hasSession() && /^#handover=/.test(window.location.hash || "")) {
        try { history.replaceState(null, "", window.location.pathname + window.location.search); } catch (e) {}
        announce.textContent = "That is the handover link for your developer. Send it to them; it was not used here.";
        if (state.step === 2) handStatus.textContent = announce.textContent;
        return;
      }
      var cap = takeCapability();
      if (cap) { cancelRun(true); developerView(cap); }
    });
    var devCapability = takeCapability();
    if (devCapability) { developerView(devCapability); devCapability = null; return; }
  }

  updateRail();
  requestAnimationFrame(function () { $("#stage-1").classList.add("is-in-view"); placeRail(); });
})();
