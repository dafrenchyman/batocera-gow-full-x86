"""Exit a required process with the controlled failure status."""


def main() -> int:
    """Return the dependency failure observed by the real process supervisor."""
    return 7


if __name__ == "__main__":
    raise SystemExit(main())
