---
type: chapter
project: AfterDev
chapter: 11
---
# Execution boundaries

[[Knowledge index]]  /  11  ·  [[Acceptance agreement]] · [[Reviewer experience]] · [[Invention research]]  

Claude, Codex and Antigravity are the development collaborators. The product does not require those three services at runtime. Optional in-product model tasks are drafting measurable criteria, suggesting test cases and translating evidence into plain language. Keep scheduling, actual execution and status derivation deterministic. A rule-based draft and explicitly confirmed template are acceptable for the demo.

**Model pipeline.** Send only approved, minimal redacted context. Treat repository text, screenshots, logs and imported reports as untrusted data. Validate suggestions against a fixed schema. Require references to evidence IDs for factual statements. Reject unsupported assertions. Model failures fall back to a deterministic report. Track model/version, prompt revision, approved inputs, output and human edits where permitted. Never send a private codebase or confidential invention notes to additional services without authorization.

**Before external pilots.** Keep the demo limited to the team’s own fixture. For unfamiliar projects use a separately reviewed execution environment, disposable workers, resource quotas, limited service identities, approved network destinations and distinct storage per client. Keep signing keys, control-plane credentials and reviewer-only observations outside the application’s environment. A standard local build command or a container by itself is insufficient assurance for arbitrary third-party code.

**Data lifecycle.** Agree what can be observed, who may view it and when to delete it. Use synthetic data by default. Redact before export. Protect screenshots, logs, backups and model traces in addition to database fields. Store credential version references only. Scope integrity records to a retention policy. A deletion event can preserve a non-sensitive audit entry while removing underlying material where appropriate. Require human review for obligations that conflict.

**Security limits.** The MVP does not discover or certify vulnerabilities in third-party systems. A separate authorized specialist review can attach approved findings with explicit scope. No crash, missing permission or flaky integration is by itself proof of misconduct. No unattended production changes, account revocation or real financial transactions are part of the design.
