"""Timing classes and the result-cannot-change rule (integer nanoseconds only).

Implements Project/spec/criteria/R02-receipt.md sections 4 and 4.1.
"""
import itertools

NS_PER_S = 1_000_000_000
MAX_EITHER = 14


def classify(a, eps, lo, hi, w_ns, h_ns):
    """Interval classification of one arrival ``a`` against anchor [lo, hi]."""
    dmin = (a - eps) - hi
    dmax = (a + eps) - lo
    if dmin >= 0 and dmax <= w_ns:
        return "IN_WINDOW"
    if dmax < 0:
        return "NEGATIVE_DELTA"
    if dmin > h_ns:
        return "BEYOND_HORIZON"
    if dmin > w_ns and dmax <= h_ns:
        return "LATE"
    if dmin > w_ns:  # here dmin <= H < dmax
        return "HORIZON_AMBIGUOUS"
    return "BOUNDARY_AMBIGUOUS"


def candidate_anchors(arrivals, eps, lo, hi, w_ns):
    cands = {lo, hi}
    for a in arrivals:
        for t in (a - eps, a + eps, a - eps - w_ns, a + eps - w_ns):
            if lo <= t <= hi:
                cands.add(t)
    return sorted(cands)


def state_at(a, eps, t, w_ns):
    dmin = (a - eps) - t
    dmax = (a + eps) - t
    if dmin >= 0 and dmax <= w_ns:
        return "IN"
    if dmax < 0 or dmin > w_ns:
        return "OUT"
    return "EITHER"


def resolve(events, eps, lo, hi, w_ns, verdict_fn):
    """Apply the result-cannot-change rule.

    ``events`` is a list of dicts with key ``a``.  ``verdict_fn(in_events)``
    returns (outcome, primary, secondaries).  Returns (flips, keys, detail)
    where ``keys`` is the set of (outcome, primary) pairs reached.
    """
    anchors = candidate_anchors([e["a"] for e in events], eps, lo, hi, w_ns)
    keys = {}
    for t in anchors:
        definite = []
        either = []
        for e in events:
            st = state_at(e["a"], eps, t, w_ns)
            if st == "IN":
                definite.append(e)
            elif st == "EITHER":
                either.append(e)
        if len(either) > MAX_EITHER:
            return True, set(), None
        for mask in itertools.product((False, True), repeat=len(either)):
            chosen = definite + [e for e, m in zip(either, mask) if m]
            verdict = verdict_fn(chosen)
            keys.setdefault((verdict[0], verdict[1]), verdict)
    return len(keys) != 1, set(keys), keys
