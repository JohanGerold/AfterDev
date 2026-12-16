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

  const nodes = all(".orbit button");
  const videos = all(".layer-vid");
  const track = $("#checks");
  const sticky = $(".checks-sticky");
  const arc = $("#orbit-arc");
  const explainTitle = $("#explain-title");
  const explainText = $("#explain");
  const ringLen = 308;
  let activeLayer = -1;
  let clickLockUntil = 0;

  function illuminate(index, syncArc = true) {
    if (index < 0 || index >= nodes.length) return;
    if (index === activeLayer) return;
    activeLayer = index;
    nodes.forEach((node, i) => {
      node.setAttribute("aria-pressed", String(i === index));
    });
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
    explainTitle.textContent = nodes[index].dataset.title || "";
    explainText.textContent = nodes[index].dataset.note || "";
    if (syncArc && arc) {
      const frac = index === 0 ? 0.02 : index / nodes.length;
      arc.style.strokeDashoffset = String(ringLen * (1 - frac));
    }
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

  // Scroll-driven hero card fan expansion + clockwise orbital layer progression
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
      if (arc) {
        const sweep = Math.min(1, Math.max(0.02, p));
        arc.style.strokeDashoffset = String(ringLen * (1 - sweep));
      }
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

  const stories = all(".stories article");
  const controls = all(".controls button");
  let current = 0;
  function select(index) {
    current = (index + stories.length) % stories.length;
    stories.forEach((card, i) => {
      card.dataset.place = (i - current + stories.length) % stories.length;
      card.setAttribute("aria-hidden", String(i !== current));
      controls[i + 1].setAttribute("aria-pressed", String(i === current));
    });
  }
  $(".stories").addEventListener("click", () => select(current + 1));
  controls.forEach((button, i) => button.addEventListener("click", () => {
    if (i === 0) select(current - 1);
    else if (i === controls.length - 1) select(current + 1);
    else select(i - 1);
  }));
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
    guidance: "We couldn’t reach the test website. Ask your developer to check the link and restore access. None of these checks has passed. Try again before you decide whether to pay.",
    message: "Hi, we couldn’t reach the test website. Could you please confirm the link and restore access so we can repeat the handover checks? Thank you!"
  }
};

function finding([label, state]) {
  const ns = "http://www.w3.org/2000/svg";
  const row = document.createElement("li");
  const icon = document.createElementNS(ns, "svg");
  const symbol = document.createElementNS(ns, "use");
  const status = document.createElement("span");
  symbol.setAttribute("href", "#" + state);
  icon.setAttribute("aria-hidden", "true");
  icon.append(symbol);
  row.className = state;
  status.textContent = { passed: "Passed", failed: "Failed", pending: "Not checked" }[state];
  row.append(icon, label, status);
  return row;
}

async function copyText(text, button, fallback) {
  const feedback = button.closest(".sheet").querySelector(".feedback");
  try {
    await navigator.clipboard.writeText(text);
    feedback.textContent = "Copied. Ready to paste.";
  } catch {
    fallback.value = text;
    fallback.hidden = false;
    fallback.focus();
    fallback.select();
    feedback.textContent = "Copy the selected text using your device’s Copy command.";
  }
}

function walkthrough() {
  const steps = all(".steps li");
  const screens = all("main section");
  const form = $("form");
  const note = $("#copy-note");
  const fallback = $("textarea");
  const address = $("#address");
  let message;
  function show(screen, step) {
    screens.forEach(section => { section.hidden = section !== screen; });
    steps.forEach((item, i) => {
      if (i + 1 === step) item.setAttribute("aria-current", "step");
      else item.removeAttribute("aria-current");
    });
    window.scrollTo({ top: 0, behavior: "instant" });
    screen.querySelector("h1").focus({ preventScroll: true });
  }
  function verdict(key) {
    const data = previews[key];
    const line = document.createElement("span");
    line.textContent = data.title[1];
    $("#result h1").replaceChildren(data.title[0] + " ", line);
    $(".findings").replaceChildren(...data.rows.map(finding));
    $(".guidance p").textContent = data.guidance;
    message = data.message;
    note.hidden = !message;
    fallback.hidden = true;
    $("#result .feedback").textContent = "";
    $(".reports").open = false;
    all("[data-result]").forEach(tab => {
      tab.setAttribute("aria-pressed", String(tab.dataset.result === key));
    });
  }
  function run(key) {
    const rows = all(".checklist li");
    rows.forEach(row => row.classList.remove("done"));
    show($("#progress"), 2);
    rows.forEach((row, i) => {
      setTimeout(() => row.classList.add("done"), 160 + i * 420);
    });
    setTimeout(() => {
      verdict(key);
      show($("#result"), 3);
    }, 2200);
  }

  form.addEventListener("submit", event => {
    event.preventDefault();
    // The fragment carries only an anonymous checklist reference.
    const token = Array.from(crypto.getRandomValues(new Uint8Array(16)),
      byte => byte.toString(16).padStart(2, "0")).join("");
    const url = new URL("check.html", location.href);
    url.hash = "handover=" + token;
    address.value = url.href;
    $(".local-warning").hidden = url.protocol !== "file:" &&
      !["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);
    $("#project").textContent = $("#business").value.trim();
    $("#share .feedback").textContent = "";
    show($("#share"), 1);
  });
  address.addEventListener("click", () => address.select());
  $("#copy-link").addEventListener("click", event => copyText(address.value, event.currentTarget, address));
  note.addEventListener("click", () => copyText(message, note, fallback));
  all("[data-demo]").forEach(button => button.addEventListener("click", () => run(button.dataset.demo)));
  all("[data-result]").forEach(tab => tab.addEventListener("click", () => verdict(tab.dataset.result)));
  all("[data-back]").forEach(button => button.addEventListener("click", () => {
    show($("#intake"), 1);
    if (location.search) {
      try { history.replaceState(null, "", "check.html"); }
      catch { location.replace("check.html"); }
    }
  }));

  const demo = new URLSearchParams(location.search).get("demo");
  const ref = /^#handover=([a-f0-9]{32})$/.exec(location.hash);
  if (ref) {
    $("#reference").textContent = "Handover reference " + ref[1].slice(0, 8).toUpperCase();
    show($("#developer"), 1);
  } else if (demo === "issues" || demo === "clean") run(demo);
}

if ($("#intake")) walkthrough();
else landing();
