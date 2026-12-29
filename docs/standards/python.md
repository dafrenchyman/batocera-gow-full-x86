# Python standards

Apply this profile to Python source, tests, stubs, and tooling configuration together with [shared standards](general.md).

## Environment and dependency ownership

Batocera leads final-image interpreter compatibility. Supported image selections use stock Python3.12 for generic43.1 and3.14.5 for44-v3. Host development and tests outside Docker use the user's Nix-provided Python3.14; root `.python-version` selects3.14.0. Shared source, Ruff and type-check targets remain compatible with3.12 for the retained43.1 path. The builder project interpreter stays3.12.8. Production import/resource and state evidence must come from each actual selected stock interpreter, not the host or another release's results.

uv owns project environments, dependencies and `uv.lock`, not OS Python. On NixOS, supply the Nix-provided interpreter explicitly through `UV_PYTHON` and disable managed downloads with `UV_PYTHON_DOWNLOADS=never`; do not assume generic downloaded interpreters run there. The builder provisions its project environment before networkless assembly and leaves Debian's OS interpreter intact. Leave stock Python untouched, and never copy host virtualenvs or native extensions into Batocera.

Root [project configuration](../../pyproject.toml) declares the installed `src/batocera_gow/` package, host/development dependency groups, Python checks and default pytest selection. Default `uv sync` includes the host and dev groups. The [layout standard](repo-layout.md) owns source/assets/test placement. Configuration and available hooks are not passing compliance evidence.

## Code and interfaces

- Use typed, explicit function boundaries. Choose concrete types for owned data and suitable protocols or abstract collection types for consumer contracts. Do not use `Any`, casts, or ignores to hide a mismatch that can be modeled correctly.
- Use normal annotation evaluation by default. Add `from __future__ import annotations` only when the module requires postponed annotation evaluation on a supported interpreter, and explain the concrete need in a nearby comment. Prefer a quoted forward reference for an isolated case. Do not add the import as boilerplate or solely to satisfy a lint preference.
- Put imports at module scope, after the module docstring and any required `__future__` imports, before other code. Use local imports only for a concrete requirement, such as an optional dependency or circular import, and explain the reason.
- Keep imports free of network calls, process execution, and other surprising side effects. Put CLI execution behind a main entry point.
- Use context managers for resources and keep ownership clear. Specify encoding for text files and distinguish text from bytes at I/O boundaries.
- Validate external data where it enters the program. Use exceptions for caller-actionable failure and preserve causes when translating errors. Catch specific exceptions, not every exception around an entire operation.
- Keep application validation separate from assertions. Assertions may be disabled by the interpreter and are not a reliable input contract.
- Avoid mutable default arguments and hidden shared state. Make mutation visible in the API, especially when a caller supplies a collection.
- Prefer cohesive classes for stateful domain concepts and orchestration. Use functions for pure stateless helpers.

### Private names

Use the owning module's public API. Do not import or access another module's private names, including functions, classes, exceptions and constants prefixed with `_`. Use a class's public methods and attributes from outside that class. Subclasses may use protected members intended for them. Tests follow the same boundaries and exercise observable behavior through public APIs.

If another module needs the behavior, expose the smallest typed public operation at the owner or move genuinely shared behavior to a focused module. Keep implementation details private. Do not rename every imported helper or re-export a private name just to silence a diagnostic.

Basedpyright's [`reportPrivateUsage`](https://docs.basedpyright.com/v1.40.2/configuration/config-files/#type-check-rule-overrides) reports these accesses. See [current tooling](../current/tooling.md#basedpyright-cli-and-zed) for how the commit hook handles diagnostic severity.

### Keyword arguments at call sites

When a function, method or constructor call supplies more than two arguments, pass every argument by keyword, including the first two. Count positional and keyword arguments together; exclude the implicit `self` or `cls` receiver. Use the declared parameter names, not the names of the variables holding the values.

Avoid:

```python
result = some_method(
    input_1,
    input_2,
    input_3,
    input_4,
)
```

Prefer:

```python
result = some_method(
    image_name=input_1,
    location=input_2,
    md5_hash=input_3,
    filename=input_4,
)
```

Keep positional arguments only where the API requires them, such as positional-only parameters or variadic `*args`. Name every remaining argument that accepts a keyword. Preserve unpacking when forwarding an existing argument collection; do not build a dictionary or tuple merely to bypass this rule.

### Typed command-line arguments

Every `argparse` CLI must define a dedicated `argparse.Namespace` subclass with annotations for the parsed attributes. Instantiate it before parsing and pass it through `namespace=` so downstream code receives typed values instead of `Any`.

```python
import argparse
from pathlib import Path


class Arguments(argparse.Namespace):
    project_root: Path
    authorized_target: str | None
    authorize_native: bool


def parse_arguments(argv: list[str] | None = None) -> Arguments:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path.cwd())
    parser.add_argument("--authorized-target", default=None)
    parser.add_argument("--authorize-native", action="store_true")

    args = Arguments()
    _ = parser.parse_args(args=argv, namespace=args)
    return args
```

Match annotations to each argument's `dest`, conversion, action, cardinality and default. Include `None` when omission produces `None`. An annotation does not initialize, convert or validate a value; the parser still owns those behaviors, help text and usage errors.

Ensure every declared attribute exists on each successful parse path. For subcommands or `argparse.SUPPRESS`, provide appropriate parser defaults or explicitly check attribute presence before access; an optional annotation alone does not make a missing attribute safe.

Keep namespaces at the CLI boundary and pass typed values into application APIs. Fix namespace declarations rather than adding per-access casts or suppressing `Any` diagnostics. Do not add Pydantic or another runtime-validation dependency solely to type parsed arguments.

## Modules and packages

- Give each module a cohesive responsibility. Separate CLI parsing and dependency assembly from transport, filesystem operations, validation and application orchestration when those concerns have independently meaningful contracts.
- Follow [repository layout](repo-layout.md#installed-application) for feature packages and execution boundaries.
- Keep entry points thin. Parse arguments, resolve configuration, construct collaborators and call the application. Transport and evidence modules must not import the CLI or coordinator. Put contracts they share in modules that neither depend on the CLI nor coordinate execution.
- Keep coordinators focused on sequencing, state transitions and resource lifetime. Delegate transport, artifact handling and scenario-specific validation to cohesive collaborators or functions. Keep tightly coupled lifecycle and cleanup invariants together.
- Before extending a module, check whether the new behavior belongs to its existing responsibility. Extract an independently meaningful responsibility rather than continuing to append unrelated behavior.
- Aim for modules under 500 lines. At 500 lines, review whether the module has responsibilities that can be split. Above 1,000 lines, record in the review which responsibilities must stay together and why.
- An oversized module can take a targeted fix without a full split, but it must not absorb another independent responsibility. Split by ownership, dependency direction or behavior that can be tested independently. Keep related lifecycle and cleanup code together rather than spreading it across numbered files or mixins to meet a line count.
- These physical-line thresholds guide responsibility review, independently of the enforced code-line cap. A file under the cap can still mix unrelated responsibilities.

Every maintained `.py` file in `src/` and `tests/` must have at most 500 code
lines. The blocking `python-code-lines` local hook runs after Ruff formatting
and checks only selected Python filenames in those trees, without exemptions.
Blank lines, comment-only lines and actual module, class, function and
async-function docstrings do not count. Inline syntax and nonblank ordinary
multiline literal data count. Over-limit diagnostics name the path and count;
unreadable or unparsable inputs also fail.

Run the same stdlib-only checker directly or through the configured hook:

```sh
uv run --frozen --no-sync python -B scripts/check_python_code_lines.py src/batocera_gow/__init__.py
uv run --frozen --no-sync pre-commit run python-code-lines --files src/batocera_gow/__init__.py
```

Use the [complete filesystem inventory](../current/tooling.md#python-code-line-inventory)
to include new paths that tracked-only hook selection cannot discover. Do not
compress formatting, remove useful documentation or split coupled lifetimes
arbitrarily to meet the cap. The review thresholds do not grant cap exemptions.

## Google-style docstrings

Document public APIs and non-obvious helpers with Google-style docstrings. Describe what arguments mean, the meaning of returned data, constraints, side effects, and caller-facing exceptions. Type annotations do not explain units, accepted values, ordering, or ownership. Omit sections that do not apply, but do not replace meaningful descriptions with type names.

For example, a parsing API can state the successful result and distinguish two invalid inputs:

```python
def parse_attempt_limit(raw: str) -> int:
    """Parse a bounded retry-attempt count from configuration text.

    Args:
        raw: Decimal integer text. Leading and trailing whitespace is accepted.

    Returns:
        The maximum number of attempts, including the initial attempt, between
        one and five inclusive.

    Raises:
        ValueError: If raw is not integer text or the count is outside the
            supported range.
    """
    try:
        attempts = int(raw, 10)
    except ValueError as error:
        message = "Attempt limit must be integer text."
        raise ValueError(message) from error
    if not 1 <= attempts <= 5:
        message = "Attempt limit must be between one and five."
        raise ValueError(message)
    return attempts
```

The docstring describes an actual contract, not every internal exception. Review it against the implementation and tests. Ruff checks conventions, not factual accuracy.

## Ruff linting and formatting

Ruff owns Python linting, import sorting and formatting. Root `pyproject.toml` enables ALL rules, disables preview and unsafe fixes, and documents formatter/docstring compatibility exclusions. It does not invent legal attribution where the repository has no copyright policy. Test-only assertion and independent expected-value literals, and deliberately non-package external launchers, have rule-specific scoped exceptions. Review newly enabled rules during upgrades. Configured rules do not establish passing whole-source checks.

Within authorized work, use safe fixes before formatting, then review changes and diagnostics:

```sh
uv run ruff check --fix .
uv run ruff format .
uv run ruff check .
uv run ruff format --check .
```

Do not add parallel Black or isort defaults. A safe fix still needs review. Permit S101 narrowly for actual pytest test paths; test expected-value literals must remain independent of production constants. Retain unrelated rules and application assertion checks. Include Python and `.pyi` stubs. Configuration does not prove hooks are installed.

## Strict typing

Require strict mypy across applicable host, builder, runtime, remote-helper source and tests. It must see project dependencies and maintained stubs in the selected environment. Configure any isolated hook to use that environment deliberately, rather than inheriting blanket missing-import defaults.

Whole-project checks include `src/` and `tests/`, as selected by root mypy configuration. Supplied staged filenames and import following do not replace project-wide verification.

The checked remote modules under `batocera_gow.host.remote_payload` are packaged for stdlib-only execution. Preserve that context when adding annotations or imports; host parsers and development dependencies cannot leak into remote or final-image execution.

Prefer a typed dependency release or maintained stub package for an untyped dependency. If neither is available, suppress only the reported import error on that import and explain the limitation. An illustrative exception for a genuinely untyped vendor package is:

```python
import vendor_parser  # type: ignore[import-untyped]  # Vendor ships no typing metadata or available stubs.
```

Use the actual diagnostic code and real reason, not this example verbatim. Keep untyped results behind a small typed boundary. Do not set global `ignore_missing_imports`, disable strict mode, or suppress unrelated errors. Remove an exception when typing support becomes available.

## Behavioral tests and optional coverage

Use pytest for behavior, boundaries, exceptions, state transitions and regressions. Assert meaningful results and observable side effects, using `pytest.raises` for failure contracts. Fixtures expose required setup and avoid shared mutable state. Parametrize shared contracts without obscuring why each case exists. Historical unittest and container/native results retain their original scope; they are not passing evidence for the moved pytest suite.

Follow [repository layout's test organization](repo-layout.md#test-organization). Keep `conftest.py` focused on fixture/configuration adapters and reusable behavior in checked application modules. Fixtures must clean up successful allocations even if later setup fails before `yield`; use explicit ownership and context managers or registered finalizers. Session-scoped preparation does not make mutable case state safe to share or guarantee exclusivity across pytest workers. Preserve separate native opt-in, build-freshness checks and run-level evidence/cleanup failures rather than interpreting passing test items as the entire native gate.

### Executable test fixtures

Keep test-only executable Python in maintained `.py` files under `tests/`, within the configured Ruff and strict mypy checks. This includes one-line subprocess programs, nested children and generated executable wrappers. Use guarded entry points and invoke helpers by file path or module name. Pass variable inputs through arguments, stdin, files or explicit environment values, not source interpolation.

Do not embed test programs in strings passed to Python `-c`, `exec` or `eval`, or generate them by concatenating Python source. If a transport or wrapper needs source bytes, read or copy a maintained `.py` fixture without templating its code. Strings remain appropriate for data under test, such as logs, configuration, tracebacks and Python text supplied to a parser.

Preserve interpreter flags, readiness and stdio protocols, descriptor lifetimes and cleanup when extracting helpers. When explicitly measuring coverage, include application subprocesses; stdlib-only synthetic children may retain their explicitly justified `-S` isolation. See the checked fixtures beside the [local integration tests](../../tests/integration/local/).

### Optional application coverage

Judge tests by observable behavior, consumer-visible failures and regression risk, not executed-line totals. Coverage reporting is an explicitly requested diagnostic, with no numerical floor, compulsory instrumentation, report-completeness check or measurement receipt in behavioral acceptance or qualification.

Use pytest-cov options when a report helps inspect untested decisions. Root reporting configuration includes the complete application source and branches without excluding executable lines. Keep measurement scope and environment limits explicit; a report does not prove stock/native behavior. Missing or failed optional reporting cannot override successful behavioral results, and a report cannot repair a failed behavioral check. Historical measurements and completed contracts retain their original meaning.
