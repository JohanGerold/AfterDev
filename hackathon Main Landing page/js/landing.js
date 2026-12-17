/* ==========================================================================
   AfterDev · landing.js
   Native scroll only. Pinned sections read getBoundingClientRect in AD.onFrame
   and write transforms / opacity. No unsafe DOM sinks.
   ========================================================================== */
(function () {
  "use strict";

  var AD = window.AD;
  if (!AD) return;

  var html = document.documentElement;
  var SVGNS = "http://www.w3.org/2000/svg";
  var BUYER = "buyer-store@testupi";
  var AGENCY = "dev-agency@testupi";

  /* ---------- helpers ---------- */
  function qs(s, root) { return (root || document).querySelector(s); }
  function qsa(s, root) { return Array.prototype.slice.call((root || document).querySelectorAll(s)); }
  function byId(id) { return document.getElementById(id); }
  function clamp(v, a, b) { return v < a ? a : v > b ? b : v; }
  function lerp(a, b, t) { return a + (b - a) * t; }
  function range(a, b, v) { return clamp((v - a) / (b - a), 0, 1); }
  function smooth(a, b, v) { var t = range(a, b, v); return t * t * (3 - 2 * t); }
  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); }
  function svgEl(tag, attrs) {
    var n = document.createElementNS(SVGNS, tag);
    Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, String(attrs[k])); });
    return n;
  }
  /* Flag that tracks whether a node is near the viewport, to pause work offscreen. */
  function watch(node) {
    var state = { visible: true };
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(function (entries) {
        state.visible = entries[entries.length - 1].isIntersecting;
      }, { rootMargin: "120px 0px" }).observe(node);
    }
    return state;
  }
  function onceVisible(node, fn, threshold) {
    if (!("IntersectionObserver" in window)) { fn(); return; }
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (e.isIntersecting) { io.disconnect(); fn(); }
      });
    }, { threshold: threshold || 0.4 });
    io.observe(node);
  }

  function seeded(seed) {
    var h = 2166136261;
    for (var i = 0; i < seed.length; i++) h = Math.imul(h ^ seed.charCodeAt(i), 16777619);
    return function () {
      h = Math.imul(h ^ (h >>> 15), 2246822507);
      h = Math.imul(h ^ (h >>> 13), 3266489909);
      h ^= h >>> 16;
      return (h >>> 0) / 4294967296;
    };
  }
  function qrMatrix(seed) {
    var rand = seeded(seed), m = [], n = 21, x, y;
    for (y = 0; y < n; y++) {
      m.push([]);
      for (x = 0; x < n; x++) m[y].push(rand() < 0.47);
    }
    [[0, 0], [14, 0], [0, 14]].forEach(function (c) {
      for (var dy = -1; dy <= 7; dy++) {
        for (var dx = -1; dx <= 7; dx++) {
          var px = c[0] + dx, py = c[1] + dy;
          if (px < 0 || py < 0 || px >= n || py >= n) continue;
          var inside = dx >= 0 && dx <= 6 && dy >= 0 && dy <= 6;
          m[py][px] = inside && (dx === 0 || dx === 6 || dy === 0 || dy === 6 || (dx >= 2 && dx <= 4 && dy >= 2 && dy <= 4));
        }
      }
    });
    return m;
  }
  function buildQr() {
    var path = qs("#qr-sym .qr-path");
    if (path) {
      var d = "";
      qrMatrix("urbancraft-0412").forEach(function (row, y) {
        row.forEach(function (on, x) { if (on) d += "M" + x + " " + y + "h1v1h-1z"; });
      });
      path.setAttribute("d", d);
    }
    var card = byId("qr-svg");
    if (card) {
      qrMatrix("payee-hijack-r05").forEach(function (row, y) {
        row.forEach(function (on, x) {
          if (!on) return;
          var payee = x >= 7 && x <= 19 && y >= 9 && y <= 13;
          card.appendChild(svgEl("rect", { x: x * 12, y: y * 12, width: 11.4, height: 11.4, class: payee ? "is-payee" : "" }));
        });
      });
    }
  }

  /* ---------- Hero scanner ---------- */
  function hero() {
    var hv = qs("[data-xray]");
    if (!hv) return;
    var state = watch(hv), lens = qs(".xr-win", hv);
    var active = false, x = 50, y = 72;
    function place() {
      lens.style.clipPath = "circle(28% at " + x + "% " + y + "%)";
    }
    function inspect(e) {
      var r = hv.getBoundingClientRect();
      active = true;
      x = clamp(100 * (e.clientX - r.left) / r.width, 0, 100);
      y = clamp(100 * (e.clientY - r.top) / r.height, 0, 100);
      place();
    }
    hv.addEventListener("pointerdown", inspect);
    hv.addEventListener("pointermove", inspect);
    hv.addEventListener("pointerleave", function (e) {
      if (e.pointerType !== "touch") active = false;
    });
    place();
    if (!AD.reduced) AD.onFrame(function (t) {
      if (!state.visible || active) return;
      x += (50 + 17 * Math.sin(t / 1150) - x) * 0.08;
      y += (52 + 25 * Math.cos(t / 1540) - y) * 0.08;
      place();
    });
  }

  function marquee() {
    var rows = qsa("[data-marq]");
    if (!rows.length || AD.reduced) return;
    var state = watch(rows[0].parentNode);
    var items = rows.map(function (row) {
      return { track: qs(".marq-track", row), dir: parseFloat(row.getAttribute("data-marq")) || -1, pos: 0, half: 0 };
    });
    function measure() { items.forEach(function (m) { m.half = m.track.scrollWidth / 2; }); }
    measure();
    window.addEventListener("resize", measure);
    window.addEventListener("load", measure);
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(measure);

    var lastT = 0, lastY = window.scrollY, boost = 0;
    AD.onFrame(function (t) {
      var dt = Math.min(64, t - lastT) || 16;
      lastT = t;
      var y = window.scrollY;
      boost += (Math.min(60, Math.abs(y - lastY)) - boost) * 0.1;
      lastY = y;
      if (!state.visible) return;
      items.forEach(function (m) {
        if (!m.half) return;
        m.pos = (m.pos - m.dir * (dt * 0.055 + boost * 0.5)) % m.half;
        if (m.pos < 0) m.pos += m.half;
        m.track.style.transform = "translate3d(" + (-m.pos) + "px,0,0)";
      });
    });
  }

  /* ---------- story: pinned, four chapters driven by scroll ---------- */
  function story() {
    var sec = qs("[data-story]");
    if (!sec) return;
    var pin = qs(".story-pin", sec);
    var scene = qs(".scene", sec);
    var ink = qs(".story-bg-ink", sec);
    var chapters = qsa(".ch", sec);
    var ticks = qsa(".rail-tick", sec);
    var stamp = qs(".verdict-stamp", sec);
    var readouts = qsa(".ro", sec);
    var groupA = [byId("sc-a"), byId("sx-a"), byId("sf-a")];
    var groupB = [byId("sc-b"), byId("sx-b"), byId("sf-b")];
    var tagA = byId("tag-a"), nodesA = byId("nodes-a"), nodesB = byId("nodes-b");
    var okFlags = byId("ok-flags"), beamRect = byId("beam-rect"), beamVis = byId("beam-vis");
    var flagsA = [0, 1, 2, 3].map(function (i) { return byId("fl-a" + i); });
    var flagsB = [0, 1, 2, 3].map(function (i) { return byId("fl-b" + i); });

    var narrowMq = window.matchMedia("(max-width: 860px)");
    var isStatic = AD.reduced || window.matchMedia("(max-height: 520px)").matches;
    var state = watch(sec);
    var last = -1, chapter = 0, hit = false;

    function setOpacity(node, v) { node.style.opacity = v.toFixed(3); }

    function render(p) {
      var narrow = narrowMq.matches;
      pin.style.setProperty("--p", p.toFixed(4));
      var ci = smooth(0.22, 0.28, p) + smooth(0.47, 0.53, p) + smooth(0.72, 0.78, p);
      pin.style.setProperty("--ci", ci.toFixed(4));

      var ch = Math.min(3, Math.floor(p * 4));
      if (!isStatic && ch !== chapter) {
        chapter = ch;
        chapters.forEach(function (c, i) { c.classList.toggle("is-on", i === ch); });
        ticks.forEach(function (tick, i) { tick.classList.toggle("is-on", i <= ch); });
      }

      /* chapter 2: the copies split and drift apart */
      var split = smooth(0.2, 0.46, p);
      var drift = smooth(0.5, 1, p);
      var ax = -((narrow ? 143 : 250) * split + (narrow ? 0 : 30) * drift);
      var bx = -ax;
      groupA.forEach(function (g) { g.style.transform = "translate(" + ax.toFixed(1) + "px, 0px)"; });
      groupB.forEach(function (g) {
        g.style.transform = "translate(" + bx.toFixed(1) + "px, 0px)";
        setOpacity(g, smooth(0.2, 0.28, p));
      });
      setOpacity(tagA, split);
      setOpacity(nodesA, smooth(0.3, 0.44, p));
      setOpacity(nodesB, smooth(0.3, 0.44, p));
      setOpacity(okFlags, narrow ? 0 : 1 - smooth(0.13, 0.23, p));
      setOpacity(ink, smooth(0.42, 0.58, p));

      /* chapter 3: the beam sweeps both copies */
      var bp = range(0.5, 0.74, p);
      var cx = lerp(narrow ? 120 : -90, narrow ? 880 : 1090, bp);
      var move = "translate(" + (cx - 75).toFixed(1) + " 0)";
      beamRect.setAttribute("transform", move);
      beamVis.setAttribute("transform", move);
      setOpacity(beamVis, bp > 0 && bp < 1 ? 1 : 0);
      var centerA = 500 + ax, centerB = 500 + bx;
      [-50, 0, 30, 60].forEach(function (offset, i) {
        flagsA[i].classList.toggle("is-on", bp > 0 && (bp >= 1 || cx > centerA + offset));
        flagsB[i].classList.toggle("is-on", bp > 0 && (bp >= 1 || cx > centerB + offset));
      });
      [0.57, 0.655, 0.72].forEach(function (at, i) { readouts[i].classList.toggle("is-on", p > at); });

      /* chapter 4: the stamp slams down */
      if (isStatic) return;
      var t = range(0.78, 0.85, p);
      stamp.style.opacity = Math.min(1, t * 4).toFixed(3);
      stamp.style.transform = "translate(-50%, -50%) rotate(-3deg) scale(" + lerp(0.82, 1, t).toFixed(3) + ")";
      var nowHit = t >= 1;
      if (nowHit !== hit) {
        hit = nowHit;
        stamp.classList.toggle("is-hit", hit);
        pin.classList.toggle("is-shake", hit);
      }
    }

    function frameView() {
      scene.setAttribute("viewBox", narrowMq.matches ? "215 56 570 570" : "0 0 1000 680");
      last = -1;
    }
    frameView();
    function onMq() { frameView(); if (isStatic) render(1); }
    if (narrowMq.addEventListener) narrowMq.addEventListener("change", onMq);

    if (isStatic) {
      sec.classList.add("is-static");
      chapters.forEach(function (c) { c.classList.add("is-on"); });
      render(1);
      return;
    }

    function progress() {
      var total = sec.offsetHeight - pin.offsetHeight;
      return total > 0 ? clamp(-sec.getBoundingClientRect().top / total, 0, 1) : 0;
    }
    render(progress());
    AD.onFrame(function () {
      if (!state.visible) return;
      var p = progress();
      if (Math.abs(p - last) < 0.0004) return;
      last = p;
      render(p);
    });
  }

  /* ---------- industry figures: counters ---------- */
  function counters() {
    if (AD.reduced || !("IntersectionObserver" in window)) return;
    qsa("[data-count]").forEach(function (node) {
      var target = parseFloat(node.getAttribute("data-count"));
      var dec = parseInt(node.getAttribute("data-dec") || "0", 10);
      var prefix = node.getAttribute("data-prefix") || "";
      var suffix = node.getAttribute("data-suffix") || "";
      var group = node.hasAttribute("data-group");
      var final = node.textContent;
      function fmt(v) { return prefix + (group ? Math.round(v).toLocaleString("en-US") : v.toFixed(dec)) + suffix; }
      node.textContent = fmt(0);
      onceVisible(node, function () {
        var start = null;
        function step(now) {
          if (start === null) start = now;
          var t = clamp((now - start) / 650, 0, 1);
          node.textContent = t < 1 ? fmt(target * (1 - Math.pow(2, -10 * t))) : final;
          if (t < 1) requestAnimationFrame(step);
        }
        requestAnimationFrame(step);
      }, 0.6);
    });
  }

  /* ---------- traps: horizontal pinned scroll ---------- */
  function traps() {
    var sec = qs("[data-traps]");
    if (!sec) return;
    var pin = qs(".traps-pin", sec), track = qs(".traps-track", sec);
    var cards = qsa(".trap", sec), nums = qsa("[data-trap-num]", sec);
    var mq = window.matchMedia("(min-width: 861px) and (min-height: 560px)");
    var state = watch(sec);
    var pinned = false, travel = 0, boxes = [], last = -1;

    function measure() {
      pinned = mq.matches && !AD.reduced;
      sec.classList.toggle("is-pinned", pinned);
      if (!pinned) {
        sec.style.height = "";
        track.style.transform = "";
        nums.forEach(function (n) { n.style.transform = ""; });
        return;
      }
      travel = Math.max(0, track.scrollWidth - pin.clientWidth);
      sec.style.height = (travel + window.innerHeight) + "px";
      var origin = track.getBoundingClientRect().left;
      boxes = cards.map(function (c) {
        var r = c.getBoundingClientRect();
        return { left: r.left - origin, width: r.width };
      });
      last = -1;
    }
    function progress() {
      var total = sec.offsetHeight - window.innerHeight;
      return total > 0 ? clamp(-sec.getBoundingClientRect().top / total, 0, 1) : 0;
    }
    function render() {
      if (!pinned || !state.visible) return;
      var p = progress();
      if (Math.abs(p - last) < 0.0001) return;
      last = p;
      var x = -p * travel, vw = pin.clientWidth;
      track.style.transform = "translate3d(" + x.toFixed(1) + "px,0,0)";
      boxes.forEach(function (b, i) {
        var d = b.left + b.width / 2 + x - vw / 2;
        nums[i].style.transform = "translate3d(" + (d * 0.14).toFixed(1) + "px,0,0)";
      });
    }

    measure();
    window.addEventListener("resize", measure);
    window.addEventListener("load", function () {
      measure();
      /* heights above a deep link may have changed: line the target up again */
      var id = window.location.hash.slice(1);
      var target = id && byId(id);
      if (target) target.scrollIntoView();
    });
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(measure);
    AD.onFrame(render);

    /* keyboard: bring a focused card into view through the page scroll */
    pin.addEventListener("scroll", function () { if (pinned) { pin.scrollLeft = 0; pin.scrollTop = 0; } });
    track.addEventListener("focusin", function (e) {
      if (!pinned || !travel) return;
      var r = e.target.getBoundingClientRect();
      pin.scrollLeft = 0;
      if (r.left >= 0 && r.right <= window.innerWidth) return;
      var card = e.target.closest(".trap, .traps-outro, .traps-intro");
      if (!card) return;
      var box = card.getBoundingClientRect();
      var left = box.left - track.getBoundingClientRect().left;
      var p = clamp((left - (pin.clientWidth - box.width) / 2) / travel, 0, 1);
      var top = window.scrollY + sec.getBoundingClientRect().top;
      window.scrollTo(0, top + p * (sec.offsetHeight - window.innerHeight));
    });
  }

  /* ---------- trap card illustrations ---------- */
  function vizQr() {
    var btn = byId("qr-btn"), out = byId("qr-decode");
    if (!btn) return;
    var frame = btn.closest(".trap-viz").querySelector(".qr-frame");
    var timers = [], on = false;
    var parts = [["uri-dim", "upi://pay?pa="], ["mark", AGENCY], ["uri-dim", "&pn=UrbanCraft%20Store&am=1499.00&cu=INR"]];
    var total = parts.reduce(function (n, p) { return n + p[1].length; }, 0);

    function paint(chars) {
      clear(out);
      var left = chars;
      parts.forEach(function (part) {
        if (left <= 0) return;
        var str = part[1].slice(0, left);
        left -= str.length;
        out.appendChild(part[0] === "mark" ? AD.el("mark", { text: str }) : AD.el("span", { class: part[0], text: str }));
      });
    }
    function reset() {
      timers.forEach(clearTimeout);
      timers = [];
      on = false;
      frame.classList.remove("is-scanning", "is-read");
      clear(out);
      out.appendChild(AD.el("span", { class: "uri-dim", text: "upi://pay?pa=" }));
      out.appendChild(AD.el("span", { class: "uri-hide", text: "••••••••••••••••" }));
      btn.textContent = "Scan this QR";
      btn.setAttribute("aria-pressed", "false");
    }
    function scan() {
      on = true;
      btn.textContent = "Reset scan";
      btn.setAttribute("aria-pressed", "true");
      if (AD.reduced) { frame.classList.add("is-read"); paint(total); return; }
      frame.classList.add("is-scanning");
      timers.push(setTimeout(function () {
        frame.classList.add("is-read");
        paint(total);
      }, 880));
    }
    btn.addEventListener("click", function () { if (on) reset(); else scan(); });
    onceVisible(frame, function () { if (!on) timers.push(setTimeout(scan, 500)); }, 0.9);
  }

  function vizFallback() {
    var btn = byId("fb-btn"), art = byId("fb-svg"), count = byId("fb-count"), ro = byId("fb-ro");
    if (!btn) return;
    var cut = false;
    btn.addEventListener("click", function () {
      cut = !cut;
      art.classList.toggle("is-cut", cut);
      count.textContent = cut ? "0" : "1";
      ro.classList.toggle("is-bad", cut);
      ro.textContent = cut
        ? "COPY B · only you · receipts 0 · FAIL → CLIENT_GAP"
        : "COPY A · agency connected · receipts 1 · PASS";
      btn.textContent = cut ? "Restore agency access" : "Remove agency access";
      btn.setAttribute("aria-pressed", cut ? "true" : "false");
    });
  }

  function vizFake() {
    var btn = byId("fs-pay"), toast = byId("fs-toast"), log = byId("fs-log");
    var mail = byId("fs-mail"), cb = byId("fs-cb");
    if (!btn) return;
    var timers = [];
    function add(text, bad) { log.appendChild(AD.el("li", { text: text, class: bad ? "is-bad" : false })); }
    btn.addEventListener("click", function () {
      timers.forEach(clearTimeout);
      timers = [];
      clear(log);
      toast.classList.remove("is-on");
      toast.textContent = "";
      mail.parentNode.classList.remove("is-bad");
      cb.parentNode.classList.remove("is-bad");
      add("T+0.0s · button pressed");
      function later(ms, fn) { timers.push(setTimeout(fn, AD.reduced ? 0 : ms)); }
      later(300, function () {
        toast.textContent = "Payment received, email sent!";
        toast.classList.add("is-on");
        add('T+0.3s · screen says "Payment received, email sent!"');
      });
      later(1100, function () {
        add("T+1.1s · mail sink :7102 · 0 messages", true);
        mail.parentNode.classList.add("is-bad");
      });
      later(1700, function () {
        add("T+1.7s · callback sink · 0 hits", true);
        cb.parentNode.classList.add("is-bad");
        btn.textContent = "Pay again";
      });
    });
  }

  function vizStorage() {
    var btn = byId("fg-restart"), count = byId("fg-count"), state = byId("fg-state");
    if (!btn) return;
    var rows = qsa("#fg-list li");
    var meta = count.closest(".fg-meta");
    var wiped = false, timers = [];
    btn.addEventListener("click", function () {
      timers.forEach(clearTimeout);
      timers = [];
      meta.classList.remove("is-bad");
      if (wiped) {
        wiped = false;
        rows.forEach(function (r) { r.classList.remove("is-gone"); });
        count.textContent = "3";
        state.textContent = "RUNNING";
        btn.textContent = "Restart the app";
        return;
      }
      wiped = true;
      state.textContent = "RESTARTING…";
      btn.textContent = "Place the orders again";
      rows.forEach(function (r, i) {
        timers.push(setTimeout(function () {
          r.classList.add("is-gone");
          count.textContent = String(rows.length - 1 - i);
          if (i === rows.length - 1) {
            state.textContent = "ORDERS AFTER RESTART 0";
            meta.classList.add("is-bad");
          }
        }, AD.reduced ? 0 : 500 + i * 260));
      });
    });
  }

  /* ---------- interactive x-ray ---------- */
  function xray() {
    var form = byId("xray-form");
    if (!form) return;
    var uri = byId("xr-uri"), body = byId("xr-body"), stamp = byId("xr-code"), sweep = byId("xr-scan");
    var head = byId("xr-head"), mode = byId("xr-mode"), match = byId("xr-match");
    var headLabel = byId("xr-head-l"), headline = byId("xr-headline"), note = byId("xr-note"), untested = byId("xr-nt");

    var CHECKS = [["Receipt email", "R-02"], ["QR payee", "R-05"], ["Orders after restart", "R-01"], ["Screen claims", "not evidence"]];
    var CLAIM = '"Payment received, email sent!"';
    function ok(t) { return ["ok", t]; }
    function bad(t) { return ["bad", t]; }
    function said(t) { return ["claim", t]; }
    var good = [ok("1 at mail sink"), ok(BUYER), ok("1 of 1 kept"), said(CLAIM)];

    var BUILDS = {
      hijack: {
        build: "sha256:ca5c52a3…", payee: AGENCY, code: "BOTH_FAIL", check: "R-05",
        a: [ok("1 at mail sink"), bad(AGENCY), ok("1 of 1 kept"), said(CLAIM)],
        b: [ok("1 at mail sink"), bad(AGENCY), ok("1 of 1 kept"), said(CLAIM)],
        note: "Both copies send the buyer's money to a different UPI ID. Treat it as a repair request: the QR should point to " + BUYER + "."
      },
      fallback: {
        build: "sha256:7b1e09d4…", payee: BUYER, code: "CLIENT_GAP", check: "R-02",
        a: good,
        b: [bad("0 at mail sink"), ok(BUYER), ok("1 of 1 kept"), said(CLAIM)],
        note: "Receipts work only while the agency's account is connected. Ask for the app to send through your own email settings."
      },
      fake: {
        build: "sha256:3fa90c6e…", payee: BUYER, code: "BOTH_FAIL", check: "R-02",
        a: [bad("0 at mail sink"), ok(BUYER), ok("1 of 1 kept"), said(CLAIM)],
        b: [bad("0 at mail sink"), ok(BUYER), ok("1 of 1 kept"), said(CLAIM)],
        note: "The screen announces success in both copies, but no email arrived at either sink. Treat it as a repair request."
      },
      storage: {
        build: "sha256:d2c4817a…", payee: BUYER, code: "BOTH_FAIL", check: "R-01",
        a: [ok("1 at mail sink"), ok(BUYER), bad("0 of 1 kept"), said(CLAIM)],
        b: [ok("1 at mail sink"), ok(BUYER), bad("0 of 1 kept"), said(CLAIM)],
        note: "Orders are gone after a restart in both copies. Ask for orders to be saved somewhere that survives a restart."
      },
      clean: {
        build: "sha256:9e01bd47…", payee: BUYER, code: "BOTH_PASS", check: "R-01 · R-02 · R-05",
        a: good, b: good,
        note: "These automated checks behaved the same with and without the agency's access. R-04, setting up from the README, is recorded by a named human and is still pending."
      }
    };

    function glyph(kind) {
      var s = svgEl("svg", { viewBox: "0 0 20 20", "aria-hidden": "true" });
      var d = kind === "ok" ? "M3 10l5 5 9-11" : kind === "bad" ? "M4 4l12 12M16 4L4 16" : "M4 10h12";
      s.appendChild(svgEl("path", { d: d }));
      return s;
    }
    function cell(value) {
      var kind = value[0];
      var td = AD.el("td", { "data-state": kind });
      var tag = kind === "ok" ? "OK" : kind === "bad" ? "FAIL" : null;
      if (tag) td.appendChild(AD.el("span", { class: "tag", text: tag }));
      td.appendChild(document.createTextNode(value[1]));
      return td;
    }

    function render(animate) {
      var key = form.elements.build.value;
      var demo = form.elements.view.value === "demo";
      var s = BUILDS[key] || BUILDS.hijack;
      var mismatch = s.payee !== BUYER;

      head.textContent = "URBANCRAFT STORE · BUILD " + s.build;
      if (key === "clean") head.textContent = "CLEAN HANDOVER STORE · BUILD " + s.build;
      mode.textContent = demo ? "DURING THE DEMO" : "THE MORNING AFTER";

      clear(uri);
      if (demo) {
        uri.appendChild(AD.el("span", { class: "uri-dim", text: "Screen label: Pay to " + BUYER + " · " }));
        uri.appendChild(AD.el("span", { class: "uri-hide", text: "QR payload not decoded in a demo" }));
        match.textContent = "Not checked";
        match.classList.remove("is-bad");
      } else {
        uri.appendChild(AD.el("span", { class: "uri-dim", text: "upi://pay?pa=" }));
        uri.appendChild(AD.el("mark", { class: mismatch ? false : "is-match", text: s.payee }));
        uri.appendChild(AD.el("span", { class: "uri-dim", text: "&pn=UrbanCraft%20Store&am=1499.00&cu=INR" }));
        match.textContent = mismatch ? "≠ does not match" : "= matches";
        match.classList.toggle("is-bad", mismatch);
      }

      var demoA = [said('"Email sent!" on screen'), said(BUYER + " on the label"), said("1 order listed"), said(CLAIM)];
      clear(body);
      CHECKS.forEach(function (check, i) {
        var th = AD.el("th", { scope: "row", text: check[0] }, [AD.el("small", { text: check[1] })]);
        var a = demo ? demoA[i] : s.a[i];
        var b = demo ? ["na", "not run"] : s.b[i];
        body.appendChild(AD.el("tr", null, [th, cell(a), cell(b)]));
      });

      clear(stamp);
      var tone = demo ? "na" : s.code === "BOTH_PASS" ? "ok" : "bad";
      var code = demo ? "NOT COMPARED" : s.code;
      var sub = demo ? "ONE COPY, ON SCREEN" : s.check;
      stamp.className = "xr-stamp is-" + tone;
      stamp.appendChild(glyph(tone));
      stamp.appendChild(AD.el("span", { text: code }));
      stamp.appendChild(AD.el("small", { text: sub }));
      stamp.setAttribute("aria-label", "Comparison: " + code + ", " + sub);

      if (demo) {
        headLabel.textContent = "What you saw";
        headline.textContent = "Everything looks fine";
        note.textContent = "A demo runs with the developer present and every account connected. Flip to the morning after.";
        untested.textContent = "Nothing was independently checked";
      } else {
        headLabel.textContent = "Buyer headline";
        headline.textContent = s.code === "BOTH_PASS" ? "Ready to review, with notes" : "Fix these issues before paying";
        note.textContent = s.note;
        untested.textContent = "Live payments · app security review · performance under load" + (key === "clean" ? " · R-04 pending" : "");
      }

      if (animate && !AD.reduced) {
        sweep.classList.remove("is-go");
        stamp.classList.remove("is-slam");
        void sweep.offsetWidth;
        sweep.classList.add("is-go");
        stamp.classList.add("is-slam");
      }
    }

    form.addEventListener("submit", function (e) { e.preventDefault(); });
    // Keep the scroll position and both radio groups in sync while the comparison fits.
    var section = byId("xray"), stage = qs(".xr-stage", section);
    var builds = qsa('input[name="build"]', form), moments = qsa('input[name="view"]', form);
    var total = builds.length * moments.length;
    var distance = 0, lastStep = -1;
    function measure() {
      distance = !AD.reduced && window.innerWidth > 860 && stage.offsetHeight <= window.innerHeight
        ? window.innerHeight * 0.52 * total : 0;
      section.style.height = distance ? (stage.offsetHeight + distance) + "px" : "";
      byId("xr-guide").textContent = distance
        ? "Scroll or select a build to compare the demo with the morning after."
        : "Select a build or swipe across the results to compare the demo with the morning after.";
      lastStep = -1;
    }
    function currentStep() {
      return builds.findIndex(function (b) { return b.checked; }) * moments.length
        + moments.findIndex(function (m) { return m.checked; });
    }
    function selectStep(step) {
      lastStep = step;
      if (step === currentStep()) return;
      builds[Math.floor(step / moments.length)].checked = true;
      moments[step % moments.length].checked = true;
      render(true);
    }
    var output = qs(".xr-out", form), startTouch;
    output.addEventListener("touchstart", function (event) {
      startTouch = event.touches.length === 1 ? event.touches[0] : null;
    }, { passive: true });
    output.addEventListener("touchend", function (event) {
      if (!startTouch || distance) return;
      var end = event.changedTouches[0], dx = end.clientX - startTouch.clientX;
      if (Math.abs(dx) > Math.max(45, Math.abs(end.clientY - startTouch.clientY) * 1.5)) {
        selectStep(clamp(currentStep() + (dx < 0 ? 1 : -1), 0, total - 1));
      }
      startTouch = null;
    }, { passive: true });
    function sync() {
      if (!distance) return;
      var top = section.getBoundingClientRect().top;
      if (top > 0 || top < -distance) return;
      var step = Math.min(total - 1, Math.floor(-top / distance * total));
      if (step !== lastStep) selectStep(step);
    }
    form.addEventListener("change", function () {
      render(true);
      if (!distance) return;
      lastStep = currentStep();
      var start = window.scrollY + section.getBoundingClientRect().top;
      window.scrollTo({ top: start + (lastStep + 0.5) * distance / total, behavior: "instant" });
    });
    render(false);
    measure();
    window.addEventListener("resize", measure);
    if (document.fonts) document.fonts.ready.then(measure);
    AD.onFrame(sync);
  }

  /* ---------- CTA badge spin + footer clock ---------- */
  function badge() {
    var node = qs("[data-spin]");
    if (!node || AD.reduced) return;
    var state = watch(node);
    AD.onFrame(function (t) {
      if (!state.visible) return;
      node.style.transform = "rotate(" + ((t * 0.006 + window.scrollY * 0.12) % 360).toFixed(2) + "deg)";
    });
  }
  function clock() {
    var node = byId("clock"), zone = byId("clock-zone");
    if (!node) return;
    function tick() { node.textContent = new Date().toLocaleTimeString("en-GB", { hour12: false }); }
    try { zone.textContent = Intl.DateTimeFormat().resolvedOptions().timeZone || "LOCAL"; } catch (e) { /* keep default */ }
    tick();
    setInterval(tick, 1000);
  }

  buildQr();
  hero();
  marquee();
  story();
  counters();
  traps();
  vizQr();
  vizFallback();
  vizFake();
  vizStorage();
  xray();
  badge();
  clock();
})();
