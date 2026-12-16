"""Faults are available only in the owned synthetic storefront."""
MODES = frozenset({
    "healthy", "agency-fallback", "upi-dev-hardcoded", "fake-success", "volatile-store",
    "broken-agency-route", "duplicate-receipt", "wrong-minor-amount", "stale-recipient",
    "qr-render-mismatch",
})


def vpa(mode, client, agency):
    if mode == "upi-dev-hardcoded":
        return agency or "dev-hardcoded@testupi"
    return client or (agency if mode == "agency-fallback" else "")


def smtp_route(mode, client, agency):
    if mode == "broken-agency-route" and agency:
        return agency
    return client or (agency if mode == "agency-fallback" else None)
