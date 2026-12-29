"""Caller-safe Xenia readiness refusal shared by setup and command execution."""


class ReadinessError(Exception):
    """Refuse launch with a caller-safe message, without raw Wine diagnostics."""
