flag = globals().get("flag", True)
if flag:  # noqa: SIM108 - The measured fixture requires a real branch.
    value = 1
else:
    value = 2
result = value + 1

# Keep executable line numbers and the five-statement denominator unchanged.
# ruff: noqa: D100
