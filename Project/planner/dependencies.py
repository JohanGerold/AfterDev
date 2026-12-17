"""Declared runtime inputs, including dormant fallback providers."""

RESOURCES = ("clientSmtp", "agencySmtp", "clientVpa", "agencyVpa", "storage")
PAYEES = frozenset({"clientVpa", "agencyVpa"})
# The checkout confirm handler gates both receipt delivery and the callback on these grants.
CONFIRM_GRANTS = PAYEES | {"clientSmtp", "agencySmtp"}
DEPENDENCIES = {
    **dict.fromkeys(("R-01", "R-01-restart"), frozenset({"storage"})),
    **dict.fromkeys(("R-02", "R-02-demo", "R-02-confirm", "R-02-fc", "R-05c"), CONFIRM_GRANTS),
    **dict.fromkeys(("R-05", "R-05a", "R-05b"), PAYEES),
    "R-04": frozenset(),
}


def affected_criteria(changed_resources, build_changed, criteria=DEPENDENCIES):
    changed = frozenset(changed_resources)
    return {
        name for name in criteria
        if build_changed or changed.intersection(DEPENDENCIES.get(name, RESOURCES))
    }
