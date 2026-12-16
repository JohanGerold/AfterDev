---
type: chapter
project: AfterDev
chapter: 10
---
# Evidence invalidation

[[Knowledge index]]  /  10  ·  [[Paired execution]] · [[Evaluation protocol]] · [[Open research]]  

The original GRU analogy meant retain, reset and update. Implement these operations as explicit evidence rules first. No learned model has been demonstrated. Begin with relational tables and typed edges. Keep event history alongside the latest view.

~~~text
R-02 → checked by receipt test → observed by inbox reader
     → uses order service → dispatch queue → sender configuration
     → depends on client mail grant and possible agency fallback
R-01 → checked by restart query → uses orders table and storage volume
~~~

**Change inputs** include source and schema diffs, dependency locks, environment versions, permissions, account control, configuration, observer status, criterion changes, test changes, time expiry and contradictions. Use an authorized status feed when available. Reconcile periodically against a fresh inventory to catch missing events. If no reliable signal exists, record that limitation and recheck at decision time.

~~~text
on_event(e):
    store e once and reject older state replacing newer state
    determine known direct and downstream dependencies
    if affected scope cannot be bounded:
        invalidate the broader potentially affected set
    append invalidation reasons without deleting original results
    schedule mandatory checks and affected observations
    include expired evidence and evidence lacking required preconditions
    preserve original age, release and origin on every reused finding

on_finish(run):
    compare the current versions of assumptions with the run snapshot
    if incompatible, preserve the result as historical and request a new run
    otherwise publish observations with their evidence references
~~~

**Worked example.** At t0, both profiles deliver using C, the client account. At t1, C disconnects. The build digest stays constant. R-02 immediately becomes stale when the change is detected. Baseline may fall back to A, the agency account, while client-only fails. An independently observed R-01 can remain eligible for ordinary review if its versioned inputs are unaffected. At t2, C reconnects. A retest is required. At t3, the inbox reader goes down. A missing receipt cannot be inferred. The earlier successful execution remains in history.

**Skip policy.** Start selection in shadow mode. Compute what would have been skipped while executing a full reference run. Measure mismatches before using the planner to save work. Exclude unknown dependencies, critical final checks and incompatible versions from automatic reuse. A previous pass with a different artifact requires demonstrated compatibility of the relevant dependencies, or a rerun. No silent inheritance.

**Optimization objective.** Minimize total elapsed work and cost while satisfying each required observation, escalation and freshness constraint. Greedy selection is sufficient initially. Later compare constraint solvers if there are real alternatives covering the same obligation. A test that merely touches a method is not equivalent to a test that validates the required effect. A learned model can rank pending tasks once there is adequate historical data. Never allow it to waive required checks.
