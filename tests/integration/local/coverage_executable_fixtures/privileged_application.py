"""Return a consumer-visible result only when called after permanent UID selection."""


def result() -> int:
    """Keep the return separately measurable from the root import."""
    return 2
