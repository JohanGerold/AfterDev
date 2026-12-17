/* ==========================================================================
   AfterDev · core.js — shared behaviour for every page.
   Exposes window.AD = { reduced, onFrame, splitLines, reveal, refreshReveals, el }
   Rules: never use innerHTML/outerHTML/insertAdjacentHTML/document.write.
   ========================================================================== */
(function () {
  "use strict";

  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var finePointer = window.matchMedia("(pointer: fine)").matches;

  /* ---- Safe element builder: AD.el("div", {class: "x", text: "hi"}, [children]) */
  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v == null || v === false) return;
        if (k === "text") node.textContent = String(v);
        else if (k === "class") node.className = v;
        else if (k === "style" && typeof v === "object") Object.keys(v).forEach(function (s) { node.style.setProperty(s, v[s]); });
        else if (k.slice(0, 2) === "on" && typeof v === "function") node.addEventListener(k.slice(2), v);
        else node.setAttribute(k, v === true ? "" : String(v));
      });
    }
    (children || []).forEach(function (c) {
      if (c == null || c === false) return;
      node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return node;
  }

  /* ---- Shared RAF loop */
  var frameFns = [];
  function onFrame(fn) { frameFns.push(fn); }
  function loop(t) { for (var i = 0; i < frameFns.length; i++) frameFns[i](t); requestAnimationFrame(loop); }
  requestAnimationFrame(loop);

  /* ---- Split [data-split] text into masked lines (by <br> or "|" markers kept in data-lines)
     Usage: <h1 data-split>Line one<br>Line two</h1>. Each line animates when parent gets .is-in */
  function splitLines(root) {
    (root || document).querySelectorAll("[data-split]:not([data-split-done])").forEach(function (h) {
      var groups = [[]];
      Array.prototype.slice.call(h.childNodes).forEach(function (n) {
        if (n.nodeName === "BR") groups.push([]);
        else groups[groups.length - 1].push(n);
      });
      while (h.firstChild) h.removeChild(h.firstChild);
      groups.forEach(function (nodes, i) {
        var inner = el("span", { class: "line-inner", style: { "--d": (i * 90 + (parseInt(h.dataset.delay || "0", 10))) + "ms" } });
        nodes.forEach(function (n) { inner.appendChild(n); });
        h.appendChild(el("span", { class: "line" }, [inner]));
      });
      h.setAttribute("data-split-done", "");
      if (!h.hasAttribute("data-reveal")) h.setAttribute("data-reveal-lines", "");
    });
  }

  /* ---- Reveal on scroll */
  var io = ("IntersectionObserver" in window) ? new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("is-in"); io.unobserve(e.target); } });
  }, { threshold: 0.12, rootMargin: "0px 0px -6% 0px" }) : null;

  function refreshReveals(root) {
    splitLines(root);
    (root || document).querySelectorAll("[data-reveal]:not(.is-in), [data-reveal-lines]:not(.is-in), [data-wipe]:not(.is-in)").forEach(function (n) {
      if (reduced || !io) n.classList.add("is-in"); else io.observe(n);
    });
  }

  /* ---- Nav hide-on-scroll-down */
  function initNav() {
    var nav = document.querySelector("[data-nav]");
    if (!nav) return;
    var lastY = window.scrollY;
    window.addEventListener("scroll", function () {
      var y = window.scrollY;
      nav.classList.toggle("is-hidden", y > lastY && y > 240);
      lastY = y;
    }, { passive: true });
  }

  /* ---- Nav tone: each nav item takes the colour of whatever sits behind it */
  function solidColour(node) {
    while (node && node.nodeType === 1) {
      var c = getComputedStyle(node).backgroundColor;
      var n = (c.match(/[\d.]+/g) || []).map(Number);
      if (c.indexOf("color(") === 0) n = [n[0] * 255, n[1] * 255, n[2] * 255, n[3]];
      if (n.length >= 3 && (n[3] === undefined || n[3] > 0.85)) return n;
      node = node.parentElement;
    }
    return [11, 11, 12];
  }
  function initNavTone() {
    var nav = document.querySelector("[data-nav]");
    if (!nav || !document.elementsFromPoint) return;
    var last = 0;
    onFrame(function (t) {
      if (t - last < 120 || nav.classList.contains("is-hidden")) return;
      last = t;
      Array.prototype.forEach.call(nav.children, function (item) {
        var r = item.getBoundingClientRect();
        if (!r.width) return;
        var under = document.elementsFromPoint(r.left + r.width / 2, r.top + r.height / 2)
          .filter(function (e) { return !nav.contains(e); })[0];
        var c = solidColour(under);
        var light = (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255 > 0.5;
        item.setAttribute("data-tone", "");
        item.style.setProperty("--bg", "rgb(" + Math.round(c[0]) + "," + Math.round(c[1]) + "," + Math.round(c[2]) + ")");
        item.style.setProperty("--fg", light ? "#0b0b0c" : "#efeadf");
        item.style.setProperty("--rule-strong", light ? "rgba(11,11,12,0.5)" : "rgba(239,234,223,0.45)");
      });
    });
  }

  /* ---- Crosshair cursor with lerp + labels via [data-cursor="Label"] */
  function initCursor() {
    if (!finePointer || reduced) return;
    var c = document.querySelector(".cursor");
    if (!c) return;
    document.documentElement.classList.add("has-cursor");
    var x = c.querySelector(".cursor-x"), ring = c.querySelector(".cursor-ring"), label = c.querySelector(".cursor-label");
    var mx = innerWidth / 2, my = innerHeight / 2, rx = mx, ry = my;
    window.addEventListener("pointermove", function (e) { mx = e.clientX; my = e.clientY; }, { passive: true });
    onFrame(function () {
      rx += (mx - rx) * 0.18; ry += (my - ry) * 0.18;
      x.style.transform = "translate3d(" + mx + "px," + my + "px,0)";
      ring.style.transform = "translate3d(" + rx + "px," + ry + "px,0)";
    });
    document.addEventListener("pointerover", function (e) {
      var t = e.target.closest("a, button, [data-cursor], input, select, textarea, label");
      c.classList.toggle("is-hover", !!t);
      var lab = t && t.getAttribute("data-cursor");
      c.classList.toggle("is-label", !!lab);
      if (label) label.textContent = lab || "";
    });
    document.addEventListener("pointerleave", function () { c.style.opacity = "0"; });
    document.addEventListener("pointerenter", function () { c.style.opacity = "1"; });
  }

  /* ---- Magnetic elements [data-magnetic] */
  function initMagnetic() {
    if (!finePointer || reduced) return;
    document.querySelectorAll("[data-magnetic]").forEach(function (m) {
      var strength = parseFloat(m.dataset.magnetic) || 0.3;
      m.addEventListener("pointermove", function (e) {
        var r = m.getBoundingClientRect();
        m.style.transform = "translate(" + ((e.clientX - r.left - r.width / 2) * strength) + "px," + ((e.clientY - r.top - r.height / 2) * strength) + "px)";
      });
      m.addEventListener("pointerleave", function () { m.style.transform = ""; });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    refreshReveals(document);
    initNav();
    initNavTone();
    initCursor();
    initMagnetic();
  });

  window.AD = { reduced: reduced, finePointer: finePointer, el: el, onFrame: onFrame, splitLines: splitLines, refreshReveals: refreshReveals };
})();
