"""Declared runtime inputs, including dormant fallback providers."""

RESOURCES = ("clientSmtp", "agencySmtp", "clientVpa", "agencyVpa", "storage")
DEPENDENCIES = {
    **dict.fromkeys(("R-01", "R-01-restart"), frozenset({"storage"})),
    **dict.fromkeys(("R-02", "R-02-demo", "R-02-confirm", "R-02-fc"), frozenset({"clientSmtp", "agencySmtp"})),
    **dict.fromkeys(("R-05a", "R-05b", "R-05c", "R-05"), frozenset({"clientVpa", "agencyVpa"})),
    "R-04": frozenset(),
}


def affected_criteria(changed_resources, build_changed, criteria=DEPENDENCIES):
    changed = frozenset(changed_resources)
    return {
        name for name in criteria
        if build_changed or changed.intersection(DEPENDENCIES.get(name, RESOURCES))
    }
