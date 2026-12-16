/**
 * Cross-language contract parity test (JavaScript viewer strictParse + validatePair
 * vs Claude's shared malformed-input corpus + M0 examples).
 * Run: node Project/tests/viewer/test_parity.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const projectRoot = path.resolve(__dirname, '..', '..');
const appJsPath = path.join(projectRoot, 'viewer', 'design', 'app.js');
const corpusDir = path.join(projectRoot, 'tests', 'oracle', 'malformed-input');
const examplesDir = path.join(projectRoot, 'examples');

// Load strictParse, validatePair, deriveComparison, analyze directly from Project/viewer/design/app.js
const appSrc = fs.readFileSync(appJsPath, 'utf8');
const sandbox = {
  window: { addEventListener() {}, matchMedia: null, crypto: null, location: { search: '', hash: '' } },
  document: {
    readyState: 'loading',
    body: { dataset: {} },
    querySelector: () => null,
    querySelectorAll: () => [],
    addEventListener() {},
    createElement: () => ({ setAttribute() {}, append() {} }),
  },
  sessionStorage: { getItem: () => null, setItem() {}, removeItem() {} },
  navigator: {},
  console,
  setTimeout,
  clearTimeout,
};
sandbox.globalThis = sandbox;
vm.runInNewContext(appSrc, sandbox, { filename: 'app.js' });
const api = sandbox.window.AfterDevValidator;
if (!api || typeof api.analyze !== 'function') {
  throw new Error('Failed to load AfterDevValidator from Project/viewer/design/app.js');
}

const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });

function validateBytes(buf) {
  let text;
  try {
    text = decoder.decode(buf);
  } catch (e) {
    return { ok: false, reason: 'UTF-8 decode failed: ' + e.message };
  }
  const res = api.analyze(text);
  return { ok: res.ok, issues: res.issues };
}

// 1. All 9 M0 examples must pass
const exFiles = fs.readdirSync(examplesDir).filter((f) => f.endsWith('.json')).sort();
if (exFiles.length !== 9) throw new Error(`Expected 9 examples, found ${exFiles.length}`);
for (const f of exFiles) {
  const res = validateBytes(fs.readFileSync(path.join(examplesDir, f)));
  if (!res.ok) throw new Error(`JS rejected valid example ${f}: ${JSON.stringify(res.issues)}`);
}

// 2. Shared corpus manifest
const manifest = JSON.parse(fs.readFileSync(path.join(corpusDir, 'manifest.json'), 'utf8'));
let validAccepted = 0;
for (const entry of manifest.valid) {
  const res = validateBytes(fs.readFileSync(path.join(corpusDir, entry.file)));
  if (!res.ok) throw new Error(`JS rejected valid corpus file ${entry.file}: ${JSON.stringify(res.issues)}`);
  validAccepted++;
}

let invalidRejected = 0;
const failures = [];
for (const entry of manifest.invalid) {
  const res = validateBytes(fs.readFileSync(path.join(corpusDir, entry.file)));
  if (res.ok) {
    failures.push(entry.file);
  } else {
    invalidRejected++;
  }
}

if (failures.length > 0) {
  throw new Error(`JS accepted invalid corpus files: ${failures.join(', ')}`);
}

console.log(`Corpus parity (JS): 9/9 examples accepted, ${validAccepted}/${manifest.valid.length} valid accepted, ${invalidRejected}/${manifest.invalid.length} invalid rejected.`);
