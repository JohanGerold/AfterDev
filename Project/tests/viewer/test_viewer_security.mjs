/**
 * Automated security, hygiene, and verdict cross-check tests for Project/viewer/codex-design/.
 * Run: node Project/tests/viewer/test_viewer_security.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const projectRoot = path.resolve(__dirname, '..', '..');
const viewerDir = path.join(projectRoot, 'viewer', 'codex-design');
const specDir = path.join(projectRoot, 'spec');

const jsFiles = ['afterdev-api.js', 'codex-startup.js', 'live-report.js'];
const htmlFiles = ['index.html', 'check.html'];

// 1. Zero unsafe DOM sinks across all viewer JS files
const UNSAFE_PATTERNS = [
  /\binnerHTML\b/,
  /\bouterHTML\b/,
  /\binsertAdjacentHTML\b/,
  /\bdocument\.write\b/,
  /\beval\s*\(/,
  /\bnew\s+Function\b/
];
for (const f of jsFiles) {
  const src = fs.readFileSync(path.join(viewerDir, f), 'utf8');
  for (const pat of UNSAFE_PATTERNS) {
    if (pat.test(src)) throw new Error(`Unsafe sink ${pat} found in ${f}`);
  }
}

// 2. Zero emojis across viewer JS and main client HTML files
const EMOJI_RE = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}]/u;
for (const f of [...jsFiles, ...htmlFiles]) {
  const src = fs.readFileSync(path.join(viewerDir, f), 'utf8');
  if (EMOJI_RE.test(src)) throw new Error(`Emoji found in ${f}`);
}

// 3. Check #progress in check.html never starts with #passed icons
const checkHtml = fs.readFileSync(path.join(viewerDir, 'check.html'), 'utf8');
const progressBlock = checkHtml.slice(checkHtml.indexOf('<section id="progress"'), checkHtml.indexOf('<section id="result"'));
if (progressBlock.includes('#passed')) {
  throw new Error('Honesty bug: #progress section in check.html must not contain #passed icons');
}

// 4. Test AfterDevAPI.crossCheckHeadline, labelForCriterion, and buildDeveloperFixBrief
const apiSrc = fs.readFileSync(path.join(viewerDir, 'afterdev-api.js'), 'utf8');
const sandbox = {
  window: {},
  location: { protocol: 'http:', origin: 'http://127.0.0.1:8787' },
  sessionStorage: { getItem: () => null, setItem() {} },
  fetch: async () => { throw new Error('unexpected fetch'); },
  console
};
sandbox.globalThis = sandbox;
vm.runInNewContext(apiSrc, sandbox, { filename: 'afterdev-api.js' });
const api = sandbox.window.AfterDevAPI;

const labels = JSON.parse(fs.readFileSync(path.join(specDir, 'viewer-labels.json'), 'utf8'));
const verdictMap = JSON.parse(fs.readFileSync(path.join(specDir, 'verdict-map.v1.json'), 'utf8'));

// Verify criterion-specific labels differ between R-01, R-02-confirm, and R-05 (fixes receipt-only bug)
const l1 = api.labelForCriterion('R-01', labels);
const l2 = api.labelForCriterion('R-02-confirm', labels);
const l5 = api.labelForCriterion('R-05', labels);
if (new Set([l1, l2, l5]).size !== 3) {
  throw new Error(`Criterion labels are not distinct: ${l1} | ${l2} | ${l5}`);
}

// Verify buildDeveloperFixBrief omits HTML and lists failing criteria
const sampleResult = {
  headline: 'Fix these issues before paying',
  headlineKey: 'needs_fixing',
  buildDigestShort: 'abcdef123456',
  stale: false,
  rows: [
    { criterion: 'R-01', required: true, status: 'PASSED', reasonCodes: [] },
    { criterion: 'R-05', required: true, status: 'FAILED', reasonCodes: ['PAYEE_AGENCY'], explanation: 'Payment QR points to agency VPA.' }
  ]
};
const brief = api.buildDeveloperFixBrief(sampleResult, labels);
if (!brief.includes('[R-05]') || !brief.includes('abcdef123456')) {
  throw new Error('Developer fix brief missing expected criterion/build details');
}
const cc = api.crossCheckHeadline(sampleResult, verdictMap);
if (!cc.checked || !cc.matches || cc.expectedKey !== 'needs_fixing') {
  throw new Error(`crossCheckHeadline failed: ${JSON.stringify(cc)}`);
}

// Check forbidden words are absent from verdict headlines in verdictMap
for (const headline of Object.values(verdictMap.headlines)) {
  if (/\b(verified|safe to pay|approved)\b/i.test(headline)) {
    throw new Error(`Forbidden term in headline: ${headline}`);
  }
}

console.log('Viewer security & logic audit passed: 0 unsafe sinks, 0 emojis, neutral #progress verified, distinct criterion labels verified, headline cross-check passed.');
