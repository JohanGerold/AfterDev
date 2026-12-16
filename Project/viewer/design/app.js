/* ==========================================================================
   AfterDev · UI design prototype · app.js
   Zero dependencies. Static. Synthetic data only.

   Security rule for this file: nothing imported or user-typed is ever parsed
   as HTML (no HTML-string APIs are used anywhere). All DOM is built with
   createElement + textContent via the h() helper below. href is only
   accepted for fixed same-folder .html targets and in-page anchors.
   ========================================================================== */
(function () {
  'use strict';

  /* ------------------------------------------------------------------ 0 */
  /* Small utilities                                                      */
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const SAFE_HREF = /^(?:[A-Za-z0-9_-]+\.html(?:\?[A-Za-z0-9=&._-]*)?(?:#[A-Za-z0-9_-]*)?|#[A-Za-z0-9_-]+)$/;

  function append(el, kids) {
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
        else if (k === 'dataset') { for (const [dk, dv] of Object.entries(v)) el.dataset[dk] = String(dv); }
        else if (k === 'vars') { for (const [vk, vv] of Object.entries(v)) el.style.setProperty(vk, String(vv)); }
        else if (k === 'href') { if (typeof v === 'string' && SAFE_HREF.test(v)) el.setAttribute('href', v); }
        else if (/^on/i.test(k)) { if (typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v); }
        else if (v === true) el.setAttribute(k, '');
        else el.setAttribute(k, String(v));
      }
    }
    return append(el, kids);
  }

  const store = {
    get(k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { sessionStorage.setItem(k, v); } catch (e) { /* ignore */ } },
    del(k) { try { sessionStorage.removeItem(k); } catch (e) { /* ignore */ } }
  };

  let liveTimer = 0;
  function announce(msg) {
    const live = $('#sr-live');
    if (!live) return;
    live.textContent = '';
    clearTimeout(liveTimer);
    liveTimer = setTimeout(() => { live.textContent = msg; }, 40);
  }

  async function copyText(text, btn) {
    let ok = false;
    try {
      if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); ok = true; }
    } catch (e) { ok = false; }
    if (!ok) {
      const ta = h('textarea', { class: 'visually-hidden', 'aria-hidden': 'true', tabindex: '-1' });
      ta.value = text;
      document.body.append(ta);
      ta.select();
      try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
      ta.remove();
      if (btn) btn.focus();
    }
    announce(ok ? 'Copied to clipboard.' : 'Copy failed. Select the text and copy it manually.');
    if (btn) {
      const old = btn.dataset.label || btn.textContent;
      btn.dataset.label = old;
      btn.textContent = ok ? 'Copied' : 'Copy failed';
      setTimeout(() => { btn.textContent = old; }, 1500);
    }
  }

  /* deterministic placeholder generators (never presented as measurements) */
  function seedFrom(str) {
    let a = 1779033703 ^ str.length;
    for (let i = 0; i < str.length; i++) { a = Math.imul(a ^ str.charCodeAt(i), 3432918353); a = (a << 13) | (a >>> 19); }
    return function () {
      a = Math.imul(a ^ (a >>> 16), 2246822507);
      a = Math.imul(a ^ (a >>> 13), 3266489909);
      return ((a ^= a >>> 16) >>> 0);
    };
  }
  function rng(str) {
    let a = seedFrom(str)();
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function fakeHex(seed, n) {
    const next = seedFrom(String(seed));
    let s = '';
    while (s.length < n) s += next().toString(16).padStart(8, '0');
    return s.slice(0, n);
  }
  async function sha256Hex(str) {
    if (window.crypto && crypto.subtle && typeof crypto.subtle.digest === 'function') {
      try {
        const buf = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(str));
        return { hex: Array.from(new Uint8Array(buf), (b) => b.toString(16).padStart(2, '0')).join(''), real: true };
      } catch (e) { /* fall through */ }
    }
    return { hex: fakeHex(str, 64), real: false };
  }
  const short = (d) => (d.length > 24 ? d.slice(0, 15) + '…' + d.slice(-6) : d);
  const shortHex = (x) => x.slice(0, 8) + '…' + x.slice(-6);
  const canon = (o) => JSON.stringify(o, Object.keys(o).sort());
  const fmtUtc = (d) => d.toISOString().replace(/\.\d{3}Z$/, 'Z');

  /* ------------------------------------------------------------------ 1 */
  /* Navigation: active link + mobile menu                                */
  function initNav() {
    const page = document.body.dataset.page;
    $$('.site-nav a').forEach((a) => {
      if (a.dataset.nav === page) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    });
    const btn = $('.nav-toggle');
    const nav = $('#site-nav');
    if (!btn || !nav) return;
    const set = (open) => {
      nav.classList.toggle('is-open', open);
      btn.setAttribute('aria-expanded', String(open));
      btn.textContent = open ? 'Close' : 'Menu';
    };
    btn.addEventListener('click', () => set(btn.getAttribute('aria-expanded') !== 'true'));
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && btn.getAttribute('aria-expanded') === 'true') { set(false); btn.focus(); }
    });
    document.addEventListener('click', (e) => {
      if (btn.getAttribute('aria-expanded') === 'true' && !nav.contains(e.target) && !btn.contains(e.target)) set(false);
    });
    if (window.matchMedia) {
      const mq = window.matchMedia('(min-width: 1241px)');
      const onChange = (ev) => { if (ev.matches) set(false); };
      if (mq.addEventListener) mq.addEventListener('change', onChange);
    }
  }

  function initGlobal() {
    document.addEventListener('click', (e) => {
      const b = e.target.closest('[data-copy]');
      if (b) copyText(b.dataset.copy, b);
    });
    // print: open every drawer so nothing is hidden on paper, then restore.
    let opened = [];
    window.addEventListener('beforeprint', () => {
      opened = $$('details:not([open])');
      opened.forEach((d) => d.setAttribute('open', ''));
    });
    window.addEventListener('afterprint', () => { opened.forEach((d) => d.removeAttribute('open')); opened = []; });
  }

  /* ------------------------------------------------------------------ 2 */
  /* Strict JSON reader + v1.0 validator (client-side, text only)         */
  const MAX_FILE_BYTES = 256 * 1024;
  const RE_ID = /^[A-Za-z0-9_.-]{1,100}$/;
  const RE_SHA = /^sha256:[0-9a-f]{64}$/;
  const RE_UTC = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?Z$/;
  const TOP_KEYS = ['schemaVersion', 'mode', 'pairId', 'criterion', 'revision', 'artifact', 'plan', 'environment', 'startedUtc', 'windowSeconds', 'baseline', 'clientOnly', 'comparison', 'limitations'];
  const SIDE_KEYS = ['correlationId', 'profileDigest', 'outcome', 'observerHealthy', 'reason', 'evidenceIds'];
  const OUTCOMES = ['PASS', 'FAIL', 'BLOCKED'];
  const COMPARISONS = ['BOTH_PASS', 'CLIENT_GAP', 'REVERSE_GAP', 'BOTH_FAIL', 'INCONCLUSIVE'];
  const isObj = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);

  function deriveComparison(b, c) {
    if (b === 'PASS' && c === 'PASS') return 'BOTH_PASS';
    if (b === 'PASS' && c === 'FAIL') return 'CLIENT_GAP';
    if (b === 'FAIL' && c === 'PASS') return 'REVERSE_GAP';
    if (b === 'FAIL' && c === 'FAIL') return 'BOTH_FAIL';
    return 'INCONCLUSIVE';
  }

  function lineCol(src, pos) {
    let line = 1, col = 1;
    for (let i = 0; i < Math.min(pos, src.length); i++) { if (src[i] === '\n') { line++; col = 1; } else col++; }
    return { line, col };
  }

  /** Strict JSON: rejects BOM, duplicate keys, NaN/Infinity, trailing text, raw control chars, unsafe integers. */
  function strictParse(src) {
    const issues = [];
    const nums = Object.create(null);
    if (src.charCodeAt(0) === 0xFEFF) {
      issues.push({ level: 'error', code: 'BOM', path: '$', message: 'The file starts with a byte-order mark (BOM). The contract requires UTF-8 without BOM, and other parsers reject it.' });
      return { ok: false, issues };
    }
    let i = 0;
    const fail = (msg) => { const e = new Error(msg); e.pos = i; throw e; };
    const ws = () => { while (i < src.length) { const c = src.charCodeAt(i); if (c === 32 || c === 9 || c === 10 || c === 13) i++; else break; } };
    const NUM = /-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/y;
    const ESC = { '"': '"', '\\': '\\', '/': '/', b: '\b', f: '\f', n: '\n', r: '\r', t: '\t' };

    function parseString() {
      i++;
      let out = '';
      for (;;) {
        if (i >= src.length) fail('Unterminated string');
        const ch = src[i];
        const code = src.charCodeAt(i);
        if (ch === '"') { i++; return out; }
        if (code < 0x20) fail('Unescaped control character inside a string');
        if (ch === '\\') {
          i++;
          const e = src[i];
          if (e === 'u') {
            const hex = src.slice(i + 1, i + 5);
            if (!/^[0-9a-fA-F]{4}$/.test(hex)) fail('Invalid \\u escape');
            const cp = parseInt(hex, 16);
            i += 5;
            if (cp >= 0xD800 && cp <= 0xDBFF) {
              if (src[i] !== '\\' || src[i + 1] !== 'u') fail('Lone high UTF-16 surrogate');
              const loHex = src.slice(i + 2, i + 6);
              if (!/^[0-9a-fA-F]{4}$/.test(loHex)) fail('Invalid low surrogate \\u escape');
              const lo = parseInt(loHex, 16);
              if (lo < 0xDC00 || lo > 0xDFFF) fail('High surrogate not followed by low surrogate');
              out += String.fromCharCode(cp, lo);
              i += 6;
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
              fail('Lone low UTF-16 surrogate');
            } else {
              out += String.fromCharCode(cp);
            }
          } else {
            if (e === undefined || !Object.prototype.hasOwnProperty.call(ESC, e)) fail('Invalid escape sequence');
            out += ESC[e];
            i++;
          }
        } else { out += ch; i++; }
      }
    }
    function parseNumber(path) {
      NUM.lastIndex = i;
      const m = NUM.exec(src);
      if (!m) fail('Invalid number');
      const tok = m[0];
      i += tok.length;
      nums[path] = tok;
      const n = Number(tok);
      if (/^-?\d+$/.test(tok) && !Number.isSafeInteger(n)) {
        issues.push({ level: 'error', code: 'UNSAFE_INTEGER', path, message: 'Integer ' + tok + ' is outside ±(2^53−1). JavaScript would silently round it.' });
      }
      return n;
    }
    function parseValue(path, depth) {
      if (depth > 32) fail('Nesting is too deep');
      ws();
      const c = src[i];
      if (c === undefined) fail('Unexpected end of file');
      if (c === '{') return parseObject(path, depth);
      if (c === '[') return parseArray(path, depth);
      if (c === '"') return parseString();
      if (src.startsWith('NaN', i) || src.startsWith('Infinity', i) || src.startsWith('-Infinity', i) || src.startsWith('-NaN', i)) fail('NaN and Infinity are not valid JSON numbers');
      if (c === '-' || (c >= '0' && c <= '9')) return parseNumber(path);
      if (src.startsWith('true', i)) { i += 4; return true; }
      if (src.startsWith('false', i)) { i += 5; return false; }
      if (src.startsWith('null', i)) { i += 4; return null; }
      fail('Unexpected character');
    }
    function parseObject(path, depth) {
      i++;
      const o = Object.create(null);
      const seen = new Set();
      ws();
      if (src[i] === '}') { i++; return o; }
      for (;;) {
        ws();
        if (src[i] !== '"') fail('Expected a property name in double quotes');
        const key = parseString();
        ws();
        if (src[i] !== ':') fail('Expected ":" after the property name');
        i++;
        const childPath = path + '.' + key;
        const val = parseValue(childPath, depth + 1);
        if (seen.has(key)) {
          issues.push({ level: 'error', code: 'DUPLICATE_KEY', path: childPath, message: 'Property "' + key + '" appears more than once. Python and JavaScript would each silently keep only one value.' });
        }
        seen.add(key);
        o[key] = val;
        ws();
        if (src[i] === ',') { i++; continue; }
        if (src[i] === '}') { i++; return o; }
        fail('Expected "," or "}"');
      }
    }
    function parseArray(path, depth) {
      i++;
      const a = [];
      ws();
      if (src[i] === ']') { i++; return a; }
      for (;;) {
        a.push(parseValue(path + '[' + a.length + ']', depth + 1));
        ws();
        if (src[i] === ',') { i++; continue; }
        if (src[i] === ']') { i++; return a; }
        fail('Expected "," or "]"');
      }
    }

    try {
      ws();
      const value = parseValue('$', 0);
      ws();
      if (i < src.length) fail('Unexpected content after the end of the JSON document');
      return { ok: true, value, nums, issues };
    } catch (e) {
      const lc = lineCol(src, e.pos == null ? i : e.pos);
      issues.push({ level: 'error', code: 'SYNTAX', path: '$', message: e.message + ' (line ' + lc.line + ', column ' + lc.col + ').' });
      return { ok: false, issues };
    }
  }

  const cpLen = (s) => Array.from(s).length;

  /** v1.0 format rules + the consistency rules the viewer recomputes itself. */
  function validatePair(v, nums) {
    const out = [];
    const E = (code, path, message) => out.push({ level: 'error', code, path, message });
    const Wn = (code, path, message) => out.push({ level: 'warning', code, path, message });
    if (!isObj(v)) { E('NOT_OBJECT', '$', 'The top level must be a JSON object.'); return out; }

    const keyCheck = (o, allowed, path) => {
      allowed.forEach((k) => { if (!(k in o)) E('MISSING_KEY', path + '.' + k, 'Required property "' + k + '" is missing.'); });
      Object.keys(o).forEach((k) => { if (!allowed.includes(k)) E('UNKNOWN_KEY', path + '.' + k, 'Unknown property "' + k + '". The v1.0 contract forbids additional properties.'); });
    };
    const idCheck = (val, path, label) => {
      if (typeof val !== 'string') { E('TYPE', path, label + ' must be a string.'); return false; }
      if (/[\u0000-\u001f\u007f]/.test(val)) {
        E('ID_CONTROL_CHAR', path, label + ' contains a control character or line break (' + JSON.stringify(val) + '). Python’s "$" accepts a trailing newline; this viewer does not.');
        return false;
      }
      if (!RE_ID.test(val)) { E('ID_PATTERN', path, label + ' must match [A-Za-z0-9_.-]{1,100}.'); return false; }
      return true;
    };
    const shaCheck = (val, path, label) => {
      if (typeof val !== 'string' || !RE_SHA.test(val)) { E('DIGEST', path, label + ' must look like sha256: followed by 64 lowercase hex characters.'); return false; }
      return true;
    };
    const textCheck = (val, path, label) => {
      if (typeof val !== 'string') { E('TYPE', path, label + ' must be a string.'); return false; }
      if (!/\S/.test(val)) { E('EMPTY_TEXT', path, label + ' must contain visible text.'); return false; }
      if (cpLen(val) > 1024) { E('TOO_LONG', path, label + ' is longer than 1024 characters.'); return false; }
      return true;
    };

    keyCheck(v, TOP_KEYS, '$');
    if ('schemaVersion' in v && v.schemaVersion !== '1.0') E('SCHEMA_VERSION', '$.schemaVersion', 'schemaVersion must be exactly "1.0".');
    if ('mode' in v && v.mode !== 'simulation' && v.mode !== 'local_fixture') E('MODE', '$.mode', 'mode must be "simulation" or "local_fixture".');
    ['pairId', 'criterion', 'revision'].forEach((k) => { if (k in v) idCheck(v[k], '$.' + k, k); });
    ['artifact', 'plan', 'environment'].forEach((k) => { if (k in v) shaCheck(v[k], '$.' + k, k); });

    if ('startedUtc' in v) {
      const s = v.startedUtc;
      const m = typeof s === 'string' ? RE_UTC.exec(s) : null;
      if (!m) E('DATETIME', '$.startedUtc', 'startedUtc must be an RFC 3339 UTC timestamp ending in Z, for example 2026-12-15T10:01:00Z.');
      else {
        const [y, mo, d, hh, mm, ss] = m.slice(1, 7).map(Number);
        const dt = new Date(Date.UTC(y, mo - 1, d, hh, mm, ss));
        if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== mo - 1 || dt.getUTCDate() !== d || hh > 23 || mm > 59 || ss > 59) {
          E('DATETIME', '$.startedUtc', 'startedUtc is not a real calendar date and time.');
        }
      }
    }
    if ('windowSeconds' in v) {
      const w = v.windowSeconds;
      if (typeof w !== 'number' || !Number.isInteger(w)) E('TYPE', '$.windowSeconds', 'windowSeconds must be an integer.');
      else if (w < 1) E('RANGE', '$.windowSeconds', 'windowSeconds must be at least 1.');
      else {
        const tok = nums && nums['$.windowSeconds'];
        if (tok && !/^[1-9]\d*$/.test(tok) && Number.isSafeInteger(w)) E('INTEGER_TOKEN', '$.windowSeconds', 'Written as ' + tok + '. The contract requires an integer token (5, not 5.0 or 5e0).');
      }
    }
    if ('comparison' in v && !COMPARISONS.includes(v.comparison)) E('COMPARISON_ENUM', '$.comparison', 'comparison must be one of ' + COMPARISONS.join(', ') + '.');

    if ('limitations' in v) {
      const l = v.limitations;
      if (!Array.isArray(l) || l.length < 1) E('LIMITATIONS', '$.limitations', 'limitations must be a non-empty array of strings.');
      else {
        l.forEach((x, i) => textCheck(x, '$.limitations[' + i + ']', 'limitation'));
        if (new Set(l).size !== l.length) E('LIMITATIONS_UNIQUE', '$.limitations', 'limitations must not repeat an entry.');
      }
    }

    const sides = {};
    [['baseline', 'baseline'], ['clientOnly', 'clientOnly']].forEach(([key]) => {
      const s = v[key];
      const path = '$.' + key;
      if (!(key in v)) return;
      if (!isObj(s)) { E('TYPE', path, key + ' must be an object.'); return; }
      keyCheck(s, SIDE_KEYS, path);
      const info = {};
      if ('correlationId' in s && idCheck(s.correlationId, path + '.correlationId', 'correlationId')) info.cid = s.correlationId;
      if ('profileDigest' in s && shaCheck(s.profileDigest, path + '.profileDigest', 'profileDigest')) info.pd = s.profileDigest;
      if ('outcome' in s) {
        if (!OUTCOMES.includes(s.outcome)) E('OUTCOME', path + '.outcome', 'outcome must be PASS, FAIL or BLOCKED.');
        else info.outcome = s.outcome;
      }
      if ('observerHealthy' in s) {
        if (typeof s.observerHealthy !== 'boolean') E('TYPE', path + '.observerHealthy', 'observerHealthy must be true or false.');
        else info.healthy = s.observerHealthy;
      }
      if ('reason' in s) textCheck(s.reason, path + '.reason', 'reason');
      if ('evidenceIds' in s) {
        const ev = s.evidenceIds;
        if (!Array.isArray(ev) || ev.length < 1) E('EVIDENCE_IDS', path + '.evidenceIds', 'evidenceIds must be a non-empty array.');
        else {
          const good = ev.map((x, i) => idCheck(x, path + '.evidenceIds[' + i + ']', 'evidence ID')).every(Boolean);
          if (new Set(ev).size !== ev.length) E('EVIDENCE_UNIQUE', path + '.evidenceIds', 'evidenceIds must not repeat an entry.');
          else if (good) info.ev = ev;
        }
      }
      sides[key] = info;
    });

    const b = sides.baseline || {};
    const c = sides.clientOnly || {};
    if (b.cid && c.cid && b.cid === c.cid) E('SAME_CORRELATION', '$.clientOnly.correlationId', 'Both profiles share the correlationId "' + b.cid + '". Each profile needs its own.');
    if (b.pd && c.pd && b.pd === c.pd) E('SAME_PROFILE', '$.clientOnly.profileDigest', 'Both profiles share one profileDigest. Two different resource sets cannot hash alike.');
    if (b.ev && c.ev) {
      const shared = b.ev.filter((x) => c.ev.includes(x));
      if (shared.length) E('SHARED_EVIDENCE', '$.evidenceIds', 'Both sides cite the same evidence ID (' + shared.join(', ') + '). Evidence must be disjoint per side.');
    }
    [['baseline', b], ['clientOnly', c]].forEach(([key, s]) => {
      if (s.healthy === false && s.outcome && s.outcome !== 'BLOCKED') {
        E('UNHEALTHY_OBSERVER', '$.' + key + '.outcome', 'Observer is unhealthy but the outcome is ' + s.outcome + '. An unavailable observer must block the check (BLOCKED).');
      }
    });
    if (b.outcome && c.outcome && COMPARISONS.includes(v.comparison)) {
      const expected = deriveComparison(b.outcome, c.outcome);
      if (expected !== v.comparison) E('COMPARISON_MISMATCH', '$.comparison', 'The file states ' + v.comparison + ', but recomputing from the two sides (' + b.outcome + ' / ' + c.outcome + ') gives ' + expected + '.');
    }

    // registry windowSeconds enforcement (matches C1 truth-tables/criteria-truth-tables.json)
    const WINDOW_BINDINGS = {
      'R-01:v1': 1,
      'R-01-restart:v1': 1,
      'R-02:v1': 120,
      'R-02:demo-v1': 5,
      'R-02-demo:v1': 5,
      'R-02-confirm:v1': 120,
      'R-02-fc:v1': 120,
      'R-05a:v1': 1,
      'R-05b:v1': 1,
      'R-05c:v1': 120
    };
    if (v.mode === 'local_fixture') Wn('SUMMARY_ONLY', '$.mode', 'A local_fixture pair with no ledger attached is shown as SUMMARY ONLY. Its digests are unverified.');
    if (typeof v.windowSeconds === 'number' && typeof v.criterion === 'string' && typeof v.revision === 'string') {
      const expectedW = WINDOW_BINDINGS[v.criterion + ':' + v.revision];
      if (expectedW !== undefined && v.windowSeconds !== expectedW) {
        E('WINDOW_REVISION', '$.windowSeconds', 'Criterion ' + v.criterion + ' ' + v.revision + ' requires windowSeconds=' + expectedW + '; got ' + v.windowSeconds + '.');
      }
    }
    return out;
  }

  /** text -> {ok, pair, issues} */
  function analyze(text) {
    const parsed = strictParse(text);
    const issues = parsed.issues.slice();
    if (!parsed.ok) return { ok: false, pair: null, issues };
    issues.push(...validatePair(parsed.value, parsed.nums));
    const bad = issues.some((x) => x.level === 'error');
    return { ok: !bad, pair: bad ? null : parsed.value, issues };
  }

  async function readFileText(file) {
    if (file.size > MAX_FILE_BYTES) return { error: { level: 'error', code: 'FILE_TOO_LARGE', path: '$', message: 'File is ' + Math.round(file.size / 1024) + ' KB. This viewer reads at most 256 KB per file.' } };
    try {
      const buf = await file.arrayBuffer();
      const text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(buf);
      return { text };
    } catch (e) {
      return { error: { level: 'error', code: 'ENCODING', path: '$', message: 'The file is not valid UTF-8 text.' } };
    }
  }

  /* ------------------------------------------------------------------ 3 */
  /* Synthetic scenarios (mirrors Project/examples 01, 02, 05, 08, 09)   */
  const DIG = {
    artifact: 'sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196',
    plan: 'sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354',
    environment: 'sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5',
    baseline: 'sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24',
    client: 'sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d'
  };
  const LIMIT_SIM = 'Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.';
  const REASON = {
    PASS: 'One matching receipt during the complete five-second simulated window.',
    FAIL: 'No matching receipt during the five-second simulated window with a healthy observer.',
    BLOCKED: 'Independent reader unavailable. Receipt count unknown.'
  };
  function mkPair(n, b, c) {
    const side = (role, o) => ({
      correlationId: 'ord-' + n + '-' + role,
      profileDigest: role === 'baseline' ? DIG.baseline : DIG.client,
      outcome: o,
      observerHealthy: o !== 'BLOCKED',
      reason: REASON[o],
      evidenceIds: ['sim-' + n + '-' + role]
    });
    return {
      schemaVersion: '1.0', mode: 'simulation', pairId: 'pair-' + n, criterion: 'R-02', revision: 'demo-v1',
      artifact: DIG.artifact, plan: DIG.plan, environment: DIG.environment,
      startedUtc: '2026-12-15T10:0' + n + ':00Z', windowSeconds: 5,
      baseline: side('baseline', b), clientOnly: side('client', c),
      comparison: deriveComparison(b, c), limitations: [LIMIT_SIM]
    };
  }
  const EXAMPLE_FILE = { 'pair-1': '01-pass-pass.json', 'pair-2': '02-pass-fail.json', 'pair-5': '05-blocked-blocked.json', 'pair-8': '08-blocked-fail.json', 'pair-9': '09-blocked-pass.json' };
  const SCENARIOS = [
    { key: 'client-gap', title: '02 · CLIENT_GAP', sub: 'Client-only copy lost the outcome', pair: mkPair(2, 'PASS', 'FAIL') },
    { key: 'both-pass', title: '01 · BOTH_PASS', sub: 'Both copies passed the 5 s rehearsal', pair: mkPair(1, 'PASS', 'PASS') },
    { key: 'client-failed', title: '08 · INCONCLUSIVE', sub: 'CLIENT-ONLY FAILED · baseline blocked', pair: mkPair(8, 'BLOCKED', 'FAIL') },
    { key: 'client-passed', title: '09 · INCONCLUSIVE', sub: 'CLIENT-ONLY PASSED · baseline blocked', pair: mkPair(9, 'BLOCKED', 'PASS') },
    { key: 'blocked', title: '05 · BLOCKED / BLOCKED', sub: 'Neither side could be observed', pair: mkPair(5, 'BLOCKED', 'BLOCKED') },
    { key: 'quarantine', title: 'MALFORMED IMPORT', sub: 'Quarantined · no verdict derived', quarantine: true }
  ];
  const DEFAULT_KEY = 'client-gap';

  // Deliberately broken file used by the quarantine scenario. It is run through the real validator.
  const QUARANTINE_NAME = 'pair-7-export.json';
  const QUARANTINE_SOURCE = String.raw`{
  "schemaVersion": "1.0",
  "mode": "local_fixture",
  "pairId": "pair-7",
  "criterion": "R-02",
  "revision": "demo-v1",
  "artifact": "sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196",
  "plan": "sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354",
  "environment": "sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5",
  "startedUtc": "2026-12-15T10:07:00Z",
  "windowSeconds": 5.0,
  "baseline": {
    "correlationId": "ord-7-baseline\n",
    "profileDigest": "sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24",
    "outcome": "PASS",
    "outcome": "FAIL",
    "observerHealthy": false,
    "reason": "Independent reader unavailable. Receipt count unknown.",
    "evidenceIds": ["loc-7-shared"]
  },
  "clientOnly": {
    "correlationId": "ord-7-client",
    "profileDigest": "sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d",
    "outcome": "PASS",
    "observerHealthy": true,
    "reason": "One matching receipt during the complete five-second window.",
    "evidenceIds": ["loc-7-shared"]
  },
  "comparison": "BOTH_PASS",
  "limitations": ["Local fixture export. No ledger attached."]
}
`;

  /* active scenario resolution (shared across pages 3, 4, 5) */
  function loadImported() {
    const raw = store.get('afterdev.imported');
    if (!raw) return null;
    try {
      const o = JSON.parse(raw);
      if (o && typeof o.name === 'string' && typeof o.text === 'string') return o;
    } catch (e) { /* ignore */ }
    return null;
  }
  function saveImported(name, text, error) { store.set('afterdev.imported', JSON.stringify({ name, text: text || '', error: error || null })); }
  /** analyze a stored import; a read error stored at import time wins over re-parsing */
  function analyzeImported(imp) {
    if (imp.error && typeof imp.error.message === 'string') {
      return { ok: false, pair: null, issues: [{ level: 'error', code: String(imp.error.code || 'READ_ERROR'), path: '$', message: imp.error.message }] };
    }
    return analyze(imp.text);
  }

  function scenarioList(includeImported) {
    const list = SCENARIOS.map((s) => ({ key: s.key, title: s.title, sub: s.sub }));
    const imp = includeImported ? loadImported() : null;
    if (imp) {
      const res = analyzeImported(imp);
      list.push({ key: 'imported', title: 'IMPORTED FILE', sub: (res.ok ? 'Valid v1.0 · ' : 'Quarantined · ') + imp.name });
    }
    return list;
  }
  let chosenKey = null; // set when the user picks a scenario on this page; beats the URL, which may not be rewritable on file://
  function getActiveKey(includeImported) {
    const valid = scenarioList(includeImported).map((s) => s.key);
    let key = chosenKey;
    if (!key) {
      try { key = new URLSearchParams(location.search).get('s'); } catch (e) { key = null; }
      if (key && valid.includes(key)) store.set('afterdev.scenario', key);
    }
    if (!key || !valid.includes(key)) key = store.get('afterdev.scenario');
    if (!key || !valid.includes(key)) key = DEFAULT_KEY;
    return key;
  }
  function setActiveKey(key) {
    chosenKey = key;
    store.set('afterdev.scenario', key);
    try {
      const u = new URL(location.href);
      u.searchParams.set('s', key);
      history.replaceState(null, '', u.pathname.split('/').pop() + u.search + u.hash);
    } catch (e) { /* file:// may refuse; sessionStorage still carries the choice */ }
  }
  function getActive(key) {
    if (key === 'imported') {
      const imp = loadImported();
      if (imp) {
        const res = analyzeImported(imp);
        if (res.ok) return { key, kind: 'imported', pair: res.pair, name: imp.name, issues: res.issues, synthetic: false };
        return { key, kind: 'quarantine', name: imp.name, issues: res.issues, synthetic: false };
      }
    }
    const sc = SCENARIOS.find((s) => s.key === key) || SCENARIOS[0];
    if (sc.quarantine) {
      const res = analyze(QUARANTINE_SOURCE);
      return { key: sc.key, kind: 'quarantine', name: QUARANTINE_NAME, issues: res.issues, synthetic: true };
    }
    return { key: sc.key, kind: 'builtin', pair: sc.pair, name: EXAMPLE_FILE[sc.pair.pairId], issues: [], synthetic: true };
  }

  function mountSwitcher(host, opts) {
    if (!host) return;
    const includeImported = !(opts && opts.includeImported === false);
    host.replaceChildren();
    const active = getActiveKey(includeImported);
    const list = scenarioList(includeImported);
    const fs = h('fieldset', { class: 'switcher' },
      h('legend', {}, 'Scenario · synthetic cases'),
      h('div', { class: 'opts' }, list.map((s) => h('label', { class: 'opt' },
        h('input', { type: 'radio', name: 'scenario', value: s.key, checked: s.key === active }),
        h('span', { class: 'opt-body' },
          h('span', { class: 'opt-title' }, s.title),
          h('span', { class: 'opt-sub' }, s.sub))))));
    fs.addEventListener('change', (e) => {
      if (e.target && e.target.name === 'scenario') {
        setActiveKey(e.target.value);
        if (opts && typeof opts.onChange === 'function') opts.onChange(e.target.value);
      }
    });
    host.append(fs);
  }

  /* ------------------------------------------------------------------ 4 */
  /* Shared presentation helpers                                          */
  const outcomeTone = (o) => (o === 'PASS' ? 'pass' : o === 'FAIL' ? 'fail' : 'warn');
  const compTone = (c) => ({ BOTH_PASS: 'pass', CLIENT_GAP: 'fail', REVERSE_GAP: 'warn', BOTH_FAIL: 'fail', INCONCLUSIVE: 'warn' }[c] || 'sim');
  const pill = (text, tone, extra) => h('span', { class: 'pill pill--' + (tone || 'plain') + (extra ? ' ' + extra : '') }, text);
  const outcomePill = (o, extra) => pill(o, outcomeTone(o), extra);

  const TIERS = [
    { name: 'SIMULATION', desc: 'Synthetic or rehearsed data. Nothing real was observed.' },
    { name: 'SUMMARY ONLY', desc: 'A local_fixture pair with no linked ledger. Digests unverified.' },
    { name: 'LEDGER-CONSISTENT', desc: 'Pair, ledger and raw segment hashes agree. Same-producer consistency only.' },
    { name: 'REVIEWED', desc: 'A named human reviewer recorded identity, scope and a review record.' }
  ];
  const tierPill = (i, extra) => pill(TIERS[i].name, i === 3 ? 'review' : 'sim', extra);
  function ladder(current) {
    return h('ol', { class: 'ladder', 'aria-label': 'Provenance ladder, four tiers' }, TIERS.map((t, i) =>
      h('li', { dataset: { state: i === current ? 'current' : i < current ? 'reached' : 'locked' }, 'aria-current': i === current ? 'true' : null },
        h('b', {}, t.name), h('span', {}, t.desc))));
  }
  function tierFromPair(pair) { return pair && pair.mode === 'local_fixture' ? 1 : 0; }

  function kv(rows) {
    return h('dl', { class: 'kv' }, rows.filter(Boolean).map(([k, v]) => h('div', {}, h('dt', {}, k), h('dd', {}, v))));
  }
  function simpleTable(caption, headers, rows, cls) {
    return h('div', { class: 'table-wrap' + (cls ? ' ' + cls : '') },
      h('table', {},
        caption ? h('caption', {}, caption) : null,
        h('thead', {}, h('tr', {}, headers.map((x) => h('th', { scope: 'col' }, x)))),
        h('tbody', {}, rows.map((r) => h('tr', {}, r.map((cell, i) => (i === 0 ? h('th', { scope: 'row' }, cell) : h('td', {}, cell))))))));
  }
  function errorList(issues) {
    return h('ul', { class: 'err-list' }, issues.map((x) => h('li', { class: x.level === 'warning' ? 'warn-li' : '' },
      h('span', { class: 'code-tag' }, (x.level === 'warning' ? 'Advisory · ' : '') + x.code),
      h('span', { class: 'msg' }, x.message),
      h('span', { class: 'path' }, x.path))));
  }
  function quarantineBanner(name, issues, heading) {
    const errs = issues.filter((x) => x.level === 'error');
    const warns = issues.filter((x) => x.level === 'warning');
    return h('div', { class: 'banner-quarantine', role: 'alert' },
      h('div', { class: 'q-ico', 'aria-hidden': 'true' }, '!'),
      h('div', {},
        h('h2', {}, heading || 'Quarantined: not shown as evidence'),
        h('p', {}, 'The file ', h('code', {}, name), ' failed ' + errs.length + ' check' + (errs.length === 1 ? '' : 's') + '. Nothing in it is displayed as a result, no verdict is derived from it, and it is kept out of history.'),
        errorList(errs.concat(warns))));
  }

  /* ------------------------------------------------------------------ 5 */
  /* Plain-language description of a pair (Result semantics chapter)     */
  function describe(pair) {
    const b = pair.baseline, c = pair.clientOnly, cmp = pair.comparison;
    const demo = /^demo/.test(pair.revision);
    const anyBlocked = b.outcome === 'BLOCKED' || c.outcome === 'BLOCKED';
    const d = { badges: [], who: [], untested: [] };

    if (cmp === 'CLIENT_GAP') {
      d.answer = 'Not in this rehearsal.';
      d.verdict = 'With agency access, one matching receipt reached the test inbox. With the client’s own resources only, none arrived while the independent reader was healthy.';
      d.permissible = 'The tested client-only profile lost the outcome. Investigate the differing resource set.';
      d.readiness = { tone: 'fail', icon: '✕', main: 'Not ready for handover', sub: 'R-02 shows a client-only gap. Treat it as a repair request: this report cannot say why, and says nothing about anyone’s intent.' };
      d.who = [
        ['Agency developer', 'Review which agency-held resource the receipt path depends on (sender account, routing, credentials) and propose a client-owned replacement.'],
        ['Client administrator', 'Confirm the client’s own sender account is connected and allowed to send in this environment.'],
        ['Reviewer', 'Rerun the pair after any change. This result stays on the record; a retest is added beside it.']
      ];
    } else if (cmp === 'BOTH_PASS') {
      d.answer = demo ? 'Yes — in this 5-second rehearsal.' : 'Yes — in this recorded run.';
      d.verdict = 'Both copies delivered exactly one matching receipt to their own test inbox within the observation window.';
      d.permissible = 'Both profiles met this criterion in the recorded run.';
      d.readiness = { tone: 'warn', icon: '!', main: 'Rehearsal passed · not an all-clear', sub: (demo ? 'Only the 5-second demo revision ran. ' : '') + 'R-01, R-03 and R-04' + (demo ? ', and R-02 v1 (120 s),' : '') + ' have no fresh evidence in this report.', chip: ['R-02 · BOTH PASSED', 'pass'] };
      d.who = [
        ['Reviewer', 'Schedule the 120-second R-02 v1 run and the remaining criteria against the final handover build.'],
        ['Authorized client', 'Nothing to decide yet. Acceptance waits for complete, fresh evidence.']
      ];
    } else if (cmp === 'REVERSE_GAP') {
      d.answer = 'Unexpected difference.';
      d.verdict = 'The baseline copy failed while the client-only copy passed.';
      d.permissible = 'Baseline failed while client-only passed. Investigate routing, drift and nondeterminism.';
      d.readiness = { tone: 'warn', icon: '!', main: 'Needs review', sub: 'This direction of difference is unusual. Do not read it as good news.' };
      d.who = [['Reviewer', 'Check for routing differences, environment drift or nondeterminism, then rerun.']];
    } else if (cmp === 'BOTH_FAIL') {
      d.answer = 'No — in neither copy.';
      d.verdict = 'Neither copy delivered exactly one matching receipt while the independent reader was healthy.';
      d.permissible = 'Both missed the criterion. This comparison does not isolate a dependence on the agency.';
      d.readiness = { tone: 'fail', icon: '✕', main: 'Not ready for handover', sub: 'Both copies failed, so this run cannot tell whether removing agency access changed anything.' };
      d.who = [
        ['Agency developer', 'Investigate why the receipt is not delivered in either profile.'],
        ['Reviewer', 'Rerun after a fix to obtain a comparison that isolates the resource set.']
      ];
    } else {
      // INCONCLUSIVE: keep every confirmed side visible
      d.permissible = 'A complete comparison was unavailable. Any confirmed failure on the other side is preserved.';
      const blockedWho = ['Observation operator', 'Restore the independent reader for the blocked side and rerun, so the comparison can be completed.'];
      if (b.outcome === 'BLOCKED' && c.outcome === 'BLOCKED') {
        d.answer = 'We can’t tell yet.';
        d.verdict = 'Neither copy could be observed, so no receipt count is known on either side. A blocked run is neither a pass nor a fail.';
        d.readiness = { tone: 'warn', icon: '?', main: 'No answer yet', sub: 'Both observations were blocked. Nothing here supports or contradicts the milestone.' };
        d.badges.push({ tone: 'warn', text: 'BASELINE UNKNOWN' }, { tone: 'warn', text: 'CLIENT-ONLY UNKNOWN' });
        d.who = [blockedWho, ['Reviewer', 'Do not record this run as passed or failed. Wait for a complete pair.']];
      } else if (b.outcome === 'BLOCKED' && c.outcome === 'FAIL') {
        d.answer = 'Unclear — but the client-only copy failed.';
        d.verdict = 'The baseline could not be observed, so there is no complete comparison. The client-only copy was watched by a healthy reader and no matching receipt arrived. That failure stands.';
        d.readiness = { tone: 'fail', icon: '✕', main: 'Not ready · confirmed client-only failure', sub: 'The comparison is inconclusive, but the failure is not hidden by it.', chip: ['COMPARISON · INCONCLUSIVE', 'warn'] };
        d.badges.push({ tone: 'fail', text: 'CLIENT-ONLY FAILED' });
        d.who = [
          ['Agency developer', 'Start with the client-only failure. It does not depend on the baseline result.'],
          blockedWho
        ];
      } else if (b.outcome === 'BLOCKED' && c.outcome === 'PASS') {
        d.answer = 'Unclear — the client-only copy passed.';
        d.verdict = 'With the client’s own resources, one matching receipt arrived. The baseline could not be observed, so we cannot compare. One run cannot say whether agency access matters.';
        d.readiness = { tone: 'warn', icon: '?', main: 'Cannot compare yet · client-only passed', sub: 'A useful operational signal, but not a complete pair.', chip: ['COMPARISON · INCONCLUSIVE', 'warn'] };
        d.badges.push({ tone: 'warn', text: 'CLIENT-ONLY PASSED · BASELINE UNOBSERVED' });
        d.who = [blockedWho, ['Authorized client', 'No decision needed from this run alone.']];
      } else if (b.outcome === 'FAIL' && c.outcome === 'BLOCKED') {
        d.answer = 'Unclear — and the baseline failed.';
        d.verdict = 'The baseline copy failed with a healthy reader. The client-only copy could not be observed, so there is no complete comparison.';
        d.readiness = { tone: 'fail', icon: '✕', main: 'Not ready · confirmed baseline failure', sub: 'The comparison is inconclusive, but the failure is not hidden by it.', chip: ['COMPARISON · INCONCLUSIVE', 'warn'] };
        d.badges.push({ tone: 'fail', text: 'BASELINE FAILED' }, { tone: 'warn', text: 'CLIENT-ONLY UNKNOWN' });
        d.who = [['Agency developer', 'Investigate the baseline failure first.'], blockedWho];
      } else {
        d.answer = 'Unclear — the client-only copy could not be observed.';
        d.verdict = 'The baseline passed. The client-only copy was blocked, so we do not know whether it would have delivered the receipt.';
        d.readiness = { tone: 'warn', icon: '?', main: 'Cannot compare yet · client-only unknown', sub: 'Unknown is not a failure. It is also not a pass.', chip: ['COMPARISON · INCONCLUSIVE', 'warn'] };
        d.badges.push({ tone: 'warn', text: 'CLIENT-ONLY UNKNOWN' });
        d.who = [blockedWho];
      }
    }

    d.untested.push({ item: 'Other criteria: R-01 persistence, R-03 export, R-04 clean deployment', why: 'This pair covers R-02 only. There is no fresh evidence for the others in this report.', who: 'QA reviewer' });
    if (demo) d.untested.push({ item: 'R-02 v1 · 120-second window', why: 'The 5-second demo revision cannot satisfy the agreed 120-second criterion.', who: 'QA reviewer · agency developer' });
    if (anyBlocked) d.untested.push({ item: 'Blocked side' + (b.outcome === 'BLOCKED' && c.outcome === 'BLOCKED' ? 's' : ''), why: 'Receipt count unknown. A blocked observation is not a pass and is not a failure.', who: 'Observation operator' });
    d.untested.push({ item: 'Real email delivery', why: 'Out of scope for this test. Recipients are isolated local test sinks, not real inboxes or a production provider.', who: 'Client administrator' });
    if (pair.mode === 'simulation') d.untested.push({ item: 'A real deployment', why: 'This report comes from a simulation. No real deployment, provider or ownership was exercised.', who: 'Human project lead' });
    return d;
  }

  /* ------------------------------------------------------------------ 6 */
  /* Page 4: Milestone handover report                                    */
  let tierPreview = 'derived';

  function tierBlock(pair) {
    const derived = tierFromPair(pair);
    const tier = tierPreview === 'ledger' ? 2 : tierPreview === 'reviewed' ? 3 : derived;
    const isMock = tierPreview !== 'derived';
    const note = [];
    if (tier === 0) note.push('Synthetic or rehearsed data. This is a design simulation: no real deployment was observed.');
    if (tier === 1) note.push('A local fixture pair with no linked ledger. Digests are unverified, so it cannot rise above SUMMARY ONLY on its own.');
    if (tier === 2) note.push('Design preview. Pair, ledger and raw segment hashes agree with each other. That is consistency from one producer, not independent confirmation.');
    if (tier === 3) note.push('Design preview. Reviewed by Marisol Okafor (independent technical reviewer · demo identity) · scope: R-02 demo-v1, this pair only · review record RV-0001.');
    const setPreview = (mode, label) => {
      tierPreview = mode;
      const host = $('#tier-host');
      if (host) host.replaceChildren(tierBlock(pair));
      announce('Provenance preview: ' + label);
    };
    return h('div', {},
      h('div', { class: 'cluster between tier-head' },
        h('div', { class: 'cluster' },
          h('span', { class: 'field-label' }, 'Provenance'),
          tierPill(tier, 'pill--lg'),
          isMock ? pill('Design preview', 'warn') : null),
        h('div', { class: 'tier-preview-bar no-print', role: 'group', 'aria-label': 'Preview how higher provenance tiers render' },
          h('span', { class: 'tier-preview-label' }, 'Preview tier:'),
          h('button', { type: 'button', class: 'chip chip--sm', 'aria-pressed': String(tierPreview === 'derived'), onclick: () => setPreview('derived', 'Derived from file') }, 'Derived'),
          h('button', { type: 'button', class: 'chip chip--sm', 'aria-pressed': String(tierPreview === 'ledger'), onclick: () => setPreview('ledger', 'LEDGER-CONSISTENT mock') }, 'Ledger-consistent'),
          h('button', { type: 'button', class: 'chip chip--sm', 'aria-pressed': String(tierPreview === 'reviewed'), onclick: () => setPreview('reviewed', 'REVIEWED mock') }, 'Reviewed'))),
      h('p', { class: 'small mt-3' }, note.join(' ')),
      ladder(tier),
      h('p', { class: 'ladder-note' }, 'No automated tier above LEDGER-CONSISTENT exists. Only a human review record can raise a report to REVIEWED.'));
  }

  function sideCard(role, sub, side, other) {
    const tone = outcomeTone(side.outcome);
    const word = side.outcome === 'PASS' ? 'Passed' : side.outcome === 'FAIL' ? 'Failed' : 'Could not be observed';
    const saw = side.outcome === 'PASS' ? 'Exactly one matching receipt arrived within the window.'
      : side.outcome === 'FAIL' ? 'No single matching receipt arrived within the window (missing, wrong or duplicate), seen by a healthy reader.'
      : 'Unknown. The observation could not be completed.';
    return h('article', { class: 'card side-card tone-' + tone },
      h('header', {},
        h('span', { class: 'side-name' }, role),
        h('p', { class: 'side-sub' }, sub)),
      h('div', { class: 'side-outcome' },
        h('span', { class: 'big serif' }, word),
        outcomePill(side.outcome),
        side.observerHealthy ? pill('Observer healthy', 'pass') : pill('Observer unavailable', 'warn')),
      kv([
        ['What we saw', saw],
        ['Reason on record', side.reason],
        ['Correlation ID', h('span', { class: 'mono' }, side.correlationId)],
        ['Profile digest', h('span', { class: 'mono', title: 'Full digest is in the technical proof drawer' }, short(side.profileDigest))],
        ['Evidence IDs', h('span', { class: 'mono' }, side.evidenceIds.join(', '))]
      ]),
      side.outcome === 'FAIL' && other.outcome === 'BLOCKED'
        ? h('p', { class: 'side-note' }, h('b', {}, 'Confirmed failure preserved. '), 'This side was observed by a healthy reader. An inconclusive comparison does not erase it.') : null,
      side.outcome === 'BLOCKED'
        ? h('p', { class: 'side-note' }, h('b', {}, 'Blocked is not a failure and not a pass. '), 'The receipt count is unknown until the observation can be repeated.') : null);
  }

  function renderReport(root, active) {
    root.replaceChildren();
    const question = h('h1', { class: 'h1', id: 'buyer-question' }, 'Will the store still send receipts after the agency leaves?');
    const eyebrow = h('p', { class: 'eyebrow' }, 'Milestone M03 · Order confirmations · Criterion R-02');

    if (active.kind === 'quarantine') {
      root.append(
        h('section', { class: 'report-hero', 'aria-labelledby': 'buyer-question' },
          h('div', {}, eyebrow, question,
            h('p', { class: 'answer' }, 'No report: this file was quarantined.'),
            h('p', { class: 'verdict-line' }, 'The import failed the contract checks, so AfterDev will not turn it into a result. The last valid report is unaffected.')),
          h('aside', { class: 'card card--forest who-card on-dark', 'aria-labelledby': 'who-h' },
            h('p', { class: 'eyebrow', id: 'who-h' }, 'Who acts next'),
            h('ol', {}, h('li', {}, h('span', { class: 'who' }, 'Whoever produced the file'), h('span', { class: 'what' }, 'Fix the listed problems at the source, re-export, and import again. Do not edit the file by hand to make it pass.'))))),
        h('section', { class: 'section', 'aria-label': 'Quarantine details' },
          quarantineBanner(active.name, active.issues),
          h('div', { class: 'notice compare-foot' }, h('div', {},
            h('p', {}, h('b', {}, 'Why this matters. '), 'Python’s regex "$" accepts a trailing newline, JSON parsers silently keep one of two duplicate keys, and a comparison can be written down that the sides do not support. This viewer checks all of them itself and recomputes the comparison.'),
            h('p', {}, 'Rendered values from imported files are always shown as plain text. Evidence references are never followed automatically.')))));
      return;
    }

    const pair = active.pair;
    const d = describe(pair);
    const r = d.readiness;

    const hero = h('section', { class: 'report-hero', 'aria-labelledby': 'buyer-question' },
      h('div', {}, eyebrow, question,
        h('p', { class: 'answer' }, h('span', { class: 'visually-hidden' }, 'Answer: '), d.answer),
        h('p', { class: 'verdict-line' }, d.verdict),
        h('p', { class: 'small muted' }, h('b', {}, 'What we can say: '), d.permissible)),
      h('aside', { class: 'card card--forest who-card on-dark', 'aria-labelledby': 'who-h' },
        h('p', { class: 'eyebrow', id: 'who-h' }, 'Who acts next'),
        h('ol', {}, d.who.map((w) => h('li', {}, h('span', { class: 'who' }, w[0]), h('span', { class: 'what' }, w[1]))))));

    const readiness = h('section', { class: 'section', 'aria-labelledby': 'readiness-h' },
      h('div', { class: 'readiness readiness--' + r.tone },
        h('span', { class: 'ico', 'aria-hidden': 'true' }, r.icon),
        h('div', {},
          h('h2', { id: 'readiness-h' }, 'Milestone readiness'),
          h('p', { class: 'r-main' }, r.main),
          h('p', { class: 'r-sub' }, r.sub)),
        h('div', { class: 'r-badges' },
          pill(pair.comparison, compTone(pair.comparison), 'pill--lg'),
          r.chip ? pill(r.chip[0], r.chip[1]) : null)),
      h('div', { class: 'card card--flat compare-foot' },
        h('div', { id: 'tier-host' }, tierBlock(pair))));

    const side = h('section', { class: 'section', 'aria-labelledby': 'side-h' },
      h('div', { class: 'section-label' }, h('b', {}, 'B'), h('span', { id: 'side-h' }, 'Side by side · same build, same test order, different resources')),
      h('div', { class: 'cluster compare-foot', style: null }, [
        h('span', { class: 'field-label' }, 'Comparison'),
        pill(pair.comparison, compTone(pair.comparison), 'pill--lg')
      ].concat(d.badges.map((bd) => pill(bd.text, bd.tone, 'pill--lg pill--wrap')))),
      h('div', { class: 'compare' },
        sideCard('Copy A · Baseline', 'Agency access available', pair.baseline, pair.clientOnly),
        sideCard('Copy B · Client-only', 'Agency access removed', pair.clientOnly, pair.baseline)));

    const untested = h('section', { class: 'section', 'aria-labelledby': 'untested-h' },
      h('div', { class: 'section-label' }, h('b', {}, 'C'), h('span', { id: 'untested-h' }, 'What remains untested · and who can resolve it')),
      h('div', { class: 'card card--flat' },
        h('ul', { class: 'todo-list' }, d.untested.map((u) => h('li', {},
          h('span', { class: 't-item' }, u.item), h('span', { class: 't-why' }, u.why), h('span', { class: 't-who' }, u.who))))));

    const proof = h('section', { class: 'section', 'aria-labelledby': 'proof-h' },
      h('div', { class: 'section-label' }, h('b', {}, 'D'), h('span', { id: 'proof-h' }, 'Technical proof · for developers and reviewers')),
      h('details', { class: 'drawer' },
        h('summary', {}, h('span', {}, 'Technical proof drawer', h('span', { class: 'sum-sub' }, 'Digests, IDs and window. Open the evidence inspector for timing, manifests and journal segments.'))),
        h('div', { class: 'drawer-body stack' },
          kv([
            ['Pair ID', h('span', { class: 'mono' }, pair.pairId)],
            ['Criterion · revision', h('span', { class: 'mono' }, pair.criterion + ' · ' + pair.revision)],
            ['Observation window', h('span', { class: 'mono' }, pair.windowSeconds + ' s')],
            ['Started (UTC)', h('span', { class: 'mono' }, pair.startedUtc)],
            ['Shared artifact', h('span', { class: 'mono' }, pair.artifact)],
            ['Plan', h('span', { class: 'mono' }, pair.plan)],
            ['Environment', h('span', { class: 'mono' }, pair.environment)],
            ['Baseline profile', h('span', { class: 'mono' }, pair.baseline.profileDigest)],
            ['Client-only profile', h('span', { class: 'mono' }, pair.clientOnly.profileDigest)]
          ]),
          h('p', {}, h('a', { class: 'btn btn--sm', href: '05-evidence-detail.html' }, 'Open the full evidence inspector →')))),
      h('details', { class: 'drawer' },
        h('summary', {}, h('span', {}, 'Scope and limitations', h('span', { class: 'sum-sub' }, 'What this report does not claim.'))),
        h('div', { class: 'drawer-body stack' },
          h('p', { class: 'eyebrow' }, 'Stated in the file'),
          h('ul', { class: 'exclusions' }, pair.limitations.map((x) => h('li', {}, x))),
          h('p', { class: 'eyebrow' }, 'Always true of this report'),
          h('ul', { class: 'exclusions' },
            h('li', {}, 'Intent, universal absence of simulation and production equivalence cannot be observed.'),
            h('li', {}, 'A passing rehearsal does not satisfy the 120-second criterion R-02 v1.'),
            h('li', {}, 'This is not a trust score. No percentage is calculated from test counts.'),
            h('li', {}, 'A human exception never turns a failed execution green.')))));

    root.append(hero, readiness, side, untested, proof);
  }

  function fillDecisionContext(active) {
    const ctx = $('#decision-context');
    const fs = $('#decision-fields');
    if (!ctx) return;
    ctx.replaceChildren();
    if (active.kind === 'quarantine') {
      ctx.append(h('p', {}, h('b', {}, 'Technical outcome on record: none. '), 'The imported file was quarantined, so there is nothing to accept, defer or except. Fix the source and import again.'));
      if (fs) fs.disabled = true;
      return;
    }
    if (fs) fs.disabled = false;
    const p = active.pair;
    ctx.append(h('p', {},
      h('b', {}, 'Technical outcome on record: '), pill(p.comparison, compTone(p.comparison)), ' ',
      h('span', { class: 'mono' }, p.criterion + ' ' + p.revision + ' · ' + p.pairId), ' ', tierPill(tierFromPair(p)),
      h('br'), h('span', { class: 'muted small' }, 'Your decision below is recorded next to this outcome and never changes it.')));
  }

  function initReportDecision() {
    const form = $('#decision-form');
    const log = $('#decision-log');
    if (!form || !log) return;
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const choice = form.querySelector('input[name="decision"]:checked');
      const reason = $('#decision-reason').value.trim();
      const err = $('#decision-error');
      err.textContent = '';
      if (!choice) { err.textContent = 'Choose one of the three options.'; $('#decision-fields').querySelector('input').focus(); return; }
      if (reason.length < 10) { err.textContent = 'Write the reasoning in your own words (at least a sentence). It is recorded separately from the technical outcome.'; $('#decision-reason').focus(); return; }
      const label = { accept: 'Accept', defer: 'Defer', exceptions: 'Accept with named exceptions' }[choice.value];
      const active = getActive(getActiveKey(true));
      const outcome = active.pair ? active.pair.comparison : 'no valid result';
      const li = h('li', { class: 'fade-in' },
        h('b', {}, label), ' · ', h('span', { class: 'mono' }, fmtUtc(new Date())), h('br'),
        h('span', { class: 'muted small' }, 'Mira Okonkwo, authorized client representative (demo identity). Technical outcome at that moment: ' + outcome + ' (unchanged).'),
        h('p', { style: null }, reason));
      log.prepend(li);
      form.reset();
      announce('Decision recorded in the demo log: ' + label + '. The technical outcome is unchanged.');
    });
  }

  function initReport() {
    const root = $('#report-root');
    if (!root) return;
    const input = $('#import-input');
    const btn = $('#import-btn');
    let currentKey = getActiveKey(true);
    const render = (announceMsg) => {
      currentKey = getActiveKey(true);
      const a = getActive(currentKey);
      renderReport(root, a);
      fillDecisionContext(a);
      root.classList.remove('fade-in'); void root.offsetWidth; root.classList.add('fade-in');
      const cp = $('#current-source');
      if (cp) cp.textContent = a.kind === 'imported' ? 'Showing imported file ' + a.name : a.kind === 'quarantine' ? 'Showing quarantine for ' + a.name : 'Showing built-in synthetic case';
      if (announceMsg) announce(announceMsg);
    };
    const mount = () => mountSwitcher($('[data-scenario-switcher]'), {
      onChange: (k) => { const a = getActive(k); render('Scenario changed. ' + (a.kind === 'quarantine' ? 'Import quarantined, no verdict.' : a.pair.comparison.replace('_', ' ') + '.')); }
    });
    mount();
    render();
    initReportDecision();
    if (btn && input) {
      btn.addEventListener('click', () => input.click());
      input.addEventListener('change', async () => {
        const file = input.files && input.files[0];
        if (!file) return;
        const res = await readFileText(file);
        saveImported(file.name.slice(0, 80), res.text, res.error || null);
        setActiveKey('imported');
        mount();
        const a = getActive('imported');
        render(a.kind === 'quarantine' ? 'Imported file quarantined. No verdict derived.' : 'Imported file accepted: ' + a.pair.comparison.replace('_', ' ') + '.');
        input.value = '';
        root.focus();
      });
    }
  }

  /* ------------------------------------------------------------------ 7 */
  /* Page 5: Evidence detail                                              */
  function classify(a, W, H, aLo, aHi, eps) {
    const dMin = (a - eps) - aHi;
    const dMax = (a + eps) - aLo;
    let cls;
    if (dMax < 0) cls = 'NEGATIVE_DELTA';
    else if (dMin < 0) cls = 'BOUNDARY_AMBIGUOUS';
    else if (dMax <= W) cls = 'IN_WINDOW';
    else if (dMin <= W) cls = 'BOUNDARY_AMBIGUOUS';
    else if (dMax <= H) cls = 'LATE';
    else if (dMin <= H) cls = 'HORIZON_AMBIGUOUS';
    else cls = 'BEYOND_HORIZON';
    return { a, dMin, dMax, cls };
  }

  /** deterministic synthetic technical layer for built-in scenarios (layout placeholders, not measurements) */
  function techFor(pair) {
    const r = rng(pair.pairId + '|' + pair.startedUtc);
    const W = pair.windowSeconds * 1000;
    const H = pair.windowSeconds <= 5 ? 12000 : W + 30000;
    const eps = 0.45;
    const aLo = 800 + Math.floor(r() * 60) + 0.331;
    const aHi = aLo + 2.575;
    const out = { W, H, eps, aLo, aHi, sides: {} };
    [['baseline', 'A', 7101], ['clientOnly', 'B', 7102]].forEach(([key, tag, port]) => {
      const s = pair[key];
      const t = {
        tag, port, sink: 'sink-' + tag + '-' + port, wl: 'wl-' + fakeHex(pair.pairId + key, 6),
        events: [], covered: 100, partial: !s.observerHealthy, gapAtMs: null
      };
      if (s.outcome === 'PASS') t.events.push(classify(aHi + 900 + Math.floor(r() * 2400) + 0.25, W, H, aLo, aHi, eps));
      if (t.partial) { t.covered = 12 + Math.floor(r() * 38); t.gapAtMs = Math.round(W * t.covered / 100); }
      t.seqCount = 3 + t.events.length + (t.partial ? 0 : 2);
      t.segSha = fakeHex(pair.pairId + key + 'seg', 64);
      t.bytes = 640 + Math.floor(r() * 900);
      out.sides[key] = t;
    });
    return out;
  }

  function axisFor(label, t, tech) {
    const { W, H } = tech;
    const pct = (ms) => Math.max(0, Math.min(100, (ms / H) * 100));
    const wPct = pct(W);
    const events = t.events.map((e) => h('div', {
      class: 'axis-event ' + (e.cls === 'IN_WINDOW' ? 'is-in' : e.cls === 'LATE' ? 'is-late' : ''),
      vars: { '--x': pct(e.dMin).toFixed(2) },
      'data-label': 'a ≈ +' + (e.dMin / 1000).toFixed(2) + ' s · ' + e.cls,
      role: 'img', 'aria-label': 'Receipt arrival ' + (e.dMin / 1000).toFixed(2) + ' seconds after acceptance, classified ' + e.cls
    }));
    const ticks = [[0, '0'], [W, 'W ' + W / 1000 + ' s'], [H, 'H ' + H / 1000 + ' s']];
    return h('div', { class: 'axis-lane' },
      h('h3', { class: 'h3' }, label),
      h('div', { class: 'axis' },
        h('div', { class: 'axis-track', vars: { '--w': wPct.toFixed(2), '--l': wPct.toFixed(2) } },
          h('div', { class: 'axis-window' }),
          h('span', { class: 'axis-window-label' }, '[0, W]'),
          h('span', { class: 'axis-late-label' }, '(W, H]'),
          h('div', { class: 'axis-anchor', title: 'Acceptance anchor [A_lo, A_hi], drawn wider than its true 2.6 ms' }),
          events),
        h('div', { class: 'axis-ticks' }, ticks.map(([ms, txt]) => h('span', { vars: {} }, txt)).map((el, i) => { el.style.left = pct(ticks[i][0]) + '%'; return el; })),
        h('div', { class: 'axis-coverage' + (t.partial ? ' is-partial' : ''), vars: { '--c': t.covered }, role: 'img', 'aria-label': 'Observer coverage ' + t.covered + ' percent of the window' }, h('i')),
        h('p', { class: 'hint' }, t.partial
          ? 'Coverage is partial: the independent reader stopped about ' + (t.gapAtMs / 1000).toFixed(1) + ' s into the window. Events after that are unknown, not absent.'
          : 'Full coverage from the pre-submission control to the closing control. ' + (t.events.length ? '' : 'Zero attributed events fell inside [0, W].'))));
  }

  function evidenceBuiltin(root, active) {
    const pair = active.pair;
    const tech = techFor(pair);
    const sec = (letter, title, id) => h('div', { class: 'section-label' }, h('b', {}, letter), h('span', { id }, title));

    root.append(h('div', { class: 'notice' }, h('div', {},
      h('p', {}, h('b', {}, 'SIMULATION · layout placeholders. '), 'Timings, digests and segments below are generated for this design so every field has a believable shape. They are not measurements.'),
      h('p', {}, 'The pair summary itself is a synthetic example (' + (active.name || pair.pairId) + ').'))));

    // A. identity
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-a' },
      sec('A', 'Identity and correlation', 'ev-a'),
      simpleTable('Attribution is by exact correlationId only. The recipient is deliberately not part of the key, so a misdirected copy is caught, not hidden.',
        ['Profile', 'correlationId (pair file)', 'Attempt correlation ID (128-bit, placeholder)', 'Sink · writer lifecycle', 'Evidence ID'],
        [['Copy A · Baseline', h('span', { class: 'mono' }, pair.baseline.correlationId), h('span', { class: 'mono' }, fakeHex(pair.pairId + 'cidA', 32)), h('span', { class: 'mono' }, tech.sides.baseline.sink + ' · ' + tech.sides.baseline.wl), h('span', { class: 'mono' }, pair.baseline.evidenceIds.join(', '))],
          ['Copy B · Client-only', h('span', { class: 'mono' }, pair.clientOnly.correlationId), h('span', { class: 'mono' }, fakeHex(pair.pairId + 'cidB', 32)), h('span', { class: 'mono' }, tech.sides.clientOnly.sink + ' · ' + tech.sides.clientOnly.wl), h('span', { class: 'mono' }, pair.clientOnly.evidenceIds.join(', '))]]),
      h('p', { class: 'hint compare-foot' }, 'Retries never happen inside an attempt. A retry is a new attempt with a new ID and a link to its parent.')));

    // B. timing
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-b' },
      sec('B', 'Timing · anchor, window W and late horizon H', 'ev-b'),
      h('div', { class: 'card' },
        kv([
          ['Acceptance anchor', h('span', { class: 'mono' }, '[A_lo, A_hi] = [' + tech.aLo.toFixed(3) + ', ' + tech.aHi.toFixed(3) + '] ms since run start')],
          ['Window · horizon', h('span', { class: 'mono' }, 'W = ' + tech.W / 1000 + ' s · H = ' + tech.H / 1000 + ' s (H > W)')],
          ['Clock tolerance', h('span', { class: 'mono' }, 'ε = ' + tech.eps + ' ms (clock tick + measured capture bound)')],
          ['Clock domain', h('span', { class: 'mono' }, 'perf_counter_ns · one host · one boot (declared)')]
        ]),
        axisFor('Copy A · Baseline', tech.sides.baseline, tech),
        axisFor('Copy B · Client-only', tech.sides.clientOnly, tech),
        h('p', { class: 'hint' }, 'Δmin = (a − ε) − A_hi and Δmax = (a + ε) − A_lo. A receipt counts toward “exactly one” only if both ends land inside [0, W].')),
      (function () {
        const rows = [];
        [['baseline', 'Copy A'], ['clientOnly', 'Copy B']].forEach(([k, lab]) => {
          const t = tech.sides[k];
          if (!t.events.length) rows.push([lab, '—', '—', '—', t.partial ? 'No events seen. Coverage partial, so absence is unknown.' : 'No attributed events. Full coverage → NONE_IN_WINDOW when the side fails.']);
          t.events.forEach((e, i) => rows.push([lab, h('span', { class: 'mono' }, t.sink + '·' + t.wl + '·#' + (i + 3)), h('span', { class: 'mono' }, e.dMin.toFixed(1) + ' ms'), h('span', { class: 'mono' }, e.dMax.toFixed(1) + ' ms'), pill(e.cls, e.cls === 'IN_WINDOW' ? 'pass' : 'warn')]));
        });
        return h('div', { class: 'compare-foot' }, simpleTable('Sink-arrival events (event key = sinkInstanceId, writerLifecycleId, sequenceNo)', ['Side', 'Event key', 'Δmin', 'Δmax', 'Classification'], rows));
      })()));

    // C. controls
    const ctlRows = [];
    [['baseline', 'Copy A · Baseline'], ['clientOnly', 'Copy B · Client-only']].forEach(([k, lab]) => {
      const t = tech.sides[k];
      const s = pair[k];
      ctlRows.push([lab,
        pill('Received', 'pass'),
        t.partial ? pill('Gap at ' + (t.gapAtMs / 1000).toFixed(1) + ' s', 'warn') : pill('Continuous', 'pass'),
        t.partial ? pill('Not received', 'warn') : pill('Received', 'pass'),
        s.observerHealthy ? pill('Healthy', 'pass') : pill('Unavailable → BLOCKED', 'warn')]);
    });
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-c' },
      sec('C', 'Positive controls and observer health', 'ev-c'),
      simpleTable('Observer health needs all four checks: direct control, continuous sequence, bounded gaps, closing control + final read.',
        ['Side', '1 · Pre-submission control (direct to sink)', '2 · Writer sequence', '3 · Closing control + final read', 'Observer'], ctlRows),
      h('p', { class: 'hint compare-foot' }, 'Maximum allowed coverage gap is an open human decision. The design uses 1.0 s as a placeholder.')));

    // D. manifests
    const lineEl = (cls, text) => h('div', { class: cls }, text);
    const diffFor = (k, tag) => {
      const s = pair[k];
      return h('div', { class: 'diff', role: 'region', tabindex: '0', 'aria-label': 'Manifest diff for ' + tag },
        lineEl('hdr', '--- manifest.pre   artifact ' + short(pair.artifact)),
        lineEl('hdr', '+++ manifest.post  artifact ' + short(pair.artifact)),
        lineEl('', '  artifact           identical'),
        lineEl('', '  environment        identical (outside declared substitutions)'),
        lineEl('', '  profileDigest      ' + short(s.profileDigest) + '  identical'),
        lineEl('hdr', '@@ declared identity substitutions (allowed-diff list) @@'),
        lineEl('add', '+ recipient          qa-' + tag + '@receipts.test'),
        lineEl('add', '+ correlationId      <fresh 128-bit per attempt>'),
        lineEl('add', '+ sink.port          ' + (k === 'baseline' ? 7101 : 7102)),
        lineEl('add', '+ sink.storageDir    ./sinks/' + tag),
        lineEl('hdr', '= 0 unexpected differences'));
    };
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-d' },
      sec('D', 'Canonical manifests · pre/post diff with allowed-diff check', 'ev-d'),
      h('div', { class: 'grid-2' },
        h('div', {}, h('h3', { class: 'h3' }, 'Copy A · Baseline'), diffFor('baseline', 'A')),
        h('div', {}, h('h3', { class: 'h3' }, 'Copy B · Client-only'), diffFor('clientOnly', 'B'))),
      h('p', { class: 'hint compare-foot' }, 'Canonical UTF-8 sorted-key JSON, excluding caches, logs, temp databases and secrets. Anything outside the allowed list quarantines the whole pair.')));

    // E. journal segments
    const segRows = [];
    [['baseline', 'A'], ['clientOnly', 'B']].forEach(([k, tag]) => {
      const t = tech.sides[k];
      segRows.push([t.sink, h('span', { class: 'mono' }, t.wl), h('span', { class: 'mono' }, 'segment-0001.jsonl · seq 1–' + t.seqCount + ' · ' + t.bytes + ' B'), h('span', { class: 'mono', title: 'Placeholder, not a real digest' }, 'sha256:' + shortHex(t.segSha)), pill('Sealed by sink', 'sim'),
        pair[k].observerHealthy ? pill('Read · matches', 'pass') : pill('Independent read unavailable', 'warn')]);
    });
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-e' },
      sec('E', 'Sink-authored sealed journal segments', 'ev-e'),
      simpleTable('Each sink seals its own raw segments. The oracle hashes these files directly and never trusts a runner-computed verdict.',
        ['Sink', 'Writer lifecycle', 'Segment', 'SHA-256 (placeholder)', 'Seal', 'Independent read'], segRows)));

    // F. availability
    const needs = [
      ['Pair summary file', true, 'present'],
      ['Companion ledger (ledger-v0)', false, 'not attached'],
      ['Raw sink segments', false, 'not attached (simulation)'],
      ['Independent human review record', false, 'none']
    ];
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-f' },
      sec('F', 'Record availability · why this tier and no higher', 'ev-f'),
      h('div', { class: 'split' },
        h('ul', { class: 'avail' }, needs.map((n) => h('li', { class: n[1] ? '' : 'missing' }, h('span', { class: 'dot', 'aria-hidden': 'true' }), h('span', {}, n[0]), h('span', { class: 'mono' }, n[2])))),
        h('div', {}, ladder(0), h('p', { class: 'ladder-note' }, 'A summary whose underlying records are missing is flagged, not trusted.')))));

    quarantineStatusClear(root, 'ev-g');
    reproduction(root, pair, EXAMPLE_FILE[pair.pairId] || null);
  }

  function quarantineStatusClear(root, id) {
    root.append(h('section', { class: 'section', 'aria-labelledby': id },
      h('div', { class: 'section-label' }, h('b', {}, 'G'), h('span', { id }, 'Quarantine status')),
      h('div', { class: 'notice notice--pass' }, h('div', {}, h('p', {}, h('b', {}, 'Clear. '), 'No manifest drift, cross-profile correlation ID, journal inconsistency or reject-plus-row contradiction was found.'))),
      h('details', { class: 'drawer compare-foot' },
        h('summary', {}, h('span', {}, 'What would quarantine a pair?')),
        h('div', { class: 'drawer-body' }, h('ul', { class: 'exclusions' },
          h('li', {}, 'Pair-level manifest drift outside the allowed-diff list.'),
          h('li', {}, 'One profile’s correlationId found in the other profile’s sink.'),
          h('li', {}, 'An explicit reject that still left a stored row.'),
          h('li', {}, 'Two different payload hashes on one journal event key.'),
          h('li', {}, 'Mixed clock domains, or a suspended host between anchor and close.'),
          h('li', {}, 'A decisive failure with partial coverage, which the v1.0 format cannot represent.'))))));
  }

  function commandBlock(tag, tone, title, cmd) {
    const code = h('code', {}, cmd);
    const btn = h('button', { type: 'button', class: 'copy', 'aria-label': 'Copy command: ' + title });
    btn.textContent = 'Copy';
    btn.addEventListener('click', () => copyText(cmd, btn));
    return h('div', {},
      h('p', { class: 'cmd-tag' }, pill(tag, tone), ' ', h('span', { class: 'small' }, title)),
      h('div', { class: 'code' }, code, btn));
  }
  function reproduction(root, pair, file) {
    const f = file ? 'Project/examples/' + file : '<your-file>.json';
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-h' },
      h('div', { class: 'section-label' }, h('b', {}, 'H'), h('span', { id: 'ev-h' }, 'Reproduce · copyable commands')),
      h('div', { class: 'stack' },
        commandBlock('EXISTS TODAY (M0)', 'pass', 'Check format and decision consistency of this pair file', 'python Project/tests/check_contract.py ' + f),
        commandBlock('PROPOSAL · NOT IMPLEMENTED', 'warn', 'Replay one profile from the original artifact (planned runner, task C1)', 'afterdev replay --pair ' + pair.pairId + ' --profile client-only --artifact ' + pair.artifact),
        commandBlock('PROPOSAL · NOT IMPLEMENTED', 'warn', 'Re-hash sink-authored segments against the ledger (planned, task A1)', 'afterdev verify-ledger --ledger ledger-v0.json --segments ./sinks/B/segments/')),
      h('p', { class: 'hint compare-foot' }, 'Format checks say nothing about whether evidence is real. Commands marked PROPOSAL describe tools that do not exist yet.')));
  }

  function driftExample(root) {
    const lineEl = (cls, text) => h('div', { class: cls }, text);
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-drift' },
      h('div', { class: 'section-label' }, h('b', {}, 'D′'), h('span', { id: 'ev-drift' }, 'Second quarantine example · a drifted run')),
      h('div', { class: 'banner-quarantine', role: 'alert' },
        h('div', { class: 'q-ico', 'aria-hidden': 'true' }, '!'),
        h('div', {},
          h('h2', {}, 'Quarantined: manifest drift'),
          h('p', {}, 'The client-only copy’s environment changed between the pre-run and post-run manifests, and the change is not on the allowed-diff list. Both real side observations are kept, but no paired verdict is published.'),
          h('div', { class: 'diff', role: 'region', tabindex: '0', 'aria-label': 'Drifted manifest diff' },
            lineEl('hdr', '--- manifest.pre   environment sha256:b8ce969d…652e5'),
            lineEl('hdr', '+++ manifest.post  environment sha256:5d02c1e7…a9b01'),
            lineEl('hdr', '@@ environment @@'),
            lineEl('', '  sink.port          7102'),
            lineEl('del', '- config/mail.json   sha256:41c2b7e0…d93a'),
            lineEl('add bad', '+ config/mail.json   sha256:9d7e03a5…22f1   <- not on allowed-diff list'),
            lineEl('bad', '! UNEXPECTED DRIFT → pair quarantined (L05)'))))));
  }

  function evidenceImported(root, active) {
    const pair = active.pair;
    root.append(h('div', { class: 'notice notice--warn' }, h('div', {},
      h('p', {}, h('b', {}, 'Imported file · summary only. '), 'A v1.0 pair file carries no timings, manifests or journal segments. Only what the file contains is shown, as plain text. Nothing is fetched or followed.'),
      h('p', {}, 'File: ', h('code', {}, active.name)))));
    if (active.issues.some((x) => x.level === 'warning')) root.append(h('div', { class: 'compare-foot' }, errorList(active.issues.filter((x) => x.level === 'warning'))));
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-a' },
      h('div', { class: 'section-label' }, h('b', {}, 'A'), h('span', { id: 'ev-a' }, 'Identity and correlation (from the file)')),
      simpleTable('', ['Profile', 'correlationId', 'Profile digest', 'Observer', 'Evidence IDs'],
        [['Copy A · Baseline', h('span', { class: 'mono' }, pair.baseline.correlationId), h('span', { class: 'mono' }, pair.baseline.profileDigest), pair.baseline.observerHealthy ? pill('Healthy', 'pass') : pill('Unavailable', 'warn'), h('span', { class: 'mono' }, pair.baseline.evidenceIds.join(', '))],
          ['Copy B · Client-only', h('span', { class: 'mono' }, pair.clientOnly.correlationId), h('span', { class: 'mono' }, pair.clientOnly.profileDigest), pair.clientOnly.observerHealthy ? pill('Healthy', 'pass') : pill('Unavailable', 'warn'), h('span', { class: 'mono' }, pair.clientOnly.evidenceIds.join(', '))]]),
      h('div', { class: 'compare-foot' }, kv([
        ['Pair ID', h('span', { class: 'mono' }, pair.pairId)], ['Revision · window', h('span', { class: 'mono' }, pair.revision + ' · ' + pair.windowSeconds + ' s')],
        ['Artifact', h('span', { class: 'mono' }, pair.artifact)], ['Plan', h('span', { class: 'mono' }, pair.plan)], ['Environment', h('span', { class: 'mono' }, pair.environment)],
        ['Baseline reason', pair.baseline.reason], ['Client-only reason', pair.clientOnly.reason]]))));
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-miss' },
      h('div', { class: 'section-label' }, h('b', {}, 'B–E'), h('span', { id: 'ev-miss' }, 'Timing, controls, manifests and segments')),
      h('div', { class: 'notice' }, h('div', {},
        h('p', {}, h('b', {}, 'Not in this file. '), 'Anchor interval, window and horizon arithmetic, positive-control results, manifest diffs and sealed journal segments need the companion ledger (ledger-v0) and the sink-authored raw segments.'),
        h('p', {}, 'Without them this summary cannot rise above ', tierPill(tierFromPair(pair)), '.')))));
    root.append(h('section', { class: 'section', 'aria-labelledby': 'ev-f' },
      h('div', { class: 'section-label' }, h('b', {}, 'F'), h('span', { id: 'ev-f' }, 'Record availability')),
      h('div', { class: 'split' },
        h('ul', { class: 'avail' },
          h('li', {}, h('span', { class: 'dot', 'aria-hidden': 'true' }), h('span', {}, 'Pair summary file'), h('span', { class: 'mono' }, 'imported')),
          h('li', { class: 'missing' }, h('span', { class: 'dot', 'aria-hidden': 'true' }), h('span', {}, 'Companion ledger (ledger-v0)'), h('span', { class: 'mono' }, 'not attached')),
          h('li', { class: 'missing' }, h('span', { class: 'dot', 'aria-hidden': 'true' }), h('span', {}, 'Raw sink segments'), h('span', { class: 'mono' }, 'not attached')),
          h('li', { class: 'missing' }, h('span', { class: 'dot', 'aria-hidden': 'true' }), h('span', {}, 'Independent human review record'), h('span', { class: 'mono' }, 'none'))),
        h('div', {}, ladder(tierFromPair(pair))))));
    quarantineStatusClear(root, 'ev-g');
    reproduction(root, pair, null);
  }

  function renderEvidence(root, active) {
    root.replaceChildren();
    if (active.kind === 'quarantine') {
      root.append(quarantineBanner(active.name, active.issues, 'Quarantined: no technical proof derived'));
      if (active.synthetic) {
        root.append(h('div', { class: 'notice compare-foot' }, h('div', {},
          h('p', {}, h('b', {}, 'Built-in malformed sample. '), 'The errors above come from the real validator reading a deliberately broken file, not from canned text.'),
          h('p', {}, 'A quarantined file keeps its parse errors only. Its fields are not shown as evidence and are not added to history.'))));
        driftExample(root);
      }
      return;
    }
    if (active.kind === 'imported') evidenceImported(root, active);
    else evidenceBuiltin(root, active);
  }

  function initEvidence() {
    const root = $('#evidence-root');
    if (!root) return;
    const render = (msg) => {
      const a = getActive(getActiveKey(true));
      renderEvidence(root, a);
      root.classList.remove('fade-in'); void root.offsetWidth; root.classList.add('fade-in');
      if (msg) announce(msg);
    };
    mountSwitcher($('[data-scenario-switcher]'), { onChange: () => render('Scenario changed. Evidence inspector updated.') });
    render();
  }

  /* ------------------------------------------------------------------ 8 */
  /* Page 3: Paired run monitor                                           */
  const STEPS = [
    { t: 0, name: 'Freeze the shared artifact and manifests' },
    { t: 0, name: 'Positive control probes, injected directly into each sink' },
    { t: 0, name: 'Submit the same order to Copy A and Copy B (anchor captured)' },
    { t: 5, name: 'Observe the window [0, W]' },
    { t: 12, name: 'Watch the late horizon (W, H]' },
    { t: 12, name: 'Closing control, final read, post-run manifest check' },
    { t: 12, name: 'Compare and derive the result' }
  ];
  const W_S = 5, H_S = 12;
  const PRESETS = {
    'client-gap': { build: 'fallback', sender: false, readerA: true, readerB: true, drift: false },
    'both-pass': { build: 'fallback', sender: true, readerA: true, readerB: true, drift: false },
    'client-failed': { build: 'fallback', sender: false, readerA: false, readerB: true, drift: false },
    'client-passed': { build: 'fallback', sender: true, readerA: false, readerB: true, drift: false },
    'blocked': { build: 'fallback', sender: true, readerA: false, readerB: false, drift: false },
    'quarantine': { build: 'fallback', sender: true, readerA: true, readerB: true, drift: true }
  };

  function initRun() {
    const lanesHost = $('#lanes');
    if (!lanesHost) return;
    const ui = {
      build: $('#ctl-build'), sender: $('#ctl-sender'), readerA: $('#ctl-reader-a'), readerB: $('#ctl-reader-b'), drift: $('#ctl-drift'),
      step: $('#btn-step'), run: $('#btn-run'), timeout: $('#btn-timeout'), cancel: $('#btn-cancel'), reset: $('#btn-reset'),
      bar: $('#timer-bar'), fill: $('#timer-fill'), readout: $('#timer-readout'), steps: $('#step-list'), result: $('#run-result'), status: $('#run-status')
    };
    const state = { step: 0, t: 0, status: 'idle', runNo: 0, cids: null, timer: 0 };

    const cfg = () => ({ build: ui.build.value, sender: ui.sender.checked, readerA: ui.readerA.checked, readerB: ui.readerB.checked, drift: ui.drift.checked });
    const setCfg = (c) => { ui.build.value = c.build; ui.sender.checked = c.sender; ui.readerA.checked = c.readerA; ui.readerB.checked = c.readerB; ui.drift.checked = c.drift; syncSwitchLabels(); };
    function syncSwitchLabels() {
      $('#sw-sender-state').textContent = ui.sender.checked ? 'Connected' : 'Disconnected';
      $('#sw-reader-a-state').textContent = ui.readerA.checked ? 'Healthy' : 'Down';
      $('#sw-reader-b-state').textContent = ui.readerB.checked ? 'Healthy' : 'Down';
      $('#sw-drift-state').textContent = ui.drift.checked ? 'Injected' : 'Off';
    }

    /** what each copy would really do under the current configuration */
    function lane(which, c) {
      const agency = which === 'A';
      const reader = which === 'A' ? c.readerA : c.readerB;
      const sends = c.build === 'fake' ? false : c.build === 'client' ? c.sender : (c.sender || agency);
      const via = c.build === 'fake' ? 'nothing' : c.build === 'client' ? 'client sender' : (c.sender ? 'client sender' : agency ? 'agency sender (fallback)' : 'no permitted sender');
      const screen = c.build === 'fake' || sends ? 'Receipt sent' : 'Delivery unavailable';
      if (!reader) return { outcome: 'BLOCKED', healthy: false, receipts: null, screen, via, sends };
      return { outcome: sends ? 'PASS' : 'FAIL', healthy: true, receipts: sends ? 1 : 0, screen, via, sends };
    }

    function pairFromRun(c, A, B) {
      const n = state.runNo;
      const side = (role, r) => ({
        correlationId: 'ord-run' + n + '-' + role, profileDigest: role === 'baseline' ? DIG.baseline : DIG.client, outcome: r.outcome, observerHealthy: r.healthy,
        reason: REASON[r.outcome], evidenceIds: ['sim-run' + n + '-' + role]
      });
      return {
        schemaVersion: '1.0', mode: 'simulation', pairId: 'pair-run' + n, criterion: 'R-02', revision: 'demo-v1', artifact: DIG.artifact, plan: DIG.plan, environment: DIG.environment,
        startedUtc: fmtUtc(new Date()), windowSeconds: W_S, baseline: side('baseline', A), clientOnly: side('client', B),
        comparison: deriveComparison(A.outcome, B.outcome),
        limitations: ['Produced by the UI design prototype run monitor. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation.']
      };
    }

    const reset = (msg) => {
      clearTimeout(state.timer);
      Object.assign(state, { step: 0, t: 0, status: 'idle', cids: null });
      render();
      if (msg) announce(msg);
    };
    const touched = () => { syncSwitchLabels(); if (state.status !== 'idle') reset('Controls changed. The run was reset; start it again.'); else render(); };
    [ui.build, ui.sender, ui.readerA, ui.readerB, ui.drift].forEach((el) => el.addEventListener('change', touched));

    function newRunIds() { state.runNo += 1; state.cids = { A: fakeHex('run' + state.runNo + 'A' + Date.now(), 32), B: fakeHex('run' + state.runNo + 'B' + Date.now(), 32) }; }
    const finished = () => ['done', 'cancelled', 'timeout', 'quarantined'].includes(state.status);

    function completeStep() {
      const c = cfg();
      if (state.step >= STEPS.length) return;
      state.step += 1;
      state.t = STEPS[state.step - 1].t;
      if (state.step === 6 && c.drift) { state.status = 'quarantined'; announce('Step 6: manifest drift detected. The pair is quarantined and no verdict is produced.'); return; }
      if (state.step === STEPS.length) { state.status = 'done'; announce('Run complete. Result derived.'); return; }
      announce('Step ' + state.step + ' of ' + STEPS.length + ' complete: ' + STEPS[state.step - 1].name + '.');
    }
    function begin() { if (state.status === 'idle') { newRunIds(); state.status = 'running'; } }

    ui.step.addEventListener('click', () => { if (finished()) return; begin(); completeStep(); render(); });
    ui.run.addEventListener('click', () => {
      if (finished() || state.timer) return;
      begin();
      const go = () => {
        state.timer = 0;
        if (state.status !== 'running') { render(); return; }
        const next = STEPS[state.step];
        if (!next) { render(); return; }
        if (state.t < next.t) { state.t = Math.min(next.t, state.t + 0.25); render(); state.timer = setTimeout(go, 45); return; }
        completeStep(); render();
        if (state.status === 'running') state.timer = setTimeout(go, 240);
      };
      render();
      go();
    });
    ui.timeout.addEventListener('click', () => { if (state.status !== 'running') return; clearTimeout(state.timer); state.timer = 0; state.status = 'timeout'; render(); announce('Runner deadline exceeded. Recorded as blocked, not as success.'); });
    ui.cancel.addEventListener('click', () => { if (state.status !== 'running') return; clearTimeout(state.timer); state.timer = 0; state.status = 'cancelled'; render(); announce('Run cancelled. No paired conclusion.'); });
    ui.reset.addEventListener('click', () => reset('Run reset.'));

    /* ---------- rendering ---------- */
    function phaseList(which, c, L) {
      const done = state.step;
      const items = [
        'Artifact and manifests frozen',
        'Positive control received by the sink',
        'Order submitted · anchor captured',
        'Window [0, W] observed',
        'Late horizon (W, H] watched',
        'Closing control and final read',
        'Result derived'
      ];
      const readerDown = which === 'A' ? !c.readerA : !c.readerB;
      return h('ol', { class: 'phase-list' }, items.map((txt, i) => {
        let st = i < done ? 'done' : (i === done && state.status === 'running') ? 'active' : '';
        let label = txt;
        if (i === 5 && st === 'done' && readerDown) { st = 'fail'; label = 'Closing control NOT received · reader down'; }
        if (i === 5 && st === 'done' && c.drift) { st = 'fail'; label = 'Manifest drift outside the allowed-diff list'; }
        if (i === 3 && st === 'done' && readerDown) label = 'Window observed with the reader down · coverage partial';
        if (state.status === 'quarantined' && i === 6) st = 'skip';
        if ((state.status === 'cancelled' || state.status === 'timeout') && i >= done) st = 'skip';
        return h('li', { dataset: { state: st || 'idle' } }, label);
      }));
    }

    function laneCard(which, c) {
      const L = lane(which, c);
      const reader = which === 'A' ? c.readerA : c.readerB;
      const port = which === 'A' ? 7101 : 7102;
      const wl = 'wl-' + fakeHex('run' + (state.runNo || 0) + which, 6);
      const sinkState = state.step >= 2 ? 'ok' : state.step >= 1 ? 'wait' : 'wait';
      const readerDown = !reader && state.step >= 3;
      const pre = state.step >= 2;
      const post = state.step >= 6;
      const showScreen = state.step >= 3;
      const showReceipts = state.step >= 4;
      const showOutcome = state.status === 'done';
      const isA = which === 'A';
      return h('article', { class: 'card lane tone-' + (showOutcome ? outcomeTone(L.outcome) : 'sim'), 'aria-labelledby': 'lane-' + which + '-h' },
        h('header', {},
          h('div', {},
            h('span', { class: 'lane-name' }, 'Copy ' + which + ' · ' + (isA ? 'Baseline' : 'Client-only')),
            h('h3', { id: 'lane-' + which + '-h' }, isA ? 'Agency access available' : 'Agency access removed')),
          showOutcome ? outcomePill(L.outcome, 'pill--lg') : pill(state.status === 'idle' ? 'Queued' : state.status === 'running' ? 'Running' : state.status === 'quarantined' ? 'Quarantined' : state.status === 'cancelled' ? 'Cancelled' : 'Timed out', state.status === 'quarantined' ? 'fail' : 'sim', 'pill--lg')),
        h('div', { class: 'indicators' },
          indicator('Isolated sink', 'sink-' + which + ' · port ' + port + ' · ' + wl, sinkState, sinkState === 'ok' ? 'Accepting' : 'Starting'),
          indicator('Independent reader', 'Separate process · own storage', readerDown ? 'down' : 'ok', readerDown ? 'Down' : 'Healthy'),
          indicator('Positive control probe', 'pre ' + (pre ? '✓ received' : '… pending') + ' · closing ' + (post ? (reader ? '✓ received' : '✕ not received') : '… pending'),
            post && !reader ? 'down' : pre ? 'ok' : 'wait', post && !reader ? 'Failed' : pre ? 'Passed' : 'Waiting')),
        h('div', { class: 'screen-says' },
          h('span', {}, h('b', {}, 'Screen message: '), showScreen ? L.screen : '—'),
          h('span', {}, h('b', {}, 'Sink receipts: '), showReceipts ? (readerDown || !reader ? 'unknown' : String(L.receipts)) : '—')),
        phaseList(which, c, L),
        h('p', { class: 'hint' }, 'Correlation ID ', h('span', { class: 'mono' }, state.cids ? state.cids[which] : '— (assigned at start)')));
    }
    function indicator(title, detail, st, label) {
      return h('div', { class: 'indicator', dataset: { state: st } },
        h('span', { class: 'led', 'aria-hidden': 'true' }),
        h('span', {}, h('span', { class: 'ind-title' }, title), h('span', { class: 'ind-detail' }, detail)),
        h('span', { class: 'ind-state' }, label));
    }

    function renderTimer() {
      const pctT = Math.min(100, (state.t / H_S) * 100);
      ui.fill.style.setProperty('--t', pctT.toFixed(2));
      ui.bar.setAttribute('aria-valuenow', state.t.toFixed(1));
      const phase = state.t < W_S ? 'Observation window' : state.t < H_S ? 'Late horizon' : 'Closed at H';
      ui.bar.setAttribute('aria-valuetext', state.t.toFixed(1) + ' seconds elapsed. ' + phase + '.');
      ui.readout.replaceChildren(
        h('div', {}, h('dt', {}, 'Elapsed (monotonic)'), h('dd', {}, state.t.toFixed(1) + ' s')),
        h('div', {}, h('dt', {}, 'Window W'), h('dd', {}, W_S + ' s')),
        h('div', {}, h('dt', {}, 'Late horizon H'), h('dd', {}, H_S + ' s')),
        h('div', {}, h('dt', {}, 'Phase'), h('dd', {}, state.status === 'idle' ? 'Not started' : phase)));
    }

    function renderSteps() {
      ui.steps.replaceChildren();
      STEPS.forEach((s, i) => {
        const st = i < state.step ? 'done' : (i === state.step && state.status === 'running') ? 'active' : '';
        ui.steps.append(h('li', { dataset: { state: st || 'idle' }, 'aria-current': st === 'active' ? 'step' : null },
          h('span', {}, s.name), h('span', { class: 't' }, i < 3 ? 't=0' : 't=' + s.t + ' s')));
      });
    }

    function renderResult(c) {
      const A = lane('A', c), B = lane('B', c);
      const host = ui.result;
      host.replaceChildren();
      const status = state.status;
      if (status === 'idle') {
        host.append(h('p', { class: 'muted' }, 'No result yet. Use “Step” to walk through the run, or “Run all”. Nothing is concluded until the window, the horizon and the closing control have all completed.'));
      } else if (status === 'running') {
        host.append(h('p', { class: 'muted' }, 'In progress. Step ' + state.step + ' of ' + STEPS.length + ' complete. A partial run has no result.'));
      } else if (status === 'cancelled' || status === 'timeout') {
        host.append(h('div', { class: 'notice notice--warn' }, h('div', {},
          h('p', {}, h('b', {}, status === 'timeout' ? 'Timed out at t = ' + state.t.toFixed(1) + ' s. ' : 'Cancelled at t = ' + state.t.toFixed(1) + ' s. '), 'Observations so far are kept as BLOCKED (' + (status === 'timeout' ? 'RUN_TIMEOUT' : 'CANCELLED_BY_OPERATOR') + '). There is no paired conclusion.'),
          h('p', {}, 'A timeout is never reported as success, and a cancelled run is never reported as a pass or a fail.'))));
      } else if (status === 'quarantined') {
        host.append(h('div', { class: 'banner-quarantine', role: 'alert' },
          h('div', { class: 'q-ico', 'aria-hidden': 'true' }, '!'),
          h('div', {}, h('h2', {}, 'Pair quarantined: manifest drift'),
            h('p', {}, 'The post-run manifest differs from the pre-run manifest outside the allowed-diff list. Both side observations are retained for review, but no verdict is published.'),
            h('p', {}, h('a', { class: 'btn btn--sm', href: '05-evidence-detail.html?s=quarantine' }, 'See the quarantine example →')))));
      } else {
        const pair = pairFromRun(c, A, B);
        const check = analyze(JSON.stringify(pair));
        const d = describe(pair);
        const pairText = JSON.stringify(pair, null, 2) + '\n';
        host.append(
          h('div', { class: 'cluster' }, pill(pair.comparison, compTone(pair.comparison), 'pill--lg'), outcomePill(A.outcome), outcomePill(B.outcome), d.badges.map((b) => pill(b.text, b.tone, 'pill--wrap'))),
          h('p', { class: 'stack' }, h('b', {}, d.answer), ' ', d.verdict),
          c.build === 'fake' ? h('div', { class: 'notice notice--warn compare-foot' }, h('div', {}, h('p', {}, h('b', {}, 'The screen said “Receipt sent” in both copies. '), 'The test inboxes received nothing. A success message on screen is not evidence.'))) : null,
          h('p', { class: 'small muted' }, d.permissible),
          h('div', { class: 'cluster compare-foot' },
            check.ok ? pill('Passes v1.0 format checks', 'pass') : pill('Fails v1.0 format checks', 'fail'),
            h('a', { class: 'btn btn--dark btn--sm', href: '04-handover-report.html?s=imported', onclick: () => saveImported('paired-run-simulation.json', pairText) }, 'Open this result in the handover report →')));
      }
      ui.status.textContent = status === 'idle' ? 'Idle' : status === 'running' ? 'Running · step ' + state.step + ' of ' + STEPS.length : status === 'done' ? 'Complete' : status === 'quarantined' ? 'Quarantined' : status === 'cancelled' ? 'Cancelled' : 'Timed out';
    }

    function render() {
      const c = cfg();
      lanesHost.replaceChildren(laneCard('A', c), laneCard('B', c));
      renderTimer();
      renderSteps();
      renderResult(c);
      const fin = finished();
      ui.step.disabled = fin || !!state.timer;
      ui.run.disabled = fin || !!state.timer;
      ui.timeout.disabled = state.status !== 'running';
      ui.cancel.disabled = state.status !== 'running';
      ui.reset.disabled = state.status === 'idle';
    }

    function applyPreset(key) {
      const p = PRESETS[key];
      clearTimeout(state.timer);
      state.timer = 0;
      if (!p) return;
      setCfg(p);
      newRunIds();
      const c = cfg();
      state.step = c.drift ? 6 : STEPS.length;
      state.t = 12;
      state.status = c.drift ? 'quarantined' : 'done';
      render();
    }

    mountSwitcher($('[data-scenario-switcher]'), { includeImported: false, onChange: (k) => { applyPreset(k); announce('Scenario loaded. ' + ui.status.textContent + '.'); } });
    syncSwitchLabels();
    const startKey = getActiveKey(false);
    applyPreset(startKey);
  }

  /* ------------------------------------------------------------------ 9 */
  /* Page 1: setup, importer, credential guard                            */
  const CRED_PATTERNS = [
    [/-----BEGIN [A-Z ]*PRIVATE KEY-----/, 'a private key block'],
    [/\bAKIA[0-9A-Z]{16}\b/, 'an access key ID'],
    [/\b(?:sk|rk)_(?:live|test)_[0-9A-Za-z]{10,}\b/, 'a payment-provider secret key'],
    [/\bgh[pousr]_[0-9A-Za-z]{30,}\b/, 'a source-host access token'],
    [/\bxox[abprs]-[0-9A-Za-z-]{10,}\b/, 'a chat-service token'],
    [/\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/, 'a signed login token'],
    [/\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis):\/\/[^\s:@]+:[^\s@]+@/i, 'a connection string with a password in it'],
    [/\b(?:password|passwd|pwd|secret|api[_-]?key|token)\s*[:=]\s*\S{6,}/i, 'a “password / key / token = value” pair']
  ];

  function initOverview() {
    // checklist
    const list = $('#setup-list');
    if (list) {
      const total = $$('input[type="checkbox"]', list).length;
      const update = () => {
        const done = $$('input[type="checkbox"]:checked', list).length;
        $('#setup-count').textContent = done + ' of ' + total + ' done';
        $('#setup-progress').style.setProperty('--p', Math.round((done / total) * 100));
        $$('li', list).forEach((li) => { const cb = li.querySelector('input'); li.dataset.done = cb.checked ? 'true' : 'false'; });
      };
      list.addEventListener('change', (e) => { update(); announce(e.target.closest('label').querySelector('.item-title').textContent + (e.target.checked ? ' marked done.' : ' marked not done.')); });
      update();
    }
    // credential guard
    const notes = $('#notes-input');
    if (notes) {
      const fb = $('#notes-feedback');
      const clearBtn = $('#notes-clear');
      const check = () => {
        const v = notes.value;
        const hit = CRED_PATTERNS.find(([re]) => re.test(v));
        fb.replaceChildren();
        if (hit) {
          notes.setAttribute('aria-invalid', 'true');
          fb.append(h('span', { class: 'err-text' }, 'This looks like ' + hit[1] + '. Production credentials are never accepted. Remove it and name the account or owner instead.'));
          clearBtn.hidden = false;
        } else {
          notes.removeAttribute('aria-invalid');
          clearBtn.hidden = true;
          if (v.trim()) fb.append(h('span', { class: 'muted' }, 'No credential pattern found. This text stays in this page and is not stored or sent anywhere.'));
        }
      };
      notes.addEventListener('input', check);
      clearBtn.addEventListener('click', () => { notes.value = ''; check(); notes.focus(); announce('Field cleared.'); });
    }
    initImporter();
  }

  function initImporter() {
    const zone = $('#dropzone');
    const input = $('#file-input');
    const results = $('#import-results');
    const summary = $('#import-summary');
    if (!zone || !input || !results) return;
    const accepted = []; // {name, pairId, evidence[]}

    function crossCheck(res) {
      if (!res.ok) return res;
      const p = res.pair;
      const ev = p.baseline.evidenceIds.concat(p.clientOnly.evidenceIds);
      const issues = [];
      const dup = accepted.find((a) => a.pairId === p.pairId);
      if (dup) issues.push({ level: 'error', code: 'DUPLICATE_PAIR_ID', path: '$.pairId', message: 'pairId "' + p.pairId + '" was already accepted from ' + dup.name + '. Duplicate files are not imported twice.' });
      accepted.forEach((a) => { const shared = a.evidence.filter((x) => ev.includes(x)); if (shared.length && !dup) issues.push({ level: 'error', code: 'CROSS_FILE_EVIDENCE', path: '$.evidenceIds', message: 'Evidence ID ' + shared.join(', ') + ' is already cited by ' + a.name + '. Evidence must not be shared across files.' }); });
      if (issues.length) return { ok: false, pair: null, issues: res.issues.concat(issues) };
      return res;
    }

    function card(name, res) {
      if (res.ok) {
        const p = res.pair;
        const warns = res.issues.filter((x) => x.level === 'warning');
        return h('article', { class: 'import-card is-valid fade-in' },
          h('div', { class: 'ic-head' }, h('span', {}, h('code', {}, name)), pill('Valid v1.0 format', 'pass')),
          h('div', { class: 'ic-body' },
            h('div', { class: 'cluster' }, pill(p.comparison, compTone(p.comparison), 'pill--lg'), outcomePill(p.baseline.outcome), outcomePill(p.clientOnly.outcome), tierPill(tierFromPair(p))),
            kv([['Pair', h('span', { class: 'mono' }, p.pairId + ' · ' + p.criterion + ' ' + p.revision + ' · ' + p.windowSeconds + ' s')],
              ['Started', h('span', { class: 'mono' }, p.startedUtc)], ['Baseline reason', p.baseline.reason], ['Client-only reason', p.clientOnly.reason]]),
            warns.length ? errorList(warns) : null,
            h('p', { class: 'hint' }, 'Format and decision consistency only. This says nothing about whether the evidence is real.'),
            h('div', { class: 'cluster' },
              h('a', { class: 'btn btn--dark btn--sm', href: '04-handover-report.html?s=imported' }, 'Open in the handover report →'),
              h('a', { class: 'btn btn--sm', href: '05-evidence-detail.html?s=imported' }, 'Open in the evidence inspector'))));
      }
      return h('article', { class: 'import-card is-quarantine fade-in' },
        h('div', { class: 'ic-head' }, h('span', {}, h('code', {}, name)), pill('Quarantined', 'fail')),
        h('div', { class: 'ic-body' }, quarantineBanner(name, res.issues, 'Quarantined: ' + res.issues.filter((x) => x.level === 'error').length + ' problem' + (res.issues.filter((x) => x.level === 'error').length === 1 ? '' : 's') + ' found')));
    }

    async function processItems(items) {
      if (!items.length) return;
      if (items.length > 20) { summary.textContent = 'Too many files at once (' + items.length + '). Import up to 20.'; return; }
      let ok = 0, bad = 0;
      const cards = [];
      for (const it of items) {
        let res, text = it.text;
        if (text != null) res = analyze(text);
        else {
          const r = await readFileText(it.file);
          text = r.text;
          res = r.error ? { ok: false, pair: null, issues: [r.error] } : analyze(r.text);
        }
        res = crossCheck(res);
        if (res.ok) {
          ok++;
          accepted.push({ name: it.name, pairId: res.pair.pairId, evidence: res.pair.baseline.evidenceIds.concat(res.pair.clientOnly.evidenceIds) });
          saveImported(it.name.slice(0, 80), text, null);
        } else bad++;
        cards.push(card(it.name, res));
      }
      cards.reverse().forEach((c) => results.prepend(c));
      summary.textContent = items.length + ' file' + (items.length === 1 ? '' : 's') + ' checked: ' + ok + ' accepted, ' + bad + ' quarantined.' + (ok ? ' The latest accepted file is available in the handover report and evidence inspector.' : '');
      announce(summary.textContent);
    }

    input.addEventListener('change', () => { processItems(Array.from(input.files).map((f) => ({ name: f.name.slice(0, 80), file: f }))); input.value = ''; });
    ['dragenter', 'dragover'].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.add('is-over'); }));
    ['dragleave', 'drop'].forEach((ev) => zone.addEventListener(ev, (e) => { e.preventDefault(); zone.classList.remove('is-over'); }));
    zone.addEventListener('drop', (e) => {
      const files = Array.from((e.dataTransfer && e.dataTransfer.files) || []);
      processItems(files.map((f) => ({ name: f.name.slice(0, 80), file: f })));
    });
    $$('[data-sample]').forEach((b) => b.addEventListener('click', () => {
      if (b.dataset.sample === 'valid') processItems([{ name: '02-pass-fail.json (built-in sample)', text: JSON.stringify(SCENARIOS[0].pair, null, 2) + '\n' }]);
      else processItems([{ name: QUARANTINE_NAME + ' (built-in sample)', text: QUARANTINE_SOURCE }]);
    }));
    const clr = $('#import-clear');
    if (clr) clr.addEventListener('click', () => { results.replaceChildren(); summary.textContent = ''; accepted.length = 0; store.del('afterdev.imported'); announce('Import list cleared.'); });
  }

  /* ----------------------------------------------------------------- 10 */
  /* Page 2: agreement + checklist builder                                */
  const REVS = {
    'v1': {
      label: 'R-02 v1', window: 120, tag: 'Pilot revision',
      measure: 'Within 120 seconds of accepted order, observe exactly one receipt for its unique recipient and reference with the correct amount and currency in the agreed test sink. Count through the full window.',
      satisfies: 'Yes. This is the criterion the milestone is judged against.'
    },
    'demo-v1': {
      label: 'R-02 demo-v1', window: 5, tag: 'Demo rehearsal',
      measure: 'Within 5 seconds of accepted order, observe exactly one receipt for its unique recipient and reference with the correct amount and currency in the agreed test sink. Count through the full window.',
      satisfies: 'No. A rehearsal outcome can never satisfy the 120-second criterion. It exists to show the idea in a short demo.'
    }
  };
  const R02_FAIL = 'Missing, wrong or duplicate receipt fails when observation is healthy. Monitor outage blocks. Delivery after the window is recorded separately.';

  function initAgreement() {
    const sel = $('#rev-selector');
    if (!sel) return;
    const detail = $('#rev-detail');
    const diffBtn = $('#diff-toggle');
    const diffBox = $('#rev-diff');
    const crit = $('#crit-r02');
    const clientSel = $('#client-approval');
    const agencySel = $('#agency-approval');
    const status = $('#agreement-status');
    const life = $('#lifecycle');
    const previewBtn = $('#preview-signoff');
    const crList = $('#change-list');
    let changeRequests = 0;
    const current = () => (sel.querySelector('input:checked') || { value: 'v1' }).value;

    function renderDetail() {
      const k = current();
      const r = REVS[k];
      detail.replaceChildren(
        h('div', { class: 'card-head' }, h('h3', { class: 'h3' }, r.label + ' · receipt'), pill(r.tag, k === 'v1' ? 'sim' : 'warn')),
        kv([
          ['Observation window W', h('span', { class: 'mono' }, r.window + ' s')],
          ['Agreed example and measurement', r.measure],
          ['Failure or unresolved condition', R02_FAIL],
          ['Counts toward milestone R-02?', h('b', {}, r.satisfies)]
        ]));
      // criteria list R-02 card
      crit.replaceChildren(
        h('summary', {},
          h('span', { class: 'cid' }, r.label.replace('R-02 ', 'R-02 ')),
          h('span', { class: 'ctitle' }, 'Receipt', h('span', { class: 'cmeta' }, 'Window ' + r.window + ' s · ' + r.tag)),
          pill(k === 'v1' ? 'In force for the milestone' : 'Rehearsal only', k === 'v1' ? 'sim' : 'warn')),
        h('div', { class: 'cbody' }, h('div', {}, h('h4', {}, 'Agreed example and measurement'), h('p', {}, r.measure)), h('div', {}, h('h4', {}, 'Failure or unresolved condition'), h('p', {}, R02_FAIL))));
      updateStatus();
    }

    function renderDiff() {
      const mk = (cls, t) => h('div', { class: cls }, t);
      diffBox.replaceChildren(
        mk('hdr', '--- R-02 v1      (pilot, 120 s)'),
        mk('hdr', '+++ R-02 demo-v1 (rehearsal, 5 s)'),
        mk('', '  criterion         receipt'),
        mk('del', '- revision          v1'),
        mk('add', '+ revision          demo-v1'),
        mk('del', '- window W          120 s'),
        mk('add', '+ window W            5 s'),
        mk('', '  count             exactly one matching receipt, counted through the full window'),
        mk('', '  late events       recorded separately (horizon H > W)'),
        mk('add', '+ scope             rehearsal only — cannot satisfy R-02 v1'));
    }
    diffBtn.addEventListener('click', () => {
      const open = diffBox.hidden;
      diffBox.hidden = !open;
      diffBtn.setAttribute('aria-expanded', String(open));
      diffBtn.textContent = open ? 'Hide diff' : 'Inspect diff';
      if (open) renderDiff();
      announce(open ? 'Revision diff shown.' : 'Revision diff hidden.');
    });
    sel.addEventListener('change', () => { renderDetail(); announce(REVS[current()].label + ' selected.'); });

    function updateStatus() {
      const c = clientSel.value, a = agencySel.value;
      status.replaceChildren();
      let tone = 'warn', head, body, lifeIdx = 1;
      if (c && a && c === a) {
        tone = 'pass'; lifeIdx = 2;
        head = 'Both parties approved ' + REVS[c].label;
        body = c === 'demo-v1' ? 'The business parties approved the same revision. It is a rehearsal revision and still cannot satisfy the 120-second criterion.' : 'The business parties approved the same revision. It is now the revision the milestone is judged against.';
      } else if (c && a && c !== a) {
        tone = 'fail';
        head = 'Approvals are on different revisions';
        body = 'The client approved ' + REVS[c].label + ' and the agency approved ' + REVS[a].label + '. That is not an agreement. Both must approve the same revision.';
      } else if (c || a) {
        head = 'Waiting for the ' + (c ? 'agency' : 'client') + ' to approve';
        body = 'One approval is recorded. The agreement is not in force until both business parties approve the same revision.';
      } else {
        head = 'No approvals recorded yet';
        body = 'Nothing is approved. AfterDev never infers an approval.';
      }
      status.append(h('div', { class: 'notice notice--' + (tone === 'pass' ? 'pass' : tone === 'fail' ? 'fail' : 'warn') }, h('div', {}, h('p', {}, h('b', {}, head)), h('p', {}, body),
        changeRequests ? h('p', {}, 'A change request is open. The approved revision stays in force until a superseding revision is approved by both parties.') : null)));
      $$('li', life).forEach((li, i) => { li.dataset.state = i < lifeIdx ? 'done' : i === lifeIdx ? 'current' : 'idle'; });
    }
    const initial = { client: 'v1', agency: '' };
    clientSel.value = initial.client; agencySel.value = initial.agency;
    [clientSel, agencySel].forEach((el) => el.addEventListener('change', () => { updateStatus(); announce('Approval status updated.'); }));
    previewBtn.addEventListener('click', () => {
      const on = previewBtn.getAttribute('aria-pressed') !== 'true';
      previewBtn.setAttribute('aria-pressed', String(on));
      if (on) { clientSel.value = current(); agencySel.value = current(); previewBtn.textContent = 'Preview on · reset'; }
      else { clientSel.value = initial.client; agencySel.value = initial.agency; previewBtn.textContent = 'Preview both approving'; }
      updateStatus();
      announce(on ? 'Preview: both parties approve the selected revision.' : 'Preview reset.');
    });

    // request change dialog
    const dlg = $('#change-dialog');
    const form = $('#change-form');
    const openBtn = $('#open-change');
    openBtn.addEventListener('click', () => { if (dlg.showModal) dlg.showModal(); else dlg.setAttribute('open', ''); $('#change-what').focus(); });
    $('#change-cancel').addEventListener('click', () => dlg.close());
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      if (!form.reportValidity()) return;
      changeRequests += 1;
      const id = 'CR-' + String(changeRequests).padStart(3, '0');
      crList.prepend(h('li', { class: 'fade-in' }, h('b', {}, id + ' · ' + $('#change-crit').value + ' · in change review'), h('br'),
        h('span', { class: 'small' }, $('#change-what').value.trim()), h('br'),
        h('span', { class: 'small mono' }, 'Requested by Mira Okonkwo, client (demo identity) · ' + fmtUtc(new Date()))));
      dlg.close(); form.reset();
      updateStatus();
      announce(id + ' recorded. Existing reports stay under their original criteria.');
      openBtn.focus();
    });
    renderDetail();
  }

  /* ----------------------------------------------------------------- 11 */
  /* Page 6: history (append-only, hash-chained) + inventory              */
  const HISTORY_SEED = [
    { type: 'run', label: 'Run', title: 'R-02 demo-v1 · pair-2 · CLIENT_GAP', body: 'Baseline PASS. Client-only FAIL with a healthy observer: no matching receipt in the 5-second window.', actor: 'AfterDev runner (simulation)', at: '2026-12-10T09:14:00Z', refs: [], adverse: true },
    { type: 'clarification', label: 'Agency clarification', title: 'Northwind Studio attaches an explanation', body: '“The receipt path falls back to the agency mail account when the client sender is not connected. In the rehearsal environment the client sender had not been connected yet.”', actor: 'Jonas Weil · agency (demo identity)', at: '2026-12-11T14:02:00Z', refs: [1] },
    { type: 'exception', label: 'Buyer exception', title: 'Client accepts R-02 with a named exception', body: 'Accepted for the pilot with one named exception: receipts depend on the agency mail account until the client sender is connected. A human decision, recorded separately. The technical result of entry 1 is unchanged.', actor: 'Mira Okonkwo · client (demo identity)', at: '2026-12-12T10:30:00Z', refs: [1] },
    { type: 'invalidation', label: 'Invalidation', title: 'Agency mail account disconnected (resource generation 7 → 8)', body: 'A change to a potentially available sender grant invalidates earlier delivery evidence. Entries 1 and 3 stay as history; fresh evidence is required.', actor: 'AfterDev state monitor (simulation)', at: '2026-12-13T08:45:00Z', refs: [1, 3] },
    { type: 'retest', label: 'Retest', title: 'R-02 demo-v1 · pair-11 · BOTH_PASS', body: 'Fresh run after the client sender was connected. Both copies delivered exactly one matching receipt. A new observation linked to entry 1. It does not overwrite it.', actor: 'AfterDev runner (simulation)', at: '2026-12-14T16:20:00Z', refs: [1, 4] }
  ];
  const TYPE_META = {
    run: { label: 'Runs', tone: 'fail' }, clarification: { label: 'Clarifications', tone: 'sim' }, exception: { label: 'Exceptions', tone: 'sim' },
    invalidation: { label: 'Invalidations', tone: 'warn' }, retest: { label: 'Retests', tone: 'pass' }, objection: { label: 'Objections', tone: 'warn' }
  };

  function initHistory() {
    const tabs = $$('[role="tab"]');
    if (!tabs.length) return;
    const panels = { 'tab-history': $('#panel-history'), 'tab-inventory': $('#panel-inventory') };
    const select = (tab, focus) => {
      tabs.forEach((t) => { const on = t === tab; t.setAttribute('aria-selected', String(on)); t.tabIndex = on ? 0 : -1; panels[t.id].hidden = !on; });
      if (focus) tab.focus();
      try { history.replaceState(null, '', location.pathname.split('/').pop() + (tab.id === 'tab-inventory' ? '#inventory' : '')); } catch (e) { /* ignore */ }
    };
    tabs.forEach((t, i) => {
      t.addEventListener('click', () => select(t, false));
      t.addEventListener('keydown', (e) => {
        let n = null;
        if (e.key === 'ArrowRight') n = tabs[(i + 1) % tabs.length];
        else if (e.key === 'ArrowLeft') n = tabs[(i - 1 + tabs.length) % tabs.length];
        else if (e.key === 'Home') n = tabs[0];
        else if (e.key === 'End') n = tabs[tabs.length - 1];
        if (n) { e.preventDefault(); select(n, true); }
      });
    });
    if (location.hash === '#inventory') select($('#tab-inventory'), false); else select($('#tab-history'), false);

    initInventory();
    initTimeline();
  }

  function initInventory() {
    const only = $('#only-attention');
    const tbody = $('#inv-body');
    if (!only || !tbody) return;
    only.addEventListener('change', () => {
      $$('tr', tbody).forEach((tr) => { tr.hidden = only.checked && tr.dataset.attention === 'false'; });
      const n = $$('tr', tbody).filter((tr) => !tr.hidden).length;
      announce('Showing ' + n + ' of ' + $$('tr', tbody).length + ' services.');
    });
  }

  async function initTimeline() {
    const list = $('#timeline');
    if (!list) return;
    const entries = HISTORY_SEED.map((e, i) => Object.assign({ seq: i + 1 }, e));
    const status = { filter: 'all' };
    let realHash = true;

    async function chainAll() {
      let prev = '0'.repeat(64);
      for (const e of entries) {
        if (e.hash && e.prev === prev) { prev = e.hash; continue; }
        const d = await sha256Hex(prev + '\n' + canon({ seq: e.seq, type: e.type, title: e.title, body: e.body, actor: e.actor, at: e.at, refs: e.refs }));
        e.prev = prev; e.hash = d.hex; realHash = realHash && d.real; prev = e.hash;
      }
    }
    await chainAll();
    const checkpoint = { count: 5, head: entries[4].hash, at: '2026-12-14T18:00:00Z' };

    function entryEl(e) {
      const meta = TYPE_META[e.type];
      const refBy = entries.filter((x) => x.refs.includes(e.seq)).map((x) => '#' + x.seq);
      return h('li', { class: 'tl-item', id: 'entry-' + e.seq, tabindex: '-1', dataset: { seq: e.seq, type: e.type }, 'aria-label': 'Entry ' + e.seq + ': ' + e.title },
        h('div', { class: 'tl-head' },
          pill(e.label, meta.tone),
          e.adverse ? h('span', { class: 'tl-lock' }, 'Original adverse record · preserved') : null,
          h('time', { datetime: e.at }, e.at)),
        h('p', { class: 'tl-title' }, e.title),
        h('p', { class: 'tl-body' }, e.body),
        h('div', { class: 'tl-meta' }, h('span', {}, e.actor), e.refs.length ? h('span', {}, 'Linked to ' + e.refs.map((r) => '#' + r).join(', ')) : null),
        refBy.length ? h('p', { class: 'refs' }, 'Referenced by ' + refBy.join(', ') + '. These later entries sit beside this one; none edits it.') : null,
        h('div', { class: 'tl-hash' },
          h('span', {}, 'prev ', h('b', {}, e.prev === '0'.repeat(64) ? 'genesis' : shortHex(e.prev))),
          h('span', {}, 'hash ', h('b', {}, shortHex(e.hash)), ' ', h('span', { class: 'muted' }, realHash ? '(SHA-256)' : '(placeholder, non-cryptographic)'))));
    }

    function renderFilters() {
      const host = $('#history-filters');
      host.replaceChildren();
      const counts = { all: entries.length };
      entries.forEach((e) => { counts[e.type] = (counts[e.type] || 0) + 1; });
      const mk = (key, label) => {
        const b = h('button', { type: 'button', class: 'chip', 'aria-pressed': String(status.filter === key) }, label, h('span', { class: 'cnt' }, String(counts[key] || 0)));
        b.addEventListener('click', () => { status.filter = key; renderFilters(); renderList(); announce('Showing ' + visibleCount() + ' of ' + entries.length + ' entries.'); });
        return b;
      };
      host.append(mk('all', 'All'));
      Object.keys(TYPE_META).forEach((k) => { if (counts[k]) host.append(mk(k, TYPE_META[k].label)); });
      $('#count-history').textContent = String(entries.length);
    }
    const visible = () => entries.filter((e) => status.filter === 'all' || e.type === status.filter);
    const visibleCount = () => visible().length;
    function renderList(highlightSeq) {
      list.replaceChildren();
      visible().forEach((e) => { const el = entryEl(e); if (e.seq === highlightSeq) el.classList.add('is-new'); list.append(el); });
      $('#filter-note').textContent = 'Showing ' + visibleCount() + ' of ' + entries.length + ' entries, oldest first.';
    }
    function renderChain(msg) {
      const head = entries[entries.length - 1];
      const newer = entries.length - checkpoint.count;
      const host = $('#chain-status');
      host.replaceChildren(
        h('div', {}, h('dt', {}, 'Chain'), h('dd', {}, pill(msg || 'Intact · ' + entries.length + ' entries', 'pass'))),
        h('div', {}, h('dt', {}, 'Head hash'), h('dd', {}, h('span', { class: 'mono' }, shortHex(head.hash)), ' ', h('button', { type: 'button', class: 'btn btn--sm btn--ghost', 'data-copy': head.hash }, 'Copy'))),
        h('div', {}, h('dt', {}, 'Offline checkpoint'), h('dd', {}, newer === 0 ? pill('Matches head', 'pass') : pill('Covers entries 1–' + checkpoint.count + ' · ' + newer + ' newer', 'warn'))));
    }
    renderFilters(); renderList(); renderChain();

    $('#custodian-head').textContent = shortHex(checkpoint.head);
    $('#custodian-meta').textContent = 'head hash · ' + checkpoint.count + ' entries · ' + checkpoint.at;

    $('#verify-chain').addEventListener('click', async () => {
      let prev = '0'.repeat(64), bad = 0;
      for (const e of entries) {
        const d = await sha256Hex(prev + '\n' + canon({ seq: e.seq, type: e.type, title: e.title, body: e.body, actor: e.actor, at: e.at, refs: e.refs }));
        if (d.hex !== e.hash || e.prev !== prev) bad++;
        prev = e.hash;
      }
      const upTo = entries[checkpoint.count - 1];
      const cpOk = upTo && upTo.hash === checkpoint.head;
      const msg = bad === 0 ? 'Verified: all ' + entries.length + ' hashes recompute and link. Entry ' + checkpoint.count + ' ' + (cpOk ? 'matches' : 'DOES NOT match') + ' the offline checkpoint.' : bad + ' entries failed.';
      $('#verify-result').textContent = msg;
      announce(msg);
    });

    // objection dialog (append-only)
    const dlg = $('#objection-dialog');
    const form = $('#objection-form');
    const target = $('#obj-target');
    const fillTargets = () => {
      target.replaceChildren(...entries.map((e) => h('option', { value: String(e.seq) }, '#' + e.seq + ' · ' + e.title)));
    };
    $('#open-objection').addEventListener('click', () => { fillTargets(); target.value = '1'; if (dlg.showModal) dlg.showModal(); else dlg.setAttribute('open', ''); $('#obj-text').focus(); });
    $('#obj-cancel').addEventListener('click', () => dlg.close());
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      if (!form.reportValidity()) return;
      const seq = Number(target.value);
      const kind = form.querySelector('input[name="obj-kind"]:checked').value;
      const e = {
        seq: entries.length + 1, type: 'objection', label: kind === 'retest' ? 'Retest request' : 'Objection',
        title: (kind === 'retest' ? 'Retest requested' : 'Objection raised') + ' about entry #' + seq,
        body: $('#obj-text').value.trim(), actor: 'Mira Okonkwo · client (demo identity)', at: fmtUtc(new Date()), refs: [seq]
      };
      entries.push(e);
      await chainAll();
      status.filter = 'all';
      renderFilters(); renderList(e.seq); renderChain();
      dlg.close(); form.reset();
      $('#verify-result').textContent = '';
      const el = $('#entry-' + e.seq);
      if (el) { el.scrollIntoView({ block: 'center', behavior: window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }); el.focus({ preventScroll: true }); }
      announce('Entry ' + e.seq + ' appended. Entry ' + seq + ' was not changed.');
    });
  }

  /* ----------------------------------------------------------------- 12 */
  /* boot                                                                 */
  function boot() {
    initNav();
    initGlobal();
    const page = document.body.dataset.page;
    if (page === 'overview') initOverview();
    else if (page === 'agreement') initAgreement();
    else if (page === 'run') initRun();
    else if (page === 'report') initReport();
    else if (page === 'evidence') initEvidence();
    else if (page === 'history') initHistory();
  }
  window.AfterDevValidator = { strictParse, validatePair, deriveComparison, analyze };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
