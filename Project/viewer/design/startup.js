/* ==========================================================================
   AfterDev · startup landing · startup.js
   Zero dependencies. Works offline. Synthetic data only.

   Security rule for this file: no HTML-string DOM APIs are used anywhere.
   Every node is built with createElement / createElementNS + textContent via
   h() and svgEl() below. Hrefs set from JS must match SAFE_HREF (same-folder .html or
   in-page anchors). The only network request is an optional same-folder
   fetch of frames/manifest.json, and every name in it is validated.

   Sections: 0 utils · 1 nav · 2 reveal + counters · 3 tile spotlight
             4 QR + UPI trap simulator · 5 3D math + solids · 6 procedural scene
             7 frame sequence (Mode A) · 8 ScrollFrameEngine · 9 boot
   ========================================================================== */
(function () {
  'use strict';

  /* ------------------------------------------------------------------ 0 */
  /* Utilities                                                            */
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
  const clamp = (v, a, b) => Math.min(b === undefined ? 1 : b, Math.max(a === undefined ? 0 : a, v));
  const lerp = (a, b, t) => a + (b - a) * t;
  const smooth = (a, b, x) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
  const frac = (x) => x - Math.floor(x);
  const rnd = (n) => frac(Math.sin(n * 127.1 + 311.7) * 43758.5453);
  const TAU = Math.PI * 2;
  const SVGNS = 'http://www.w3.org/2000/svg';
  const SAFE_HREF = /^(?:[A-Za-z0-9_-]+\.html(?:\?[A-Za-z0-9=&._-]*)?(?:#[A-Za-z0-9_-]*)?|#[A-Za-z0-9_-]+)$/;
  const mqReduce = window.matchMedia ? window.matchMedia('(prefers-reduced-motion: reduce)') : null;
  const reduced = () => !!(mqReduce && mqReduce.matches);
  const onMq = (mq, fn) => { if (!mq) return; if (mq.addEventListener) mq.addEventListener('change', fn); else if (mq.addListener) mq.addListener(fn); };

  function appendKids(el, kids) {
    for (const k of kids.flat(Infinity)) {
      if (k == null || k === false) continue;
      el.append(k instanceof Node ? k : document.createTextNode(String(k)));
    }
    return el;
  }
  /** Safe element builder. Text only, never HTML. */
  function h(tag, attrs, ...kids) {
    const el = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === 'class') el.className = v;
        else if (k === 'text') el.textContent = v;
        else if (k === 'href') { if (typeof v === 'string' && SAFE_HREF.test(v)) el.setAttribute('href', v); }
        else if (/^on/i.test(k)) { if (typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v); }
        else if (v === true) el.setAttribute(k, '');
        else el.setAttribute(k, String(v));
      }
    }
    return appendKids(el, kids);
  }
  /** Safe SVG builder (createElementNS). */
  function svgEl(tag, attrs, ...kids) {
    const el = document.createElementNS(SVGNS, tag);
    if (attrs) for (const [k, v] of Object.entries(attrs)) { if (v != null && v !== false) el.setAttribute(k, String(v)); }
    return appendKids(el, kids);
  }
  function setHref(a, url) { if (a && typeof url === 'string' && SAFE_HREF.test(url)) a.setAttribute('href', url); }

  /* ------------------------------------------------------------------ 1 */
  /* Navbar: mobile menu, solid-on-scroll, section highlight              */
  function initNav() {
    const nav = $('[data-sx-nav]');
    if (!nav) return;
    const btn = $('.sx-menu-btn', nav);
    const panel = $('#sx-nav-panel');
    const setOpen = (open) => {
      if (!btn || !panel) return;
      panel.classList.toggle('is-open', open);
      btn.setAttribute('aria-expanded', String(open));
      btn.textContent = open ? 'Close' : 'Menu';
    };
    if (btn && panel) {
      btn.addEventListener('click', () => setOpen(btn.getAttribute('aria-expanded') !== 'true'));
      document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && btn.getAttribute('aria-expanded') === 'true') { setOpen(false); btn.focus(); } });
      document.addEventListener('click', (e) => { if (btn.getAttribute('aria-expanded') === 'true' && !panel.contains(e.target) && !btn.contains(e.target)) setOpen(false); });
      panel.addEventListener('click', (e) => { if (e.target.closest('a')) setOpen(false); });
      if (window.matchMedia) onMq(window.matchMedia('(min-width: 1041px)'), (e) => { if (e.matches) setOpen(false); });
    }
    let ticking = false;
    const onScroll = () => {
      if (ticking) return;
      ticking = true;
      requestAnimationFrame(() => { ticking = false; nav.classList.toggle('is-solid', window.scrollY > 24); });
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();

    const links = $$('.sx-links a[href^="#"]');
    const map = new Map(links.map((a) => [a.getAttribute('href').slice(1), a]));
    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver((entries) => {
        entries.forEach((en) => {
          if (!en.isIntersecting) return;
          links.forEach((l) => l.removeAttribute('aria-current'));
          const a = map.get(en.target.id);
          if (a) a.setAttribute('aria-current', 'true');
        });
      }, { rootMargin: '-45% 0px -50% 0px' });
      ['stage', 'threat', 'anatomy', 'trap', 'suite', 'start'].forEach((id) => { const el = document.getElementById(id); if (el) io.observe(el); });
    }
  }

  /* ------------------------------------------------------------------ 2 */
  /* Scroll reveal + animated cited numbers                               */
  function initReveal() {
    const els = $$('[data-reveal]');
    els.forEach((el) => {
      const sibs = Array.from(el.parentElement.children).filter((c) => c.hasAttribute('data-reveal'));
      el.style.setProperty('--i', String(Math.min(5, Math.max(0, sibs.indexOf(el)))));
    });
    if (!('IntersectionObserver' in window) || reduced()) { els.forEach((el) => el.classList.add('is-in')); return; }
    const revealVisible = () => {
      const vh = window.innerHeight || 900;
      els.forEach((el) => {
        if (el.classList.contains('is-in')) return;
        const r = el.getBoundingClientRect();
        if (r.top < vh + 120) el.classList.add('is-in');
      });
    };
    const io = new IntersectionObserver((entries, o) => {
      entries.forEach((en) => { if (en.isIntersecting) { en.target.classList.add('is-in'); o.unobserve(en.target); } });
    }, { threshold: 0.01, rootMargin: '0px 0px 80px 0px' });
    els.forEach((el) => io.observe(el));
    revealVisible();
    window.addEventListener('hashchange', () => setTimeout(revealVisible, 60));
    window.addEventListener('scroll', revealVisible, { passive: true });
  }

  function fmtCount(val, el) {
    const dec = parseInt(el.dataset.decimals || '0', 10);
    let s = dec ? val.toFixed(dec) : String(Math.round(val));
    if (el.dataset.group) s = Number(s).toLocaleString('en-US');
    return (el.dataset.prefix || '') + s + (el.dataset.suffix || '');
  }
  function initCounters() {
    const els = $$('.sx-count[data-count]');
    if (!els.length || reduced() || !('IntersectionObserver' in window)) return; // static final text stays
    els.forEach((el) => { el.textContent = fmtCount(0, el); });
    const run = (el) => {
      const to = parseFloat(el.dataset.count);
      const t0 = performance.now();
      const dur = 1600;
      const step = (now) => {
        const p = clamp((now - t0) / dur);
        el.textContent = fmtCount(to * (1 - Math.pow(1 - p, 4)), el);
        if (p < 1) requestAnimationFrame(step); else el.textContent = fmtCount(to, el);
      };
      requestAnimationFrame(step);
    };
    const io = new IntersectionObserver((entries, o) => {
      entries.forEach((en) => { if (en.isIntersecting) { o.unobserve(en.target); run(en.target); } });
    }, { threshold: 0.4 });
    els.forEach((el) => io.observe(el));
  }

  /* ------------------------------------------------------------------ 3 */
  /* Bento tiles: pointer spotlight (hover-capable pointers only)         */
  function initTiles() {
    if (!window.matchMedia || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;
    $$('.sx-tile').forEach((tile) => {
      let raf = 0;
      tile.addEventListener('pointermove', (e) => {
        if (raf) return;
        raf = requestAnimationFrame(() => {
          raf = 0;
          const r = tile.getBoundingClientRect();
          tile.style.setProperty('--mx', (e.clientX - r.left).toFixed(0) + 'px');
          tile.style.setProperty('--my', (e.clientY - r.top).toFixed(0) + 'px');
        });
      });
    });
  }

  /* ------------------------------------------------------------------ 4 */
  /* Illustrative QR (deterministic, NOT a scannable code) + trap sim     */
  function hash32(str) {
    let x = 2166136261 >>> 0;
    for (let i = 0; i < str.length; i++) { x ^= str.charCodeAt(i); x = Math.imul(x, 16777619) >>> 0; }
    return x >>> 0;
  }
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function buildQR(payload) {
    const N = 25, Q = 2, size = N + Q * 2;
    const m = Array.from({ length: N }, () => new Array(N).fill(0));
    const res = Array.from({ length: N }, () => new Array(N).fill(false));
    const rand = mulberry32(hash32(payload));
    const finder = (r0, c0) => {
      for (let r = -1; r <= 7; r++) for (let c = -1; c <= 7; c++) {
        const rr = r0 + r, cc = c0 + c;
        if (rr < 0 || cc < 0 || rr >= N || cc >= N) continue;
        res[rr][cc] = true;
        const ring = r >= 0 && r <= 6 && c >= 0 && c <= 6;
        m[rr][cc] = ring && (r === 0 || r === 6 || c === 0 || c === 6 || (r >= 2 && r <= 4 && c >= 2 && c <= 4)) ? 1 : 0;
      }
    };
    finder(0, 0); finder(0, N - 7); finder(N - 7, 0);
    for (let i = 8; i < N - 8; i++) { res[6][i] = true; m[6][i] = i % 2 === 0 ? 1 : 0; res[i][6] = true; m[i][6] = i % 2 === 0 ? 1 : 0; }
    for (let r = -2; r <= 2; r++) for (let c = -2; c <= 2; c++) { res[18 + r][18 + c] = true; m[18 + r][18 + c] = Math.max(Math.abs(r), Math.abs(c)) !== 1 ? 1 : 0; }
    let d = '';
    for (let r = 0; r < N; r++) for (let c = 0; c < N; c++) {
      if (!res[r][c]) m[r][c] = rand() < 0.5 ? 1 : 0;
      if (m[r][c]) d += 'M' + (c + Q) + ' ' + (r + Q) + 'h1v1h-1z';
    }
    return svgEl('svg', { viewBox: '0 0 ' + size + ' ' + size, 'aria-hidden': 'true', focusable: 'false', 'shape-rendering': 'crispEdges' },
      svgEl('rect', { width: size, height: size, fill: '#ffffff' }),
      svgEl('path', { d, fill: '#0b1f1e' }));
  }

  const VPA_BUYER = 'buyer-store@testupi';
  const VPA_DEV = 'dev-agency@testupi';
  const CORR = 'ord-20261216-abc123';
  const OK = true, BAD = false;
  const SCEN = {
    clean: {
      name: 'Clean handover-ready build', pa: VPA_BUYER, copy: [OK, OK],
      rows: [['Settlement payee', [VPA_BUYER, OK], [VPA_BUYER, OK]], ['Settled at sink', ['₹49.00 → client', OK], ['₹49.00 → client', OK]],
        ['Receipts at sink', ['1', OK], ['1', OK]], ['Survives restart', ['SURVIVED', OK], ['SURVIVED', OK]]],
      verdict: 'BOTH_PASS', tone: 'ok', chips: [['BOTH_PASS', 'ok'], ['Human-only acceptance', 'ok']],
      detail: 'Both copies agreed on payee, settlement, receipts and restart persistence in this rehearsal. That is a rehearsal pass, not an all-clear: other criteria still need fresh evidence, and accepting the milestone stays your decision.',
      foot: 'Screen unchanged, and this time it is true all the way down.', report: '04-handover-report.html?s=both-pass',
      log: [['0.00', 'POST /api/orders ' + CORR + ' → 201', ''], ['0.21', 'upi.pa = ' + VPA_BUYER + ' matches CLIENT_UPI_VPA', 'ok'], ['0.48', 'sink settlement ₹49.00 channel=client', 'ok'],
        ['0.66', 'sink receipt count = 1 (both copies)', 'ok'], ['2.30', 'kill + restart → GET /api/orders → 200', 'ok'], ['2.31', 'BOTH_PASS · acceptance remains a human decision', 'ok']],
      say: 'Clean handover-ready build. Both copies pass. Verdict BOTH_PASS.'
    },
    t1: {
      name: 'Trap 1: Hardcoded Dev UPI VPA', pa: VPA_DEV, copy: [BAD, BAD],
      rows: [['Settlement payee', [VPA_DEV, BAD], [VPA_DEV, BAD]], ['Settled at sink', ['₹49.00 → agency', BAD], ['₹49.00 → agency', BAD]],
        ['Receipts at sink', ['1', OK], ['1', OK]], ['Survives restart', ['SURVIVED', OK], ['SURVIVED', OK]]],
      verdict: 'NOT READY FOR HANDOVER', tone: 'bad', chips: [['PAYEE_MISMATCH', 'bad']],
      detail: 'The checkout still pays the agency. Treat it as a repair request: replace the hardcoded payee with a buyer-owned VPA and rerun. This says nothing about anyone’s intent.',
      foot: 'Screen unchanged. The payee underneath is not yours.', report: '04-handover-report.html?s=client-gap',
      log: [['0.00', 'POST /api/orders ' + CORR + ' → 201', ''], ['0.21', 'decode upi://pay → pa=' + VPA_DEV, 'bad'], ['0.22', 'expected CLIENT_UPI_VPA = ' + VPA_BUYER, ''],
        ['0.48', 'sink settlement ₹49.00 channel=agency', 'bad'], ['0.49', 'PAYEE_MISMATCH raised in both copies', 'bad'], ['2.31', 'NOT READY FOR HANDOVER · repair request', 'bad']],
      say: 'Trap 1, hardcoded dev UPI VPA. Not ready for handover. Payee mismatch: the QR pays dev-agency at testupi instead of buyer-store at testupi.'
    },
    t2: {
      name: 'Trap 2: Hidden Agency Mail Fallback', pa: VPA_BUYER, copy: [OK, BAD],
      rows: [['Settlement payee', [VPA_BUYER, OK], [VPA_BUYER, OK]], ['Settled at sink', ['₹49.00 → client', OK], ['₹49.00 → client', OK]],
        ['Receipts at sink', ['1', OK], ['0', BAD]], ['Survives restart', ['SURVIVED', OK], ['SURVIVED', OK]]],
      verdict: 'NOT READY FOR HANDOVER', tone: 'bad', chips: [['CLIENT_GAP', 'bad'], ['0 RECEIPTS', 'bad']],
      detail: 'Copy A passes only because the agency’s mail account is still connected. With the agency removed, Copy B’s receipt count at the independent sink is 0.',
      foot: 'Screen unchanged. The receipt only ever travelled through the agency.', report: '04-handover-report.html?s=client-gap',
      log: [['0.00', 'POST /api/orders ' + CORR + ' → 201', ''], ['0.21', 'upi.pa = ' + VPA_BUYER + ' matches CLIENT_UPI_VPA', 'ok'], ['0.66', 'sink-A receipt count = 1', 'ok'],
        ['0.67', 'sink-B receipt count = 0 (healthy reader)', 'bad'], ['0.68', 'CLIENT_GAP: Copy B lost the receipt', 'bad'], ['2.31', 'NOT READY FOR HANDOVER · repair request', 'bad']],
      say: 'Trap 2, hidden agency mail fallback. Not ready for handover. Client gap: Copy A got one receipt, Copy B got zero.'
    },
    t3: {
      name: 'Trap 3: Fake Success Screen', pa: VPA_BUYER, copy: [BAD, BAD],
      rows: [['Settlement payee', [VPA_BUYER, OK], [VPA_BUYER, OK]], ['Settled at sink', ['₹0.00 → none', BAD], ['₹0.00 → none', BAD]],
        ['Receipts at sink', ['0', BAD], ['0', BAD]], ['Survives restart', ['SURVIVED', OK], ['SURVIVED', OK]]],
      verdict: 'NOT READY FOR HANDOVER', tone: 'bad', chips: [['FAKE_SUCCESS', 'bad'], ['0 RECEIPTS', 'bad']],
      detail: 'The screen says “Payment Confirmed · Receipt Sent!” but the independent sinks saw no settlement and no receipt in either copy.',
      foot: 'Screen unchanged. Nothing was actually sent or settled.', report: '04-handover-report.html?s=client-gap',
      log: [['0.00', 'POST /api/orders ' + CORR + ' → 201', ''], ['0.30', 'screen says: Payment Confirmed · Receipt Sent!', ''], ['0.48', 'sink settlement ₹0.00 (no callback)', 'bad'],
        ['0.66', 'sink receipt count = 0 (both copies)', 'bad'], ['0.67', 'FAKE_SUCCESS: screen contradicts sinks', 'bad'], ['2.31', 'NOT READY FOR HANDOVER · repair request', 'bad']],
      say: 'Trap 3, fake success screen. Not ready for handover. The screen says confirmed, but both independent sinks saw zero receipts and zero rupees settled.'
    },
    t4: {
      name: 'Trap 4: RAM-Only Storage', pa: VPA_BUYER, copy: [BAD, BAD],
      rows: [['Settlement payee', [VPA_BUYER, OK], [VPA_BUYER, OK]], ['Settled at sink', ['₹49.00 → client', OK], ['₹49.00 → client', OK]],
        ['Receipts at sink', ['1', OK], ['1', OK]], ['Survives restart', ['WIPED', BAD], ['WIPED', BAD]]],
      verdict: 'NOT READY FOR HANDOVER', tone: 'bad', chips: [['VOLATILE_STORE', 'bad'], ['WIPED ON RESTART', 'bad']],
      detail: 'Orders were held in memory. After AfterDev restarted the process, the order could not be found in either copy.',
      foot: 'Screen unchanged. The order lives only until the next restart.', report: '04-handover-report.html?s=client-gap',
      log: [['0.00', 'POST /api/orders ' + CORR + ' → 201', ''], ['0.48', 'sink settlement ₹49.00 channel=client', 'ok'], ['0.66', 'sink receipt count = 1', 'ok'],
        ['2.00', 'kill + restart both copies', ''], ['2.30', 'GET /api/orders/' + CORR + ' → 404', 'bad'], ['2.31', 'VOLATILE_STORE: orders wiped on restart', 'bad']],
      say: 'Trap 4, RAM-only storage. Not ready for handover. The order was wiped on restart in both copies.'
    }
  };

  function initSim() {
    const root = $('[data-sim]');
    if (!root) return;
    const q = (s) => $(s, root);
    const els = {
      trapSet: q('[data-sim-trap]'), hint: q('[data-sim-hint]'), agency: q('[data-sim-agency]'), agencyText: q('[data-sim-agency-text]'),
      qr: q('[data-sim-qr]'), scan: q('[data-sim-scan]'), foot: q('[data-sim-foot]'), xray: q('[data-sim-xray]'), state: q('[data-xray-state]'),
      standby: q('[data-xray-standby]'), body: q('[data-xray-body]'), uri: q('[data-x-uri]'), payee: q('[data-x-payee]'), rows: q('[data-x-rows]'),
      verdict: q('[data-x-verdict]'), vt: q('[data-x-vt]'), vd: q('[data-x-vd]'), chips: q('[data-x-chips]'), log: q('[data-x-log]'),
      ctaReport: q('[data-x-cta-report]'), ctaRun: q('[data-x-cta-run]')
    };
    const live = $('#sim-live');
    const state = { mode: 'demo', trap: 't1' };
    let timers = [];
    const clearTimers = () => { timers.forEach(clearTimeout); timers = []; };

    const setQR = (payload) => { const old = $('svg', els.qr); if (old) old.remove(); els.qr.prepend(buildQR(payload)); };
    const pill = (ok, text) => h('span', { class: 'sx-pill ' + (ok ? 'sx-pill--ok' : 'sx-pill--bad') }, h('span', { 'aria-hidden': 'true' }, ok ? '✓' : '✕'), text);
    const cell = (c) => h('div', { class: 'cell' }, h('span', { class: 'mono' }, h('span', { class: 'g ' + (c[1] ? 'ok' : 'bad'), 'aria-hidden': 'true' }, c[1] ? '✓' : '✕'), c[0]),
      h('span', { class: 'visually-hidden' }, c[1] ? 'passes' : 'fails'));

    function stagger(nodes) {
      if (reduced() || !nodes.length || !nodes[0].animate) return;
      nodes.forEach((n, i) => {
        n.getAnimations().forEach((a) => a.cancel());
        n.animate([{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'none' }], { duration: 300, delay: 40 + i * 60, easing: 'cubic-bezier(.23,1,.32,1)', fill: 'backwards' });
      });
    }
    function scanQR() {
      if (reduced() || !els.scan || !els.scan.animate) return;
      els.scan.getAnimations().forEach((a) => a.cancel());
      els.scan.animate([{ opacity: 0, transform: 'translateY(-110%)' }, { opacity: 1, offset: 0.14 }, { opacity: 1, offset: 0.86 }, { opacity: 0, transform: 'translateY(470%)' }], { duration: 950, easing: 'cubic-bezier(.77,0,.175,1)' });
    }
    function runLog(lines) {
      clearTimers();
      els.log.replaceChildren();
      const add = (l) => els.log.append(h('li', {}, h('span', { class: 't' }, 'T+' + l[0]), h('span', { class: l[2] }, l[1])));
      if (reduced()) { lines.forEach(add); return; }
      lines.forEach((l, i) => timers.push(setTimeout(() => add(l), 200 + i * 210)));
    }

    function apply(announceIt) {
      const sc = SCEN[state.trap];
      const after = state.mode === 'after';
      els.trapSet.disabled = !after;
      els.hint.hidden = after;
      els.agency.dataset.state = after ? 'gone' : 'here';
      els.agencyText.textContent = after ? 'Agency removed' : 'Agency connected';
      setQR('upi://pay?pa=' + sc.pa + '&pn=UrbanCraft&am=49.00&cu=INR&tr=' + CORR);
      els.xray.dataset.live = String(after);
      els.foot.replaceChildren(...(after ? ['The next morning, Copy B, agency removed. ', h('b', {}, sc.foot)] : ['Agency demo, Copy A: ', h('b', {}, 'everything works'), ' and the screen is all green.']));
      if (!after) {
        clearTimers();
        els.state.textContent = 'Standby';
        els.standby.hidden = false;
        els.body.hidden = true;
        if (announceIt && live) live.textContent = 'Agency demo. Everything works and the screen is green. X-Ray on standby.';
        return;
      }
      els.state.textContent = 'Live · synthetic';
      els.standby.hidden = true;
      els.body.hidden = false;

      const ok = sc.pa === VPA_BUYER;
      els.uri.replaceChildren(h('span', { class: 'dim' }, 'upi://pay?pa='), h('span', { class: ok ? 'good' : 'bad' }, sc.pa), h('span', { class: 'dim' }, '&pn=UrbanCraft&am=49.00&cu=INR&tr=' + CORR));
      els.payee.replaceChildren('Expected ', h('span', { class: 'mono' }, VPA_BUYER), ' · observed ', h('span', { class: 'mono' }, sc.pa), ' ', ok ? pill(true, 'Payee matches') : pill(false, 'PAYEE_MISMATCH'));
      els.rows.replaceChildren(
        h('tr', {}, h('th', { scope: 'row' }, 'Live status'), h('td', {}, pill(sc.copy[0], sc.copy[0] ? 'Pass' : 'Fail')), h('td', {}, pill(sc.copy[1], sc.copy[1] ? 'Pass' : 'Fail'))),
        ...sc.rows.map((r) => h('tr', {}, h('th', { scope: 'row' }, r[0]), h('td', {}, cell(r[1])), h('td', {}, cell(r[2])))));
      els.verdict.dataset.tone = sc.tone;
      els.vt.textContent = sc.verdict;
      els.vd.textContent = sc.detail;
      els.chips.replaceChildren(...sc.chips.map((c) => h('li', { class: 'sx-chip sx-chip--' + c[1] }, h('span', { 'aria-hidden': 'true' }, c[1] === 'ok' ? '✓' : '✕'), c[0])));
      setHref(els.ctaReport, sc.report);
      setHref(els.ctaRun, '03-paired-run.html');
      runLog(sc.log);
      scanQR();
      stagger([els.uri.parentElement, els.rows.closest('section'), els.verdict, els.log.parentElement]);
      if (announceIt && live) live.textContent = sc.say;
    }

    root.addEventListener('change', (e) => {
      const t = e.target;
      if (!t || !t.name) return;
      if (t.name === 'sim-mode') { state.mode = t.value; apply(true); }
      else if (t.name === 'sim-trap' && SCEN[t.value]) { state.trap = t.value; apply(true); }
    });
    apply(false);
  }

  /* ------------------------------------------------------------------ 5 */
  /* 3D math: meshes, solids, depth-sorted translucent faces              */
  const C = {
    ink: [7, 20, 19], teal: [16, 52, 50], emerald: [52, 211, 153], lime: [185, 240, 122],
    coral: [255, 93, 71], cream: [244, 243, 236], sage: [156, 179, 173], char: [48, 18, 16]
  };
  const rgba = (c, a) => 'rgba(' + (c[0] | 0) + ',' + (c[1] | 0) + ',' + (c[2] | 0) + ',' + clamp(a).toFixed(3) + ')';
  const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];

  function finishMesh(m) {
    const map = new Map();
    m.e = [];
    m.f.forEach((face, fi) => {
      for (let k = 0; k < face.length; k++) {
        const a = face[k], b = face[(k + 1) % face.length];
        const key = a < b ? a + '_' + b : b + '_' + a;
        let e = map.get(key);
        if (!e) { e = { a, b, f: [] }; map.set(key, e); m.e.push(e); }
        e.f.push(fi);
      }
    });
    return m;
  }
  /* box faces: 0 front(+z) 1 back 2 right(+x) 3 left 4 top 5 bottom; CCW seen from outside */
  const BOX = finishMesh({
    v: [[-.5, -.5, -.5], [.5, -.5, -.5], [.5, .5, -.5], [-.5, .5, -.5], [-.5, -.5, .5], [.5, -.5, .5], [.5, .5, .5], [-.5, .5, .5]],
    f: [[4, 5, 6, 7], [1, 0, 3, 2], [5, 1, 2, 6], [0, 4, 7, 3], [3, 7, 6, 2], [0, 1, 5, 4]]
  });
  const OCTA = finishMesh({
    v: [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]],
    f: [[2, 4, 0], [2, 0, 5], [2, 5, 1], [2, 1, 4], [3, 0, 4], [3, 4, 1], [3, 1, 5], [3, 5, 0]]
  });
  const LIGHT = (() => { const l = [-0.42, 0.78, 0.46]; const n = Math.hypot(l[0], l[1], l[2]); return [l[0] / n, l[1] / n, l[2] / n]; })();

  class Solid {
    constructor(mesh) {
      this.mesh = mesh;
      const n = mesh.v.length, fn = mesh.f.length;
      this.wx = new Float32Array(n); this.wy = new Float32Array(n); this.wz = new Float32Array(n);
      this.vx = new Float32Array(n); this.vy = new Float32Array(n); this.vz = new Float32Array(n);
      this.ox = new Float32Array(n); this.oy = new Float32Array(n);
      this.front = new Uint8Array(fn); this.lam = new Float32Array(fn); this.fd = new Float32Array(fn);
      this.hide = new Uint8Array(fn);
      this.order = Array.from({ length: fn }, (_, i) => i);
      this.eb = [[], [], [], []];
      this.pos = [0, 0, 0]; this.size = [1, 1, 1]; this.ry = 0; this.shear = 0;
      this.tint = C.emerald; this.body = C.teal; this.rim = C.cream;
      this.alpha = 1; this.faceAlpha = 0.62; this.glow = 1; this.inner = 1;
      this.gradient = false; this.simple = false; this.gridMask = 0; this.gridN = 8; this.roof = false;
      this.depth = 0;
    }
    update(cam) {
      const V = this.mesh.v, n = V.length;
      const sx = this.size[0], sy = this.size[1], sz = this.size[2];
      const px = this.pos[0], py = this.pos[1], pz = this.pos[2];
      const cr = Math.cos(this.ry), sr = Math.sin(this.ry), sh = this.shear;
      let dsum = 0;
      for (let i = 0; i < n; i++) {
        let x = V[i][0] * sx; const y = V[i][1] * sy; const z = V[i][2] * sz;
        x += sh * y;
        const wx = x * cr + z * sr + px, wy = y + py, wz = -x * sr + z * cr + pz;
        this.wx[i] = wx; this.wy[i] = wy; this.wz[i] = wz;
        const dx = wx - cam.tx, dy = wy - cam.ty, dz = wz - cam.tz;
        const x1 = dx * cam.cyaw + dz * cam.syaw;
        const z1 = -dx * cam.syaw + dz * cam.cyaw;
        const y2 = dy * cam.cpit - z1 * cam.spit;
        const z2 = dy * cam.spit + z1 * cam.cpit;
        const vz = z2 - cam.D;
        this.vx[i] = x1; this.vy[i] = y2; this.vz[i] = vz;
        const d = Math.max(0.25, -vz), k = cam.F / d;
        this.ox[i] = cam.cx + x1 * k; this.oy[i] = cam.cy - y2 * k;
        dsum += d;
      }
      this.depth = dsum / n;
      const F = this.mesh.f;
      for (let fi = 0; fi < F.length; fi++) {
        const f = F[fi], a = f[0], b = f[1], c = f[2];
        const ux = this.vx[b] - this.vx[a], uy = this.vy[b] - this.vy[a], uz = this.vz[b] - this.vz[a];
        const tx = this.vx[c] - this.vx[a], ty = this.vy[c] - this.vy[a], tz = this.vz[c] - this.vz[a];
        const nx = uy * tz - uz * ty, ny = uz * tx - ux * tz, nz = ux * ty - uy * tx;
        this.front[fi] = (nx * this.vx[a] + ny * this.vy[a] + nz * this.vz[a]) < 0 ? 1 : 0;
        const Ux = this.wx[b] - this.wx[a], Uy = this.wy[b] - this.wy[a], Uz = this.wz[b] - this.wz[a];
        const Tx = this.wx[c] - this.wx[a], Ty = this.wy[c] - this.wy[a], Tz = this.wz[c] - this.wz[a];
        const Nx = Uy * Tz - Uz * Ty, Ny = Uz * Tx - Ux * Tz, Nz = Ux * Ty - Uy * Tx;
        const nl = Math.hypot(Nx, Ny, Nz) || 1;
        this.lam[fi] = Math.max(0, (Nx * LIGHT[0] + Ny * LIGHT[1] + Nz * LIGHT[2]) / nl);
        let fdsum = 0;
        for (let j = 0; j < f.length; j++) fdsum -= this.vz[f[j]];
        this.fd[fi] = fdsum / f.length;
      }
    }
    extras(ctx, fi) {
      const f = this.mesh.f[fi], ox = this.ox, oy = this.oy;
      const a = f[0], b = f[1], c = f[2], d = f[3];
      if (this.gridMask & (1 << fi)) {
        const n = this.gridN;
        ctx.beginPath();
        for (let i = 1; i < n; i++) {
          const u = i / n;
          ctx.moveTo(ox[a] + (ox[d] - ox[a]) * u, oy[a] + (oy[d] - oy[a]) * u);
          ctx.lineTo(ox[b] + (ox[c] - ox[b]) * u, oy[b] + (oy[c] - oy[b]) * u);
        }
        ctx.strokeStyle = rgba(this.tint, 0.2 * this.alpha);
        ctx.lineWidth = 1;
        ctx.stroke();
      }
      if (this.roof && fi === 4) {
        const cx = (ox[a] + ox[b] + ox[c] + ox[d]) / 4, cy = (oy[a] + oy[b] + oy[c] + oy[d]) / 4, k = 0.68;
        ctx.beginPath();
        ctx.moveTo(cx + (ox[a] - cx) * k, cy + (oy[a] - cy) * k);
        ctx.lineTo(cx + (ox[b] - cx) * k, cy + (oy[b] - cy) * k);
        ctx.lineTo(cx + (ox[c] - cx) * k, cy + (oy[c] - cy) * k);
        ctx.lineTo(cx + (ox[d] - cx) * k, cy + (oy[d] - cy) * k);
        ctx.closePath();
        ctx.strokeStyle = rgba(this.tint, 0.5 * this.alpha);
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }
    draw(ctx, overlay) {
      if (this.alpha < 0.012) return;
      const F = this.mesh.f, E = this.mesh.e, A = this.alpha, ox = this.ox, oy = this.oy;
      const ord = this.order, fd = this.fd;
      ord.sort((p, q) => fd[q] - fd[p]);
      for (let k = 0; k < ord.length; k++) {
        const fi = ord[k], f = F[fi];
        const front = this.front[fi] === 1;
        if (!front && this.simple) continue;
        let a = this.faceAlpha * A;
        if (this.hide[fi]) a *= this.inner;
        if (!front) a *= 0.26;
        if (a < 0.008) continue;
        const shade = 0.42 + 0.58 * this.lam[fi];
        ctx.beginPath();
        ctx.moveTo(ox[f[0]], oy[f[0]]);
        for (let j = 1; j < f.length; j++) ctx.lineTo(ox[f[j]], oy[f[j]]);
        ctx.closePath();
        if (this.gradient && fi < 4) {
          const bx = (ox[f[0]] + ox[f[1]]) / 2, by = (oy[f[0]] + oy[f[1]]) / 2, tx = (ox[f[3]] + ox[f[2]]) / 2, ty = (oy[f[3]] + oy[f[2]]) / 2;
          const g = ctx.createLinearGradient(bx, by, tx, ty);
          g.addColorStop(0, rgba(mix(this.body, C.ink, 0.35), Math.min(1, a * 1.5)));
          g.addColorStop(1, rgba(mix(this.body, this.tint, 0.28 + 0.62 * shade), a));
          ctx.fillStyle = g;
        } else {
          ctx.fillStyle = rgba(mix(this.body, this.tint, 0.3 + 0.62 * shade), a);
        }
        ctx.fill();
        if (front && !this.simple) this.extras(ctx, fi);
      }
      if (overlay) overlay(ctx, this);

      /* edges: back / crease / silhouette (rim) / internal seam */
      const eb = this.eb;
      eb[0].length = eb[1].length = eb[2].length = eb[3].length = 0;
      for (let i = 0; i < E.length; i++) {
        const e = E[i], f0 = e.f[0], f1 = e.f[1];
        if (this.inner < 0.98 && (this.hide[f0] || this.hide[f1])) { eb[3].push(e); continue; }
        const n = this.front[f0] + this.front[f1];
        eb[n === 2 ? 1 : n === 1 ? 2 : 0].push(e);
      }
      ctx.lineCap = 'round'; ctx.lineJoin = 'round';
      const inner = this.inner;
      const cols = [this.tint, this.tint, this.rim, this.rim];
      const alp = [0.16, 0.5, 0.95, 0.9 * inner];
      const wid = [1, 1.1, 1.5, 1.2];
      if (!this.simple && this.glow > 0.01) {
        ctx.globalCompositeOperation = 'lighter';
        for (let k = 1; k < 4; k++) {
          if (!eb[k].length || (k === 3 && inner < 0.03)) continue;
          ctx.beginPath();
          for (let i = 0; i < eb[k].length; i++) { const e = eb[k][i]; ctx.moveTo(ox[e.a], oy[e.a]); ctx.lineTo(ox[e.b], oy[e.b]); }
          ctx.strokeStyle = rgba(this.tint, (k === 2 ? 0.2 : 0.1) * A * this.glow * (k === 3 ? inner : 1));
          ctx.lineWidth = 5;
          ctx.stroke();
        }
        ctx.globalCompositeOperation = 'source-over';
      }
      for (let k = 0; k < 4; k++) {
        if (!eb[k].length || (k === 3 && inner < 0.03)) continue;
        if (this.simple && k === 0) continue;
        ctx.beginPath();
        for (let i = 0; i < eb[k].length; i++) { const e = eb[k][i]; ctx.moveTo(ox[e.a], oy[e.a]); ctx.lineTo(ox[e.b], oy[e.b]); }
        ctx.strokeStyle = rgba(cols[k], alp[k] * A);
        ctx.lineWidth = wid[k];
        ctx.stroke();
      }
    }
  }

  function rr(ctx, x, y, w, hh, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + hh, r);
    ctx.arcTo(x + w, y + hh, x, y + hh, r);
    ctx.arcTo(x, y + hh, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  /* ------------------------------------------------------------------ 6 */
  /* Procedural scene: the storefront monolith, the fracture, the         */
  /* independent verifier, and the sealed hash chain                      */
  /* storefront UI sketched on the monolith front, in monolith coords     */
  const UI = [
    [0.08, 0.925, 0.30, 0.945, 0], [0.74, 0.925, 0.92, 0.945, 0], [0.08, 0.84, 0.55, 0.89, 0], [0.08, 0.58, 0.92, 0.80, 2],
    [0.08, 0.34, 0.46, 0.52, 4], [0.54, 0.34, 0.92, 0.52, 4], [0.08, 0.205, 0.60, 0.255, 0], [0.08, 0.10, 0.92, 0.17, 3]
  ];
  const TILT = { pc: Math.cos(0.42), ps: Math.sin(0.42), pzc: Math.cos(-0.18), pzs: Math.sin(-0.18), rc: Math.cos(-0.55), rs: Math.sin(-0.55), rzc: Math.cos(0.25), rzs: Math.sin(0.25) };
  const AGENCY_AT = [-3.15, 2.35, -1.2];
  const BUYER_AT = [3.15, 2.2, -1.0];

  class ProceduralScene {
    constructor() {
      const S = () => new Solid(BOX);
      this.plA = S(); this.plB = S(); this.tA = S(); this.tB = S(); this.skA = S(); this.skB = S();
      this.agency = new Solid(OCTA); this.buyer = new Solid(OCTA); this.prism = new Solid(OCTA);
      this.tok = [S(), S()];
      this.chain = Array.from({ length: 8 }, S);
      this.tA.hide[2] = 1; this.tB.hide[3] = 1; this.plA.hide[2] = 1; this.plB.hide[3] = 1;
      [this.tA, this.tB].forEach((s) => { s.gradient = true; s.gridMask = 1 << 2; s.gridN = 9; s.roof = true; s.faceAlpha = 0.66; });
      [this.plA, this.plB].forEach((s) => { s.faceAlpha = 0.5; s.glow = 0.5; });
      [this.skA, this.skB].forEach((s) => { s.faceAlpha = 0.55; });
      [this.agency, this.buyer, this.prism].forEach((s) => { s.faceAlpha = 0.5; });
      this.tok.forEach((s) => { s.simple = true; s.faceAlpha = 0.8; s.tint = C.lime; s.body = C.teal; });
      this.chain.forEach((s) => { s.simple = true; s.faceAlpha = 0.75; });
      this.solids = [this.plA, this.plB, this.tA, this.tB, this.skA, this.skB, this.agency, this.buyer, this.prism, ...this.tok, ...this.chain];
      this.cam = { cyaw: 1, syaw: 0, cpit: 1, spit: 0, D: 9, F: 900, cx: 0, cy: 0, tx: 0, ty: 0, tz: 0 };
      this.pt = { x: 0, y: 0, d: 0, k: 0, ok: false };
      this.tmp = [0, 0, 0];
      this.NP = 44; this.NR = 40;
      this.pay = Array.from({ length: this.NP }, (_, i) => ({ a0: (i / this.NP) * TAU, stag: i / this.NP, jit: rnd(i + 3) }));
      this.rcp = Array.from({ length: this.NR }, (_, i) => ({ a0: (i / this.NR) * TAU + 0.07, side: i % 2, jit: rnd(i + 91) }));
      const N = this.NP + this.NR;
      this.pp = { x0: new Float32Array(N), y0: new Float32Array(N), x1: new Float32Array(N), y1: new Float32Array(N), d: new Float32Array(N), r: new Float32Array(N), a: new Float32Array(N), c: new Array(N).fill(C.lime) };
      this.dust = Array.from({ length: 64 }, (_, i) => ({ x: (rnd(i * 3 + 1) - 0.5) * 22, y: rnd(i * 3 + 2) * 9 - 3, z: (rnd(i * 3 + 3) - 0.5) * 20 - 2, s: 0.6 + rnd(i + 99) * 1.4 }));
      this.gridPts = new Float32Array(15 * 15 * 2);
      this.fs = 0; this.charW = 7;
      this.S = {};
    }

    project(x, y, z, o) {
      const c = this.cam;
      const dx = x - c.tx, dy = y - c.ty, dz = z - c.tz;
      const x1 = dx * c.cyaw + dz * c.syaw;
      const z1 = -dx * c.syaw + dz * c.cyaw;
      const y2 = dy * c.cpit - z1 * c.spit;
      const z2 = dy * c.spit + z1 * c.cpit;
      const d = c.D - z2;
      if (d < 0.3) { o.ok = false; return o; }
      const k = c.F / d;
      o.x = c.cx + x1 * k; o.y = c.cy - y2 * k; o.d = d; o.k = k; o.ok = true;
      return o;
    }

    /* ---- orbit / flow positions (world space) ------------------------ */
    payPos(p, tt, q, out) {
      const a = p.a0 + tt * 0.55;
      const ox = Math.cos(a) * 3.1, oz0 = Math.sin(a) * 2.3;
      const y1 = -oz0 * TILT.ps, z1 = oz0 * TILT.pc;
      const x2 = ox * TILT.pzc - y1 * TILT.pzs, y2 = ox * TILT.pzs + y1 * TILT.pzc;
      const s = frac(tt * 0.26 + p.stag * 2.0 + p.jit * 0.3), u = 1 - s;
      const sx = this.S.xA * 0.5, sy = 0.2, sz = 0.35, cx = -1.7, cy = 3.9, cz = -0.2;
      const fx = u * u * sx + 2 * u * s * cx + s * s * AGENCY_AT[0];
      const fy = u * u * sy + 2 * u * s * cy + s * s * AGENCY_AT[1];
      const fz = u * u * sz + 2 * u * s * cz + s * s * AGENCY_AT[2];
      out[0] = x2 * (1 - q) + fx * q; out[1] = (y2 + 0.1) * (1 - q) + fy * q; out[2] = z1 * (1 - q) + fz * q;
    }
    recPos(p, tt, out) {
      const S = this.S;
      const a = p.a0 - tt * 0.42;
      const sc = lerp(1, 0.56, S.f);
      const cxo = lerp(0, p.side ? S.xB : S.xA, S.f);
      let rx = Math.cos(a) * 3.5 * sc, rz = Math.sin(a) * 2.7 * sc;
      if (p.side) { rx *= 1 - 0.35 * S.dead; rz *= 1 - 0.35 * S.dead; }
      const y1 = -rz * TILT.rs, z1 = rz * TILT.rc;
      const x2 = rx * TILT.rzc - y1 * TILT.rzs, y2 = rx * TILT.rzs + y1 * TILT.rzc;
      out[0] = cxo + x2; out[1] = y2 - (p.side ? S.dead * (0.9 + 0.5 * p.jit) : 0); out[2] = z1;
    }

    computeParticles(t) {
      const S = this.S, pp = this.pp, o = this.pt, tmp = this.tmp;
      const lag = S.rd ? 0.16 : 0.11;
      for (let i = 0; i < this.NP; i++) {
        const p = this.pay[i];
        const q = smooth(0, 0.38, S.divert - p.stag * 0.62);
        this.payPos(p, t, q, tmp);
        if (!this.project(tmp[0], tmp[1], tmp[2], o).ok) { pp.a[i] = 0; continue; }
        pp.x0[i] = o.x; pp.y0[i] = o.y; pp.d[i] = o.d; pp.r[i] = Math.max(1.1, 0.026 * o.k);
        this.payPos(p, t - lag, q, tmp);
        this.project(tmp[0], tmp[1], tmp[2], o);
        pp.x1[i] = o.x; pp.y1[i] = o.y;
        pp.a[i] = 0.9; pp.c[i] = mix(C.lime, C.coral, q);
      }
      for (let j = 0; j < this.NR; j++) {
        const i = this.NP + j, p = this.rcp[j];
        this.recPos(p, t, tmp);
        if (!this.project(tmp[0], tmp[1], tmp[2], o).ok) { pp.a[i] = 0; continue; }
        const alive = p.side ? 1 - S.dead : 1;
        pp.x0[i] = o.x; pp.y0[i] = o.y; pp.d[i] = o.d; pp.r[i] = Math.max(1, 0.021 * o.k * (0.5 + 0.5 * alive));
        this.recPos(p, t - lag, tmp);
        this.project(tmp[0], tmp[1], tmp[2], o);
        pp.x1[i] = o.x; pp.y1[i] = o.y;
        pp.a[i] = 0.82 * alive;
        pp.c[i] = p.side ? mix(mix(C.cream, C.emerald, 0.25), C.coral, S.dead * 0.85) : mix(C.cream, C.emerald, 0.25);
      }
    }
    drawParticles(ctx, back) {
      const pp = this.pp, D = this.cam.D, N = this.NP + this.NR;
      ctx.globalCompositeOperation = 'lighter';
      ctx.lineCap = 'round';
      for (let i = 0; i < N; i++) {
        const a = pp.a[i];
        if (a < 0.02) continue;
        const isBack = pp.d[i] >= D;
        if (isBack !== back) continue;
        const fade = back ? 0.75 : 1;
        ctx.strokeStyle = rgba(pp.c[i], a * 0.38 * fade);
        ctx.lineWidth = Math.max(1, pp.r[i] * 0.9);
        ctx.beginPath(); ctx.moveTo(pp.x1[i], pp.y1[i]); ctx.lineTo(pp.x0[i], pp.y0[i]); ctx.stroke();
        ctx.fillStyle = rgba(pp.c[i], a * fade);
        ctx.beginPath(); ctx.arc(pp.x0[i], pp.y0[i], pp.r[i], 0, TAU); ctx.fill();
      }
      ctx.globalCompositeOperation = 'source-over';
    }

    /* ---- backdrop: dust, floor grid, shadows, scanner ring ----------- */
    drawDust(ctx) {
      const o = this.pt;
      ctx.fillStyle = '#f4f3ec';
      for (let i = 0; i < this.dust.length; i++) {
        const p = this.dust[i];
        if (!this.project(p.x, p.y, p.z, o).ok) continue;
        ctx.globalAlpha = clamp(1.3 - o.d / 15, 0.04, 0.42);
        const s = clamp(p.s * o.k * 0.011, 0.6, 2.2);
        ctx.fillRect(o.x, o.y, s, s);
      }
      ctx.globalAlpha = 1;
    }
    drawFloor(ctx) {
      const o = this.pt, g = this.gridPts, Y = -1.5;
      for (let i = 0; i < 15; i++) for (let j = 0; j < 15; j++) {
        this.project(i - 7, Y, j - 7, o);
        g[(i * 15 + j) * 2] = o.x; g[(i * 15 + j) * 2 + 1] = o.y;
      }
      const alphas = [0.2, 0.12, 0.07, 0.035], tint = this.S.v > 0.5 ? mix(C.emerald, C.lime, 0.4) : C.emerald;
      for (let b = 0; b < 4; b++) {
        ctx.beginPath();
        for (let i = 0; i < 15; i++) for (let j = 0; j < 14; j++) {
          const r1 = Math.hypot(i - 7, j - 6.5), r2 = Math.hypot(j - 6.5, i - 7);
          const bi = r1 < 3 ? 0 : r1 < 5 ? 1 : r1 < 7 ? 2 : 3;
          if (bi === b) { ctx.moveTo(g[(i * 15 + j) * 2], g[(i * 15 + j) * 2 + 1]); ctx.lineTo(g[(i * 15 + j + 1) * 2], g[(i * 15 + j + 1) * 2 + 1]); }
          const bj = r2 < 3 ? 0 : r2 < 5 ? 1 : r2 < 7 ? 2 : 3;
          if (bj === b) { ctx.moveTo(g[(j * 15 + i) * 2], g[(j * 15 + i) * 2 + 1]); ctx.lineTo(g[((j + 1) * 15 + i) * 2], g[((j + 1) * 15 + i) * 2 + 1]); }
        }
        ctx.strokeStyle = rgba(tint, alphas[b]);
        ctx.lineWidth = 1;
        ctx.stroke();
      }
    }
    drawShadow(ctx, x, tint, a) {
      const o = this.project(x, -1.5, 0, this.pt);
      if (!o.ok) return;
      const rad = 1.55 * o.k;
      ctx.save();
      ctx.translate(o.x, o.y);
      ctx.scale(1, clamp(Math.abs(this.cam.spit) + 0.12, 0.2, 0.7));
      const g = ctx.createRadialGradient(0, 0, 0, 0, 0, rad);
      g.addColorStop(0, rgba(tint, a)); g.addColorStop(1, rgba(tint, 0));
      ctx.fillStyle = g;
      ctx.beginPath(); ctx.arc(0, 0, rad, 0, TAU); ctx.fill();
      ctx.restore();
    }
    drawRing(ctx, t) {
      const S = this.S;
      if (S.v < 0.02) return;
      const o = this.pt, R = lerp(7.5, 3.9, S.v), Y = -1.49;
      const col = mix(C.cream, C.lime, S.heal);
      const A = S.v * 0.9;
      ctx.beginPath();
      for (let i = 0; i <= 96; i++) {
        const a = (i / 96) * TAU;
        this.project(Math.cos(a) * R, Y, Math.sin(a) * R, o);
        if (i === 0) ctx.moveTo(o.x, o.y); else ctx.lineTo(o.x, o.y);
      }
      ctx.strokeStyle = rgba(col, 0.1 * A); ctx.lineWidth = 7; ctx.stroke();
      ctx.strokeStyle = rgba(col, 0.55 * A); ctx.lineWidth = 1.2; ctx.stroke();
      ctx.beginPath();
      for (let i = 0; i < 48; i++) {
        const a = (i / 48) * TAU, r2 = i % 4 === 0 ? 0.3 : 0.14;
        this.project(Math.cos(a) * (R - r2), Y, Math.sin(a) * (R - r2), o); ctx.moveTo(o.x, o.y);
        this.project(Math.cos(a) * R, Y, Math.sin(a) * R, o); ctx.lineTo(o.x, o.y);
      }
      ctx.strokeStyle = rgba(col, 0.4 * A); ctx.lineWidth = 1; ctx.stroke();
      const a0 = S.rd ? 0.6 : t * 0.9;
      ctx.beginPath();
      for (let i = 0; i <= 20; i++) {
        const a = a0 + (i / 20) * 1.15;
        this.project(Math.cos(a) * R, Y, Math.sin(a) * R, o);
        if (i === 0) ctx.moveTo(o.x, o.y); else ctx.lineTo(o.x, o.y);
      }
      ctx.strokeStyle = rgba(C.lime, 0.95 * A); ctx.lineWidth = 2.4; ctx.stroke();
    }

    /* ---- overlays: breakage arcs, broken link, sparks, laser, chain -- */
    drawBreak(ctx, t) {
      const S = this.S, o = this.pt;
      const arcA = smooth(0.23, 0.30, S.P) * (1 - smooth(0.36, 0.45, S.P)) * (1 - S.heal);
      const x0 = S.xA + 0.42, x1 = S.xB - 0.42;
      if (arcA > 0.02 && !S.rd) {
        ctx.globalCompositeOperation = 'lighter';
        const seed = Math.floor(t * 14);
        for (let k = 0; k < 3; k++) {
          const yL = [0.9, 0.05, -0.8][k];
          ctx.beginPath();
          for (let i = 0; i <= 9; i++) {
            const u = i / 9, jit = i === 0 || i === 9 ? 0 : (rnd(seed * 7 + k * 13 + i) - 0.5) * 0.5;
            this.project(lerp(x0, x1, u), yL + jit, 0.25 + Math.sin(u * Math.PI) * 0.15, o);
            if (i === 0) ctx.moveTo(o.x, o.y); else ctx.lineTo(o.x, o.y);
          }
          ctx.strokeStyle = rgba(C.coral, 0.35 * arcA); ctx.lineWidth = 5; ctx.stroke();
          ctx.strokeStyle = rgba([255, 214, 200], 0.95 * arcA); ctx.lineWidth = 1.3; ctx.stroke();
        }
        ctx.globalCompositeOperation = 'source-over';
      }
      /* the severed link on the floor + sparks */
      if (S.brk > 0.03) {
        const A = S.brk * 0.85, y = -1.46;
        ctx.setLineDash([6, 7]);
        ctx.lineWidth = 1.5; ctx.strokeStyle = rgba(C.coral, A);
        ctx.beginPath();
        this.project(S.xA + 0.75, y, 0.95, o); ctx.moveTo(o.x, o.y);
        this.project(-0.18, y, 0.95, o); ctx.lineTo(o.x, o.y);
        this.project(0.18, y, 0.95, o); ctx.moveTo(o.x, o.y);
        this.project(S.xB - 0.75, y, 0.95, o); ctx.lineTo(o.x, o.y);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.beginPath();
        this.project(-0.12, y, 0.95 - 0.12, o); ctx.moveTo(o.x, o.y);
        this.project(0.12, y, 0.95 + 0.12, o); ctx.lineTo(o.x, o.y);
        this.project(0.12, y, 0.95 - 0.12, o); ctx.moveTo(o.x, o.y);
        this.project(-0.12, y, 0.95 + 0.12, o); ctx.lineTo(o.x, o.y);
        ctx.lineWidth = 2; ctx.strokeStyle = rgba(C.coral, A); ctx.stroke();
        ctx.globalCompositeOperation = 'lighter';
        for (let i = 0; i < 12; i++) {
          const ph = frac((S.rd ? 0.37 : t * 0.4) + rnd(i * 5 + 2));
          this.project(lerp(S.xA + 0.4, S.xB - 0.4, rnd(i * 5 + 1)), 1.3 - ph * 2.7, 0.3 + (rnd(i * 5 + 3) - 0.5) * 0.6, o);
          ctx.fillStyle = rgba(C.coral, S.brk * (1 - ph) * 0.9);
          ctx.beginPath(); ctx.arc(o.x, o.y, 1.5, 0, TAU); ctx.fill();
        }
        ctx.globalCompositeOperation = 'source-over';
      }
    }
    circle3(ctx, cx, cy, cz, r) {
      const o = this.pt;
      ctx.beginPath();
      for (let i = 0; i <= 28; i++) {
        const a = (i / 28) * TAU;
        this.project(cx + Math.cos(a) * r, cy, cz + Math.sin(a) * r, o);
        if (i === 0) ctx.moveTo(o.x, o.y); else ctx.lineTo(o.x, o.y);
      }
    }
    drawVerifier(ctx, t) {
      const S = this.S, o = this.pt;
      if (S.v < 0.03) return;
      ctx.globalCompositeOperation = 'lighter';
      const py = this.prism.pos[1] - 0.72;
      [[S.xA, C.lime], [S.xB, mix(C.lime, C.coral, S.brk)]].forEach((b) => {
        ctx.beginPath();
        this.project(0, py, 0, o); ctx.moveTo(o.x, o.y);
        this.project(b[0], 1.5, 0, o); ctx.lineTo(o.x, o.y);
        ctx.strokeStyle = rgba(b[1], 0.2 * S.v); ctx.lineWidth = 6; ctx.stroke();
        ctx.strokeStyle = rgba(b[1], 0.85 * S.v); ctx.lineWidth = 1.2; ctx.stroke();
        this.circle3(ctx, b[0], 1.5, 0, 0.36);
        ctx.strokeStyle = rgba(b[1], 0.9 * S.v); ctx.lineWidth = 1.6; ctx.stroke();
      });
      if (S.scan > 0.02) {
        const yS = S.rd ? 0.45 : lerp(-1.3, 1.35, 0.5 + 0.5 * Math.sin(t * 1.4));
        const Z = 1.55, X = 3.3;
        ctx.beginPath();
        this.project(-X, yS, -Z, o); ctx.moveTo(o.x, o.y);
        this.project(X, yS, -Z, o); ctx.lineTo(o.x, o.y);
        this.project(X, yS, Z, o); ctx.lineTo(o.x, o.y);
        this.project(-X, yS, Z, o); ctx.lineTo(o.x, o.y);
        ctx.closePath();
        ctx.fillStyle = rgba(C.lime, 0.07 * S.scan); ctx.fill();
        ctx.strokeStyle = rgba(C.lime, 0.5 * S.scan); ctx.lineWidth = 1.1; ctx.stroke();
        ctx.beginPath();
        this.project(-X, yS, Z, o); ctx.moveTo(o.x, o.y);
        this.project(X, yS, Z, o); ctx.lineTo(o.x, o.y);
        ctx.strokeStyle = rgba([220, 255, 190], 0.95 * S.scan); ctx.lineWidth = 2; ctx.stroke();
      }
      ctx.globalCompositeOperation = 'source-over';
    }
    drawChainLinks(ctx) {
      const S = this.S, o = this.pt;
      if (S.chainOn < 0.03) return;
      ctx.globalCompositeOperation = 'lighter';
      for (let i = 0; i < 7; i++) {
        const l = Math.min(clamp(S.chainLit * 8 - i), clamp(S.chainLit * 8 - i - 1));
        const A = S.chainOn * (0.15 + 0.75 * l);
        ctx.beginPath();
        this.project(this.chain[i].pos[0] + 0.2, -1.9, 0.15, o); ctx.moveTo(o.x, o.y);
        this.project(this.chain[i + 1].pos[0] - 0.2, -1.9, 0.15, o); ctx.lineTo(o.x, o.y);
        ctx.strokeStyle = rgba(mix(C.sage, C.lime, l), A); ctx.lineWidth = 1.6; ctx.stroke();
      }
      ctx.globalCompositeOperation = 'source-over';
    }

    /* ---- storefront UI on the monolith front face -------------------- */
    drawUI(ctx, s, side) {
      if (!s.front[0] || s.alpha < 0.02) return;
      const S = this.S, f0 = s.mesh.f[0], ox = s.ox, oy = s.oy;
      const a = f0[0], b = f0[1], c = f0[2], d = f0[3], A = s.alpha;
      const pt = (u, v, first) => {
        const x0 = ox[a] + (ox[b] - ox[a]) * u, y0 = oy[a] + (oy[b] - oy[a]) * u;
        const x1 = ox[d] + (ox[c] - ox[d]) * u, y1 = oy[d] + (oy[c] - oy[d]) * u;
        const x = x0 + (x1 - x0) * v, y = y0 + (y1 - y0) * v;
        if (first) ctx.moveTo(x, y); else ctx.lineTo(x, y);
      };
      const quad = (u0, v0, u1, v1) => { ctx.beginPath(); pt(u0, v0, true); pt(u1, v0); pt(u1, v1); pt(u0, v1); ctx.closePath(); };
      const lo = side === 0 ? 0 : 0.5, hi = lo + 0.5;
      const bk = side === 1 ? S.brk : 0;
      const acc = mix(C.lime, C.coral, bk);
      for (let i = 0; i < UI.length; i++) {
        const e = UI[i];
        if (e[2] <= lo || e[0] >= hi) continue;
        const u0 = (Math.max(e[0], lo) - lo) * 2, u1 = (Math.min(e[2], hi) - lo) * 2;
        quad(u0, e[1], u1, e[3]);
        const k = e[4];
        ctx.fillStyle = k === 0 ? rgba(C.cream, 0.16 * A) : k === 2 ? rgba(mix(C.emerald, C.coral, bk * 0.9), (0.3 - 0.12 * bk) * A) : k === 3 ? rgba(acc, 0.88 * A) : rgba(C.cream, 0.08 * A);
        ctx.fill();
      }
      if (bk > 0.3) {
        const gs = S.rd ? 7 : Math.floor(S.t * 9);
        for (let i = 0; i < 3; i++) {
          const vv = rnd(gs * 3 + i) * 0.9 + 0.04, hh = 0.014 + rnd(gs + i * 7) * 0.02;
          quad(0, vv, 1, vv + hh);
          ctx.fillStyle = rgba(C.coral, 0.4 * bk * A);
          ctx.fill();
        }
      }
    }

    /* ---- floating labels (3D-anchored) -------------------------------- */
    label(ctx, text, wx, wy, wz, col, alpha, dx, dy) {
      if (alpha < 0.04) return;
      const o = this.project(wx, wy, wz, this.pt);
      if (!o.ok) return;
      const S = this.S, pad = 8, hh = S.fs + 11, bw = text.length * this.charW + pad * 2;
      let left = dx >= 0 ? o.x + dx : o.x + dx - bw;
      left = clamp(left, 8, Math.max(8, S.w - bw - 8));
      const top = clamp(o.y + dy - hh / 2, 72, Math.max(72, S.h - 112));
      const ax = dx >= 0 ? left : left + bw, ay = top + hh / 2;
      ctx.globalAlpha = alpha;
      ctx.strokeStyle = rgba(col, 0.55); ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(o.x, o.y); ctx.lineTo(ax, ay); ctx.stroke();
      ctx.fillStyle = rgba(col, 1);
      ctx.beginPath(); ctx.arc(o.x, o.y, 2.2, 0, TAU); ctx.fill();
      rr(ctx, left, top, bw, hh, 6);
      ctx.fillStyle = 'rgba(7,20,19,0.82)'; ctx.fill();
      ctx.strokeStyle = rgba(col, 0.6); ctx.stroke();
      ctx.fillStyle = rgba(col, 1);
      ctx.fillText(text, left + pad, top + hh / 2 + 0.5);
      ctx.globalAlpha = 1;
    }
    drawLabels(ctx) {
      const S = this.S, P = S.P, heal = S.heal, fs = S.fs;
      ctx.font = '600 ' + fs + 'px "JetBrains Mono", ui-monospace, "SF Mono", Consolas, monospace';
      ctx.textBaseline = 'middle';
      this.charW = ctx.measureText('M').width || fs * 0.6;
      const xA = S.xA, xB = S.xB, on = smooth(0.28, 0.4, P);
      const fmt = (x) => (x < 0 ? '-' : '+') + Math.abs(x).toFixed(2);
      this.label(ctx, 'COPY A · AGENCY CONNECTED', xA, 1.72, 0, C.emerald, on, -12, -22);
      this.label(ctx, 'COPY B · BUYER ONLY', xB, 1.72, 0, mix(C.emerald, C.coral, S.brk), on, 12, -22);
      this.label(ctx, VPA_DEV, AGENCY_AT[0], AGENCY_AT[1], AGENCY_AT[2], C.coral, smooth(0.3, 0.42, P) * (1 - heal), -10, -26);
      this.label(ctx, 'PAYEE_MISMATCH', AGENCY_AT[0], AGENCY_AT[1], AGENCY_AT[2], C.coral, smooth(0.6, 0.68, P) * (1 - heal), -10, 26);
      this.label(ctx, 'CLIENT_GAP', xB + 0.3, 1.2, 0, C.coral, smooth(0.58, 0.66, P) * (1 - heal), 34, 4);
      this.label(ctx, '0 RECEIPTS', xB, -1.3, 1.62, C.coral, smooth(0.62, 0.7, P) * (1 - heal), 16, 26);
      this.label(ctx, '1 RECEIPT', xA, -1.3, 1.62, C.lime, smooth(0.62, 0.7, P) * (1 - heal), -16, 26);
      this.label(ctx, VPA_BUYER, BUYER_AT[0], BUYER_AT[1], BUYER_AT[2], C.lime, smooth(0.56, 0.66, P) * (0.55 + 0.45 * heal), 12, -26);
      this.label(ctx, 'BOTH_PASS', 0, 1.95, 0, C.lime, smooth(0.9, 0.96, P), 22, -34);
      this.label(ctx, 'APPEND-ONLY · SHA-256 CHAIN', 2.8, -1.9, 0.15, C.lime, smooth(0.93, 0.98, P), 14, 28);
      this.label(ctx, 'CLIENT_SMTP', this.tok[0].pos[0], this.tok[0].pos[1], this.tok[0].pos[2], C.lime, S.cr[0] * (1 - heal) * 0.95, -10, -18);
      this.label(ctx, 'CLIENT_UPI_VPA', this.tok[1].pos[0], this.tok[1].pos[1], this.tok[1].pos[2], C.lime, S.cr[1] * (1 - heal) * 0.95, -10, 20);
      const tel = smooth(0.3, 0.42, P) * 0.55;
      this.label(ctx, 'XYZ ' + fmt(xA) + ' 0.00 0.00', xA, -1.55, 0.9, C.sage, tel, -10, 22);
      this.label(ctx, 'XYZ ' + fmt(xB) + ' 0.00 0.00', xB, -1.55, 0.9, C.sage, tel, 10, 22);
    }

    /* ---- the frame ----------------------------------------------------- */
    frame(ctx, w, hgt, P, t, ptr, rd) {
      const S = this.S, cam = this.cam, wide = w >= 960;
      S.P = P; S.t = t; S.rd = rd; S.w = w; S.h = hgt;
      S.fs = wide ? 11.5 : 10;
      S.f = smooth(0.22, 0.42, P);
      S.heal = smooth(0.86, 0.95, P);
      S.brk = S.f * (1 - S.heal);
      S.v = smooth(0.5, 0.62, P);
      S.scan = smooth(0.56, 0.7, P) * (1 - smooth(0.88, 0.96, P));
      S.dead = smooth(0.27, 0.4, P) * (1 - S.heal);
      S.divert = S.f * (1 - S.heal);
      S.chainOn = smooth(0.8, 0.9, P);
      S.chainLit = smooth(0.9, 1.0, P);
      S.cr = [smooth(0.74, 0.83, P), smooth(0.77, 0.86, P)];
      const gap = 0.4 + 0.95 * S.f * (1 - 0.14 * S.heal);
      S.xA = -gap; S.xB = gap;
      const inner = smooth(0, 0.12, S.f);

      /* camera */
      const ppu = wide ? clamp(Math.min(w * 0.072, hgt * 0.108), 40, 118) : clamp(Math.min(w * 0.105, hgt * 0.085), 30, 90);
      const yaw = lerp(-0.62, -0.36, smooth(0, 0.5, P)) + lerp(0, -0.1, smooth(0.5, 1, P)) + ptr.x * 0.14 + (rd ? 0 : Math.sin(t * 0.32) * 0.035);
      const pitch = 0.3 + 0.07 * S.v - 0.03 * S.heal + ptr.y * 0.05;
      cam.D = lerp(8.8, 10.4, S.f) + 0.7 * S.v;
      cam.F = ppu * 9.6;
      cam.cx = w * (wide ? 0.66 : 0.5);
      cam.cy = hgt * (wide ? 0.52 : 0.31);
      cam.ty = lerp(0.1, 0.55, S.v);
      cam.cyaw = Math.cos(yaw); cam.syaw = Math.sin(yaw); cam.cpit = Math.cos(pitch); cam.spit = Math.sin(pitch);

      /* towers + plinths + sinks */
      const bob = (ph) => (rd ? 0 : Math.sin(t * 0.9 + ph) * 0.04);
      const tA = this.tA, tB = this.tB;
      tA.pos = [S.xA, bob(0), 0]; tA.size = [0.8, 2.8, 1.1]; tA.ry = -0.1 * S.f; tA.shear = 0; tA.inner = inner;
      tB.pos = [S.xB, bob(2) - 0.1 * S.brk, 0]; tB.size = [0.8, 2.8, 1.1]; tB.ry = 0.3 * S.brk; tB.shear = 0.34 * S.brk; tB.inner = inner;
      tA.tint = C.emerald; tA.body = C.teal; tA.rim = mix(C.cream, C.emerald, 0.2);
      tB.tint = mix(C.emerald, C.coral, S.brk * 0.9); tB.body = mix(C.teal, C.char, S.brk); tB.rim = mix(mix(C.cream, C.emerald, 0.2), [255, 190, 175], S.brk);
      const pw = lerp(0.8, 1.4, S.f);
      [[this.plA, S.xA, tA, this.tA.tint], [this.plB, S.xB, tB, tB.tint]].forEach((e) => {
        const s = e[0]; s.pos = [e[1], -1.46, 0]; s.size = [pw, 0.12, 1.7]; s.ry = e[2].ry; s.tint = e[3]; s.body = e[2].body; s.inner = inner; s.rim = e[3];
      });
      [[this.skA, S.xA, C.emerald], [this.skB, S.xB, mix(C.emerald, C.coral, S.dead)]].forEach((e) => {
        const s = e[0]; s.pos = [e[1], -1.32, 1.62]; s.size = [0.7, 0.2, 0.6]; s.tint = e[2]; s.body = C.teal; s.rim = e[2]; s.alpha = 0.8;
      });

      /* nodes + verifier */
      const ag = this.agency, by = this.buyer, pr = this.prism;
      ag.pos = [AGENCY_AT[0], AGENCY_AT[1] + (rd ? 0 : Math.sin(t * 1.1) * 0.08), AGENCY_AT[2]]; ag.size = [0.55, 0.8, 0.55]; ag.ry = rd ? 0.6 : t * 0.9;
      ag.tint = C.coral; ag.body = C.char; ag.rim = [255, 190, 175]; ag.alpha = smooth(0.2, 0.34, P) * (1 - 0.72 * S.heal);
      by.pos = [BUYER_AT[0], BUYER_AT[1] + (rd ? 0 : Math.sin(t * 1.1 + 1.5) * 0.08), BUYER_AT[2]]; by.size = [0.5, 0.74, 0.5]; by.ry = rd ? 0.3 : -t * 0.7;
      by.tint = C.lime; by.body = C.teal; by.rim = C.lime; by.alpha = 0.32 + 0.68 * S.heal;
      pr.pos = [0, 3.55 + (1 - S.v) * 3.6 + (rd ? 0 : Math.sin(t * 0.8) * 0.06), 0]; pr.size = [0.95, 1.4, 0.95]; pr.ry = rd ? 0.5 : t * 0.7 * (1 - 0.6 * S.v);
      pr.tint = mix(C.cream, C.lime, S.heal); pr.body = [14, 44, 42]; pr.rim = C.cream; pr.alpha = S.v; pr.faceAlpha = 0.42;

      /* credentials flying into Copy B */
      const targets = [[S.xB + 0.05, 0.55, 0.62], [S.xB, -0.35, 0.62]], starts = [[-2.6, 0.9, 4.2], [-3.0, -0.1, 4.0]];
      this.tok.forEach((s, i) => {
        const e = 1 - Math.pow(1 - S.cr[i], 3);
        s.pos = [lerp(starts[i][0], targets[i][0], e), lerp(starts[i][1], targets[i][1], e) + Math.sin(e * Math.PI) * 0.9, lerp(starts[i][2], targets[i][2], e)];
        s.size = [0.46 * (1 - 0.4 * smooth(0.9, 1, S.cr[i])), 0.28, 0.06];
        s.ry = (1 - e) * 1.2;
        s.alpha = (S.cr[i] > 0.01 ? 1 : 0) * (1 - S.heal);
      });
      /* sealed chain under the floor */
      this.chain.forEach((s, i) => {
        const l = clamp(S.chainLit * 8 - i);
        s.pos = [-2.8 + i * 0.8, -1.9, 0.15]; s.size = [0.4, 0.2, 0.4];
        s.tint = mix(C.sage, C.lime, l); s.body = C.teal; s.rim = s.tint; s.alpha = S.chainOn * (0.35 + 0.65 * l);
      });

      /* project every solid, then paint far → near */
      for (let i = 0; i < this.solids.length; i++) { const s = this.solids[i]; if (s.alpha > 0.012) s.update(cam); }
      const list = this.solids.filter((s) => s.alpha > 0.012).sort((p, q) => q.depth - p.depth);

      ctx.clearRect(0, 0, w, hgt);
      ctx.font = '600 ' + S.fs + 'px "JetBrains Mono", ui-monospace, monospace';
      this.drawDust(ctx);
      this.drawFloor(ctx);
      this.drawShadow(ctx, S.xA, C.emerald, 0.26);
      this.drawShadow(ctx, S.xB, mix(C.emerald, C.coral, S.brk), 0.26);
      this.drawRing(ctx, t);
      this.drawChainLinks(ctx);
      this.computeParticles(t);
      this.drawParticles(ctx, true);
      for (let i = 0; i < list.length; i++) {
        const s = list[i];
        if (s === tA) s.draw(ctx, (c, so) => this.drawUI(c, so, 0));
        else if (s === tB) s.draw(ctx, (c, so) => this.drawUI(c, so, 1));
        else s.draw(ctx, null);
      }
      this.drawParticles(ctx, false);
      this.drawBreak(ctx, t);
      this.drawVerifier(ctx, t);
      this.drawLabels(ctx);
    }
  }

  /* ------------------------------------------------------------------ 7 */
  /* Mode A: scroll-scrubbed WebP frame sequence (Meshy AI / Google Flow) */
  const NAME_OK = /^[A-Za-z0-9_][A-Za-z0-9_.-]*$/;
  function framesFromManifest(m) {
    if (!m || typeof m !== 'object') return null;
    let urls = null;
    if (Array.isArray(m.files) && m.files.length >= 8 && m.files.length <= 600 && m.files.every((f) => typeof f === 'string' && NAME_OK.test(f))) {
      urls = m.files.map((f) => 'frames/' + f);
    } else if (Number.isInteger(m.count) && m.count >= 8 && m.count <= 600 && typeof m.pattern === 'string' && /^frames\/[A-Za-z0-9_.-]*\{index\}[A-Za-z0-9_.-]*$/.test(m.pattern)) {
      urls = Array.from({ length: m.count }, (_, i) => m.pattern.replace('{index}', String(i + 1).padStart(4, '0')));
    }
    return urls;
  }
  class FrameSequence {
    constructor(urls, onUpdate) {
      this.urls = urls; this.n = urls.length; this.imgs = new Array(this.n).fill(null);
      this.loaded = 0; this.active = 0; this.next = 0; this.onUpdate = onUpdate;
      this.order = FrameSequence.priority(this.n);
      this.pump();
    }
    static priority(n) {
      const seen = new Uint8Array(n), out = [];
      const add = (i) => { i = Math.max(0, Math.min(n - 1, i)); if (!seen[i]) { seen[i] = 1; out.push(i); } };
      add(0); add(n - 1); add(n >> 1);
      [16, 8, 4, 2, 1].forEach((s) => { for (let i = 0; i < n; i += s) add(i); });
      return out;
    }
    pump() { while (this.active < 6 && this.next < this.order.length) this.load(this.order[this.next++]); }
    load(i) {
      this.active++;
      const img = new Image();
      img.decoding = 'async';
      img.onload = () => { this.imgs[i] = img; this.loaded++; this.active--; this.onUpdate(this); this.pump(); };
      img.onerror = () => { this.active--; this.pump(); };
      img.src = this.urls[i];
    }
    nearest(i) {
      if (this.imgs[i]) return this.imgs[i];
      for (let d = 1; d < this.n; d++) {
        const a = i - d, b = i + d;
        if (a >= 0 && this.imgs[a]) return this.imgs[a];
        if (b < this.n && this.imgs[b]) return this.imgs[b];
      }
      return null;
    }
  }

  /* ------------------------------------------------------------------ 8 */
  /* ScrollFrameEngine: scroll → lerped progress → canvas + captions      */
  const BEAT_EDGES = [0, 0.25, 0.55, 0.82, 1.0001];
  const KEY = [0.04, 0.42, 0.7, 0.985];      // static keyframes for reduced motion
  const SEEK = [0, 0.4, 0.69, 0.92];         // where chapter buttons land (safe inside sticky travel)
  const KEY_T = 2.4;
  const beatOf = (p) => (p < 0.25 ? 0 : p < 0.55 ? 1 : p < 0.82 ? 2 : 3);
  const CHAPTER_TEXT = ['Chapter 1 of 4: the demo looks perfect', 'Chapter 2 of 4: then your developer leaves', 'Chapter 3 of 4: the independent check', 'Chapter 4 of 4: proof before you pay'];
  const pad = (n, w) => String(n).padStart(w, '0');

  class ScrollFrameEngine {
    constructor(root) {
      this.root = root;
      this.stage = $('.sx-stage', root);
      this.canvas = $('.sx-canvas', root);
      this.ctx = this.canvas && this.canvas.getContext ? this.canvas.getContext('2d') : null;
      this.beats = $$('.sx-beat', root);
      this.chaps = $$('.sx-chap', root);
      this.range = $('.sx-scrub input[type="range"]', root);
      this.hud = $('[data-hud]', root);
      this.glowWarn = $('.sx-glow--warn', root);
      this.glowOk = $('.sx-glow--ok', root);
      this.pipe = $('[data-pipe]', root);
      this.pipeLabel = $('[data-pipe-label]', root);
      this.pipeState = $('[data-pipe-state]', root);
      this.scene = new ProceduralScene();
      this.mode = 'procedural';
      this.seq = null;
      this.w = 0; this.h = 0; this.dpr = 1; this.total = 1;
      this.target = 0; this.progress = 0; this.t = 0; this.last = 0;
      this.ptr = { x: 0, y: 0 }; this.ptrT = { x: 0, y: 0 };
      this.visible = false; this.running = false; this.pending = false; this.raf = 0;
      this.scrubbing = false; this.scrubTimer = 0;
      this.lastW = this.beats.map(() => -1);
      this.beatIdx = -1; this.hudText = ''; this.lastRange = -1;
      this.tick = this.tick.bind(this);
      this.measure();
      this.updateTarget();
      this.progress = this.target;
      this.failures = 0;
      this.bind();
      this.render(); // first paint is synchronous so captions never flash stacked
      this.stage.classList.add('is-ready');
      this.tryFrames();
    }

    measure() {
      this.total = Math.max(1, this.root.offsetHeight - this.stage.offsetHeight);
      const r = this.stage.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = Math.max(1, Math.round(r.width)), hh = Math.max(1, Math.round(r.height));
      if (!this.canvas) return;
      if (w !== this.w || hh !== this.h || dpr !== this.dpr) {
        this.w = w; this.h = hh; this.dpr = dpr;
        this.canvas.width = Math.round(w * dpr);
        this.canvas.height = Math.round(hh * dpr);
        if (this.ctx) this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      }
    }
    updateTarget() {
      const rect = this.root.getBoundingClientRect();
      this.target = clamp(-rect.top / this.total);
    }

    bind() {
      window.addEventListener('scroll', () => { this.updateTarget(); if (!this.running) this.requestFrame(); }, { passive: true });
      if ('ResizeObserver' in window) {
        new ResizeObserver(() => { this.measure(); this.updateTarget(); this.requestFrame(); }).observe(this.stage);
      } else {
        window.addEventListener('resize', () => { this.measure(); this.updateTarget(); this.requestFrame(); });
      }
      if ('IntersectionObserver' in window) {
        new IntersectionObserver((entries) => { this.visible = entries[entries.length - 1].isIntersecting; if (this.visible) this.measure(); this.sync(); }, { rootMargin: '120px 0px' }).observe(this.root);
      } else { this.visible = true; this.sync(); }
      document.addEventListener('visibilitychange', () => this.sync());
      onMq(mqReduce, () => { this.lastW.fill(-1); this.progress = this.target; this.sync(); this.requestFrame(); });
      if (window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches) {
        window.addEventListener('pointermove', (e) => {
          if (e.pointerType === 'touch') return;
          this.ptrT.x = (e.clientX / window.innerWidth - 0.5) * 2;
          this.ptrT.y = (e.clientY / window.innerHeight - 0.5) * 2;
        }, { passive: true });
      }
      this.root.addEventListener('click', (e) => {
        const b = e.target.closest('[data-seek]');
        if (!b) return;
        const i = parseInt(b.getAttribute('data-seek'), 10);
        if (i >= 0 && i < SEEK.length) this.scrollToProgress(SEEK[i], true);
      });
      if (this.range) {
        this.range.addEventListener('input', () => {
          this.scrubbing = true;
          clearTimeout(this.scrubTimer);
          this.scrubTimer = setTimeout(() => { this.scrubbing = false; }, 260);
          this.scrollToProgress(parseInt(this.range.value, 10) / 1000, false);
        });
      }
    }

    scrollToProgress(p, smoothly) {
      const top = window.scrollY + this.root.getBoundingClientRect().top;
      const y = top + p * this.total + (p > 0 ? 1 : 0);
      window.scrollTo({ top: y, behavior: smoothly && !reduced() ? 'smooth' : 'auto' });
    }

    /* animation loop runs only while the stage is on screen and motion is allowed */
    sync() {
      const want = this.visible && !document.hidden && !reduced();
      if (want && !this.running) { this.running = true; this.last = 0; this.raf = requestAnimationFrame(this.tick); }
      else if (!want && this.running) { this.running = false; cancelAnimationFrame(this.raf); }
      if (!want) this.requestFrame();
    }
    requestFrame() {
      if (this.pending) return;
      this.pending = true;
      requestAnimationFrame(() => {
        this.pending = false;
        if (this.running || !this.visible) return; // off-screen: do no canvas work at all
        this.updateTarget();
        this.progress = this.target;
        this.render();
      });
    }
    tick(now) {
      if (!this.running) return;
      this.raf = requestAnimationFrame(this.tick);
      const dt = Math.min(0.05, this.last ? (now - this.last) / 1000 : 0.016);
      this.last = now;
      this.t += dt;
      this.progress += (this.target - this.progress) * (1 - Math.exp(-dt * 8));
      if (Math.abs(this.target - this.progress) < 0.0002) this.progress = this.target;
      const k = 1 - Math.exp(-dt * 5);
      this.ptr.x += (this.ptrT.x - this.ptr.x) * k;
      this.ptr.y += (this.ptrT.y - this.ptr.y) * k;
      this.render();
    }

    render() {
      const rd = reduced();
      const bi = beatOf(this.progress);
      const P = rd ? KEY[bi] : this.progress;
      let frameIdx = 0;
      if (this.ctx && this.w) {
        try {
          if (this.mode === 'frames' && this.seq) frameIdx = this.drawSeq(P);
          else this.scene.frame(this.ctx, this.w, this.h, P, rd ? KEY_T : this.t, rd ? { x: 0, y: 0 } : this.ptr, rd);
        } catch (err) {
          // a drawing bug must never take the captions, chapters or scrubber down with it
          this.failures++;
          if (this.failures === 1 && window.console) console.error('AfterDev 3D scene error', err);
          if (this.failures >= 3) this.ctx = null;
        }
      }
      this.applyBeats(P, bi, rd);
      this.applyChrome(P, bi, frameIdx);
    }

    drawSeq(P) {
      const seq = this.seq, ctx = this.ctx;
      const idx = Math.round(P * (seq.n - 1));
      const img = seq.nearest(idx);
      ctx.clearRect(0, 0, this.w, this.h);
      if (img && img.naturalWidth) {
        const s = Math.max(this.w / img.naturalWidth, this.h / img.naturalHeight);
        const dw = img.naturalWidth * s, dh = img.naturalHeight * s;
        ctx.drawImage(img, (this.w - dw) / 2, (this.h - dh) / 2, dw, dh);
      }
      return idx;
    }

    beatWeight(i, P, rd) {
      if (rd) return beatOf(P) === i ? { o: 1, y: 0 } : { o: 0, y: 0 };
      let inn = 1, out = 1;
      if (i > 0) inn = smooth(BEAT_EDGES[i] + 0.005, BEAT_EDGES[i] + 0.045, P);
      if (i < 3) out = 1 - smooth(BEAT_EDGES[i + 1] - 0.05, BEAT_EDGES[i + 1] - 0.012, P);
      return { o: inn * out, y: (1 - inn) * 30 - (1 - out) * 30 };
    }
    applyBeats(P, bi, rd) {
      for (let i = 0; i < this.beats.length; i++) {
        const el = this.beats[i], wgt = this.beatWeight(i, P, rd);
        const key = Math.round(wgt.o * 500) * 1000 + Math.round(wgt.y) + 100;
        if (key === this.lastW[i]) continue;
        this.lastW[i] = key;
        const vis = wgt.o > 0.01;
        el.style.opacity = wgt.o.toFixed(3);
        el.style.visibility = vis ? 'visible' : 'hidden';
        el.style.transform = wgt.y ? 'translate3d(0,' + wgt.y.toFixed(1) + 'px,0)' : '';
        el.style.filter = !rd && wgt.o < 0.97 && vis ? 'blur(' + ((1 - wgt.o) * 6).toFixed(1) + 'px)' : '';
        if (vis) el.removeAttribute('aria-hidden'); else el.setAttribute('aria-hidden', 'true');
      }
    }
    applyChrome(P, bi, frameIdx) {
      if (bi !== this.beatIdx) {
        this.beatIdx = bi;
        this.chaps.forEach((c) => { if (parseInt(c.getAttribute('data-seek'), 10) === bi) c.setAttribute('aria-current', 'step'); else c.removeAttribute('aria-current'); });
        if (this.range) this.range.setAttribute('aria-valuetext', CHAPTER_TEXT[bi]);
      }
      if (this.range) {
        const v = Math.round(this.progress * 1000);
        if (v !== this.lastRange) {
          this.lastRange = v;
          if (!this.scrubbing) this.range.value = String(v);
          this.range.style.setProperty('--p', (this.progress * 100).toFixed(1) + '%');
        }
      }
      if (this.glowWarn) this.glowWarn.style.opacity = (smooth(0.25, 0.4, P) * (1 - smooth(0.82, 0.92, P))).toFixed(3);
      if (this.glowOk) this.glowOk.style.opacity = smooth(0.86, 0.96, P).toFixed(3);
      if (this.hud) {
        const txt = this.mode === 'frames' && this.seq
          ? '3D sequence · frame ' + pad(frameIdx + 1, 3) + ' / ' + pad(this.seq.n, 3)
          : 'Live 3D · chapter ' + (bi + 1) + ' / 4 · ' + pad(Math.round(this.progress * 100), 3) + '%';
        if (txt !== this.hudText) { this.hudText = txt; this.hud.textContent = txt; }
      }
    }

    async tryFrames() {
      let manifest = null;
      try {
        const res = await fetch('frames/manifest.json', { cache: 'no-cache' });
        if (!res.ok) return;
        manifest = await res.json();
      } catch (e) { return; }
      const urls = framesFromManifest(manifest);
      if (!urls) return;
      let activated = false;
      const seq = new FrameSequence(urls, (s) => {
        if (!activated && s.loaded >= Math.min(8, s.n)) { activated = true; this.activateFrames(s); }
        else if (activated) this.requestFrame();
      });
    }
    activateFrames(seq) {
      this.mode = 'frames';
      this.seq = seq;
      if (this.pipe) this.pipe.dataset.mode = 'frames';
      if (this.pipeLabel) this.pipeLabel.textContent = 'Frame sequence live · ' + seq.n + ' frames';
      if (this.pipeState) this.pipeState.textContent = 'Mode A · scroll-scrubbed frames from frames/manifest.json';
      if (this.hud) { this.hud.dataset.mode = 'frames'; this.hudText = ''; }
      this.requestFrame();
    }
  }

  /* ------------------------------------------------------------------ 9 */
  /* Boot                                                                 */
  function boot() {
    initNav();
    initReveal();
    initCounters();
    initTiles();
    initSim();
    const root = $('[data-engine]');
    if (root) {
      try { new ScrollFrameEngine(root); }
      catch (err) { root.classList.add('sx-engine-failed'); if (window.console) console.error('AfterDev stage failed to start', err); }
    }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
