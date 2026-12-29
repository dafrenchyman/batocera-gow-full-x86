"""Leave real application lines uncovered despite a successful pytest run."""

answer: int = 42
if answer == 0:
    never_run = 1
    never_run += 1
    never_run += 1
