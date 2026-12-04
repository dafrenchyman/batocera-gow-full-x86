"""Exercise the independent line gate with real Coverage.py consumer reports."""

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
CHECKER = ROOT / "scripts" / "check_python_coverage.py"
FIXTURES = Path(__file__).with_name("coverage_executable_fixtures")


def consumer_project(tmp_path: Path) -> None:
    """Install the real measurement adapter beside an owned tiny application."""
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    shutil.copyfile(CHECKER, scripts / CHECKER.name)
    shutil.copyfile(ROOT / "conftest.py", tmp_path / "conftest.py")
    source = tmp_path / "src" / "batocera_gow"
    source.mkdir(parents=True)
    (source / "__init__.py").write_text("", encoding="utf-8")
    shutil.copyfile(FIXTURES / "application.py", source / "application.py")
    (tmp_path / "pyproject.toml").write_text(
        "[tool.pytest.ini_options]\n"
        'addopts = ["--cov", "--cov-report=json:coverage.json"]\n'
        '[tool.coverage.run]\nbranch = true\nsource = ["src/batocera_gow"]\n'
        'patch = ["subprocess"]\nrelative_files = true\n'
        "[tool.coverage.report]\nexclude_lines = []\n"
        "[tool.batocera-gow.coverage]\nminimum = 80\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    shutil.copyfile(FIXTURES / "consumer.py", tmp_path / "tests/test_consumer.py")


def run_consumer(
    tmp_path: Path, *args: str, console: bool = False
) -> subprocess.CompletedProcess[str]:
    """Execute private pytest without inherited measurement or pytest options."""
    environment = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("COVERAGE_", "COV_CORE_", "PYTEST_"))
    }
    selected = next(
        (
            arg.removeprefix("--coverage-evidence-dir=")
            for arg in args
            if arg.startswith("--coverage-evidence-dir=")
        ),
        None,
    )
    if "--coverage-evidence-dir" in args:
        selected = args[args.index("--coverage-evidence-dir") + 1]
    if selected is not None:
        environment["COVERAGE_FILE"] = str(Path(selected) / ".coverage")
    runner = (
        [str(Path(sys.executable).with_name("pytest"))]
        if console
        else [sys.executable, "-m", "pytest"]
    )
    return subprocess.run(  # noqa: S603  # Fixed interpreter and owned synthetic project.
        [*runner, "-q", *args],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def measure(tmp_path: Path) -> tuple[Path, dict[str, object]]:
    """Obtain canonical receipts from real pytest, never manufacture completeness."""
    consumer_project(tmp_path)
    result = run_consumer(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    receipt = json.loads((tmp_path / "coverage-run.json").read_text(encoding="utf-8"))
    assert isinstance(receipt, dict)
    return tmp_path / "coverage.json", receipt


def gate(tmp_path: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Invoke the real standalone checker without a shell or inherited coverage."""
    return subprocess.run(  # noqa: S603  # Repository-owned CLI and synthetic paths only.
        [sys.executable, str(CHECKER), *args],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        check=False,
    )


def test_sufficient_lines_pass_independently_of_uncovered_branch(
    tmp_path: Path,
) -> None:
    """Four of five statements pass 80% despite an unexecuted else decision."""
    measure(tmp_path)
    evidence = [
        tmp_path / name for name in (".coverage", "coverage.json", "coverage-run.json")
    ]
    original = {path: path.read_bytes() for path in evidence}
    result = gate(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "80.00%" in result.stdout
    assert {path: path.read_bytes() for path in evidence} == original
    repeated = gate(tmp_path)
    assert repeated.returncode == 0, repeated.stderr
    assert {path: path.read_bytes() for path in evidence} == original


def test_missing_measurement_is_invalid_not_below_floor(tmp_path: Path) -> None:
    """Missing reports must not produce a no-application success."""
    result = gate(tmp_path)
    assert result.returncode == 2


def update_receipt(tmp_path: Path, receipt: dict[str, object]) -> None:
    """Keep report edits within the run interval while testing invalid evidence."""
    receipt["finished_ns"] = time.time_ns()
    (tmp_path / "coverage-run.json").write_text(json.dumps(receipt), encoding="utf-8")


def test_report_from_another_successful_run_is_refused(tmp_path: Path) -> None:
    """Identical percentages cannot substitute a report from another invocation."""
    report, first = measure(tmp_path)
    earlier_report = report.read_bytes()
    result = run_consumer(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    receipt = json.loads((tmp_path / "coverage-run.json").read_text(encoding="utf-8"))
    assert receipt["run_id"] != first["run_id"]
    report.write_bytes(earlier_report)
    update_receipt(tmp_path, receipt)
    refused = gate(tmp_path)
    assert refused.returncode == 2, refused.stderr
    assert "does not match the contributing run" in refused.stderr


@pytest.mark.parametrize("corruption", ["missing", "lines", "arcs", "contexts"])
def test_recorded_measurement_must_match_actual_data(
    tmp_path: Path, corruption: str
) -> None:
    """A successful run ID cannot replace its actual file and measurement records."""
    _, receipt = measure(tmp_path)
    measurement = receipt["measurement"]
    assert isinstance(measurement, dict)
    if corruption == "missing":
        del receipt["measurement"]
    elif corruption == "contexts":
        measurement["contexts"] = ["not-a-contributing-context"]
    else:
        files = measurement["files"]
        assert isinstance(files, dict)
        application = next(name for name in files if name.endswith("application.py"))
        files[application][corruption] = []
    update_receipt(tmp_path, receipt)
    assert gate(tmp_path).returncode == 2


def test_self_consistent_unexecuted_line_claim_is_refused(tmp_path: Path) -> None:
    """A report cannot turn an actual missed statement into a measured execution."""
    report, receipt = measure(tmp_path)
    document = json.loads(report.read_text(encoding="utf-8"))
    application = next(
        name for name in document["files"] if name.endswith("application.py")
    )
    entry = document["files"][application]
    entry["executed_lines"] = [1, 2, 3, 5, 6]
    entry["missing_lines"] = []
    for summary in (entry["summary"], document["totals"]):
        summary["covered_lines"] = 5
        summary["missing_lines"] = 0
    report.write_text(json.dumps(document), encoding="utf-8")
    update_receipt(tmp_path, receipt)
    assert gate(tmp_path).returncode == 2


def test_failed_floor_is_distinct_from_invalid_measurement(tmp_path: Path) -> None:
    """A valid 80% line result fails a higher configured floor with status one."""
    report, receipt = measure(tmp_path)
    config = tmp_path / "pyproject.toml"
    config.write_text("[tool.batocera-gow.coverage]\nminimum = 90\n", encoding="utf-8")
    document = json.loads(report.read_text(encoding="utf-8"))
    document["totals"]["percent_covered"] = 100
    report.write_text(json.dumps(document), encoding="utf-8")
    update_receipt(tmp_path, receipt)
    result = gate(tmp_path)
    assert result.returncode == 1, result.stderr
    assert "80.00%" in result.stdout


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("num_statements", True),
        ("num_statements", 5.5),
        ("covered_lines", -1),
        ("covered_lines", 6),
        ("covered_lines", 3),
        ("covered_branches", 100),
    ],
)
def test_impossible_counts_are_invalid_not_floor_failures(
    tmp_path: Path,
    field: str,
    value: float,
) -> None:
    """Reject malformed or inconsistent counts even with the same run identity."""
    report, receipt = measure(tmp_path)
    document = json.loads(report.read_text(encoding="utf-8"))
    document["totals"][field] = value
    report.write_text(json.dumps(document), encoding="utf-8")
    update_receipt(tmp_path, receipt)
    assert gate(tmp_path).returncode == 2


@pytest.mark.parametrize(
    "corruption",
    [
        "missing-totals",
        "missing-module",
        "foreign-module",
        "missing-statement",
        "overlapping-lines",
        "duplicated-line",
        "excluded-line",
        "branches-disabled",
    ],
)
def test_invalid_complete_measurement_is_not_a_floor_failure(
    tmp_path: Path,
    corruption: str,
) -> None:
    """Reject report corruption independently of the numerical floor."""
    report, receipt = measure(tmp_path)
    document = json.loads(report.read_text(encoding="utf-8"))
    application = next(
        name for name in document["files"] if name.endswith("application.py")
    )
    entry = document["files"][application]
    match corruption:
        case "missing-totals":
            del document["totals"]
        case "missing-module":
            del document["files"][
                next(name for name in document["files"] if name.endswith("__init__.py"))
            ]
        case "foreign-module":
            document["files"]["tests/tooling.py"] = entry
        case "missing-statement":
            entry["missing_lines"] = []
        case "overlapping-lines":
            entry["missing_lines"] = [1, 5]
        case "duplicated-line":
            entry["executed_lines"].append(1)
        case "excluded-line":
            entry["excluded_lines"] = [5]
        case "branches-disabled":
            document["meta"]["branch_coverage"] = False
    report.write_text(json.dumps(document), encoding="utf-8")
    update_receipt(tmp_path, receipt)
    assert gate(tmp_path).returncode == 2


@pytest.mark.parametrize("minimum", ["nan", "inf", "-inf", "79", "101"])
def test_invalid_floor_cannot_pass(tmp_path: Path, minimum: str) -> None:
    """Reject nonfinite, weakened or impossible policy thresholds."""
    measure(tmp_path)
    (tmp_path / "pyproject.toml").write_text(
        f"[tool.batocera-gow.coverage]\nminimum = {minimum}\n",
        encoding="utf-8",
    )
    assert gate(tmp_path).returncode == 2


@pytest.mark.parametrize("filename", ["coverage.json", ".coverage"])
def test_preexisting_measurement_is_not_fresh(tmp_path: Path, filename: str) -> None:
    """Reports and data from before the recorded invocation are not same-run."""
    _, receipt = measure(tmp_path)
    started = receipt["started_ns"]
    assert isinstance(started, int)
    os.utime(tmp_path / filename, ns=(started - 1_000_000_000, started - 1_000_000_000))
    assert gate(tmp_path).returncode == 2


@pytest.mark.parametrize(
    ("field", "value"), [("exitstatus", 1), ("tests_collected", 0)]
)
def test_failed_or_empty_contributor_is_not_evidence(
    tmp_path: Path,
    field: str,
    value: int,
) -> None:
    """A report left by failed tests or collection cannot establish acceptance."""
    _, receipt = measure(tmp_path)
    receipt[field] = value
    update_receipt(tmp_path, receipt)
    assert gate(tmp_path).returncode == 2


def test_new_unexecuted_module_invalidates_previous_denominator(tmp_path: Path) -> None:
    """Adding source cannot preserve a passing import-selected report."""
    measure(tmp_path)
    path = tmp_path / "src" / "batocera_gow" / "unexecuted.py"
    shutil.copyfile(FIXTURES / "unexecuted.py", path)
    assert gate(tmp_path).returncode == 2


def test_empty_application_cannot_inherit_template_not_applicable(
    tmp_path: Path,
) -> None:
    """An empty source tree cannot waive the application's measured denominator."""
    measure(tmp_path)
    for path in (tmp_path / "src").rglob("*.py"):
        path.unlink()
    assert gate(tmp_path).returncode == 2


@pytest.mark.parametrize("contents", ["{", "null", "[]", '{"totals": null}'])
def test_malformed_json_report_is_invalid(tmp_path: Path, contents: str) -> None:
    """Malformed JSON and wrong root shapes are invalid evidence, not a crash."""
    report, receipt = measure(tmp_path)
    report.write_text(contents, encoding="utf-8")
    update_receipt(tmp_path, receipt)
    assert gate(tmp_path).returncode == 2


def test_pytest_adapter_invalidates_failed_and_collection_only_runs(
    tmp_path: Path,
) -> None:
    """Exercise actual successful, failed and collection-only receipt transitions."""
    consumer_project(tmp_path)
    consumer = tmp_path / "tests/test_consumer.py"
    success = run_consumer(tmp_path)
    assert success.returncode == 0, success.stdout + success.stderr
    assert gate(tmp_path).returncode == 0
    appended = run_consumer(tmp_path, "--cov-append")
    assert appended.returncode == 0, appended.stdout + appended.stderr
    assert not (tmp_path / "coverage-run.json").exists()
    assert gate(tmp_path).returncode == 2
    collection = run_consumer(tmp_path, "--collect-only")
    assert collection.returncode == 0
    assert not (tmp_path / "coverage-run.json").exists()
    assert gate(tmp_path).returncode == 2
    shutil.copyfile(FIXTURES / "failed_consumer.py", consumer)
    failure = run_consumer(tmp_path)
    assert failure.returncode == 1
    assert not (tmp_path / "coverage-run.json").exists()
    assert gate(tmp_path).returncode == 2


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("percent_covered", float("nan")),
        ("percent_statements_covered", float("inf")),
        ("percent_branches_covered", -1),
        ("percent_covered_display", "nan"),
    ],
)
def test_nonfinite_or_impossible_report_percentage_is_invalid(
    tmp_path: Path,
    field: str,
    value: float | str,
) -> None:
    """Nonauthoritative combined/display values still must be valid measurements."""
    report, receipt = measure(tmp_path)
    document = json.loads(report.read_text(encoding="utf-8"))
    document["totals"][field] = value
    report.write_text(json.dumps(document), encoding="utf-8")
    update_receipt(tmp_path, receipt)
    assert gate(tmp_path).returncode == 2


@pytest.mark.parametrize("location", ["totals", "module", "threshold"])
def test_oversized_integer_is_invalid_evidence_not_floor_failure(
    tmp_path: Path,
    location: str,
) -> None:
    """Numeric conversion overflow must remain a controlled invalid-report error."""
    report, receipt = measure(tmp_path)
    oversized = 10**400
    if location == "threshold":
        (tmp_path / "pyproject.toml").write_text(
            f"[tool.batocera-gow.coverage]\nminimum = {oversized}\n",
            encoding="utf-8",
        )
    else:
        document = json.loads(report.read_text(encoding="utf-8"))
        summary = document["totals"]
        if location == "module":
            application = next(
                name for name in document["files"] if name.endswith("application.py")
            )
            summary = document["files"][application]["summary"]
        summary["percent_covered"] = oversized
        report.write_text(json.dumps(document), encoding="utf-8")
        update_receipt(tmp_path, receipt)
    result = gate(tmp_path)
    assert result.returncode == 2, result.stderr
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("fragment", ["missing-schema", "truncated", "empty"])
def test_lost_fragment_invalidates_sufficient_numerical_measurement(
    tmp_path: Path, fragment: str
) -> None:
    """Real combine loss cannot authorize an otherwise sufficient 100% report."""
    consumer_project(tmp_path)
    shutil.copyfile(
        FIXTURES / "single_statement_application.py",
        tmp_path / "src/batocera_gow/application.py",
    )
    (tmp_path / "fragment-kind").write_text(fragment, encoding="utf-8")
    shutil.copyfile(
        FIXTURES / "damaged_contribution.py",
        tmp_path / "tests/test_contribution.py",
    )
    result = run_consumer(tmp_path)
    report = json.loads((tmp_path / "coverage.json").read_text(encoding="utf-8"))
    assert report["totals"]["covered_lines"] == 1
    assert report["totals"]["num_statements"] == 1
    assert result.returncode != 0
    assert not (tmp_path / "coverage-run.json").exists()
    assert gate(tmp_path).returncode == 2
    assert (tmp_path / ".coverage.contribution").read_bytes() == (
        tmp_path / "fragment-before"
    ).read_bytes()


def test_valid_zero_execution_fragment_and_unimported_module_are_complete(
    tmp_path: Path,
) -> None:
    """Schema-valid zero-execution data is not loss; unimported source still counts."""
    consumer_project(tmp_path)
    shutil.copyfile(
        FIXTURES / "fully_executed_application.py",
        tmp_path / "src/batocera_gow/application.py",
    )
    shutil.copyfile(
        FIXTURES / "unimported.py", tmp_path / "src/batocera_gow/unimported.py"
    )
    shutil.copyfile(
        FIXTURES / "zero_contribution.py", tmp_path / "tests/test_contribution.py"
    )
    result = run_consumer(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    record = json.loads((tmp_path / "coverage-run.json").read_text(encoding="utf-8"))
    assert record["combination"]["fragments"] >= 2
    assert record["combination"]["fragments"] == record["combination"]["validated"]
    assert gate(tmp_path).returncode == 0
    report = json.loads((tmp_path / "coverage.json").read_text(encoding="utf-8"))
    assert report["files"]["src/batocera_gow/unimported.py"]["executed_lines"] == []
    assert report["totals"]["covered_lines"] == 5
    assert report["totals"]["num_statements"] == 6


def test_private_measurement_preserves_root_history_and_binds_exact_outputs(
    tmp_path: Path,
) -> None:
    """Private pytest and the independent CLI never consume root historical shards."""
    consumer_project(tmp_path)
    history = {
        ".coverage": b"historical combined data",
        ".coverage.history": b"historical shard",
        "coverage.json": b"historical report",
        "coverage-run.json": b"historical receipt",
    }
    for name, value in history.items():
        (tmp_path / name).write_bytes(value)
    private = tmp_path / "private-evidence"
    private.mkdir(mode=0o700)
    result = run_consumer(
        tmp_path,
        "--coverage-evidence-dir",
        str(private),
        f"--cov-report=json:{private / 'coverage.json'}",
    )
    assert result.returncode == 0, result.stdout + result.stderr
    args = [
        sys.executable,
        str(CHECKER),
        "--report",
        str(private / "coverage.json"),
        "--receipt",
        str(private / "coverage-run.json"),
        "--data",
        str(private / ".coverage"),
    ]
    accepted = subprocess.run(  # noqa: S603  # Actual checker with owned fixture paths.
        args, cwd=tmp_path, capture_output=True, text=True, check=False, timeout=10
    )
    assert accepted.returncode == 0, accepted.stderr
    receipt = (private / "coverage-run.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in receipt
    assert '"command"' not in receipt
    assert (private / "coverage-run.json").stat().st_mode & 0o777 == 0o600
    (private / ".coverage").write_bytes(b"mismatched measurement")
    refused = subprocess.run(  # noqa: S603  # Same checker refuses replaced measurement.
        args, cwd=tmp_path, capture_output=True, text=True, check=False, timeout=10
    )
    assert refused.returncode == 2
    assert {name: (tmp_path / name).read_bytes() for name in history} == history


@pytest.mark.parametrize(
    "corruption", ["missing", "count", "lost", "version", "unfinished"]
)
def test_incomplete_or_legacy_combination_receipt_is_invalid(
    tmp_path: Path, corruption: str
) -> None:
    """The independent CLI requires observed, reconciled combination evidence."""
    _, receipt = measure(tmp_path)
    combination = receipt["combination"]
    assert isinstance(combination, dict)
    if corruption == "missing":
        del receipt["combination"]
    elif corruption == "count":
        combination["validated"] = 0
    elif corruption == "lost":
        combination["complete"] = False
    elif corruption == "unfinished":
        combination["completed"] = 0
    else:
        receipt["version"] = 1
    update_receipt(tmp_path, receipt)
    assert gate(tmp_path).returncode == 2


def test_late_uncombined_contribution_cannot_publish_success(tmp_path: Path) -> None:
    """A real fragment arriving after pytest-cov finishes is incomplete evidence."""
    consumer_project(tmp_path)
    shutil.copyfile(
        FIXTURES / "single_statement_application.py",
        tmp_path / "src/batocera_gow/application.py",
    )
    shutil.copyfile(
        FIXTURES / "late_contribution.py", tmp_path / "late_contribution.py"
    )
    result = run_consumer(tmp_path, "-p", "late_contribution")
    assert result.returncode == 2
    report = json.loads((tmp_path / "coverage.json").read_text(encoding="utf-8"))
    assert report["totals"]["covered_lines"] == 1
    assert report["totals"]["num_statements"] == 1
    assert not (tmp_path / "coverage-run.json").exists()
    assert gate(tmp_path).returncode == 2


def test_console_pytest_importlib_produces_complete_receipt(tmp_path: Path) -> None:
    """The documented console runner works without adding tooling to sys.path."""
    consumer_project(tmp_path)
    result = run_consumer(tmp_path, "--import-mode=importlib", console=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert gate(tmp_path).returncode == 0


@pytest.mark.parametrize("console", [False, True])
def test_existing_external_directory_accepts_canonical_attached_option(
    tmp_path: Path, *, console: bool
) -> None:
    """An external evidence path must not become pytest's initial discovery root."""
    project = tmp_path / "checkout"
    project.mkdir()
    consumer_project(project)
    evidence = tmp_path / "existing-private-evidence"
    evidence.mkdir(mode=0o700)
    result = run_consumer(
        project,
        "--import-mode=importlib",
        f"--coverage-evidence-dir={evidence}",
        f"--cov-report=json:{evidence / 'coverage.json'}",
        console=console,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    accepted = gate(
        project,
        "--report",
        str(evidence / "coverage.json"),
        "--receipt",
        str(evidence / "coverage-run.json"),
        "--data",
        str(evidence / ".coverage"),
    )
    assert accepted.returncode == 0, accepted.stderr
    for name in (".coverage", "coverage.json", "coverage-run.json"):
        assert (evidence / name).is_file()
        assert not (project / name).exists()


def test_fragment_arriving_inside_real_combine_is_never_consumed(
    tmp_path: Path,
) -> None:
    """A second Coverage enumeration cannot initialize and delete unaudited bytes."""
    consumer_project(tmp_path)
    shutil.copyfile(
        FIXTURES / "arriving_contribution.py", tmp_path / "arriving_contribution.py"
    )
    result = run_consumer(tmp_path, "-p", "arriving_contribution")
    assert (tmp_path / "coverage.json").is_file()
    assert result.returncode != 0, result.stdout + result.stderr
    assert not (tmp_path / "coverage-run.json").exists()
    assert gate(tmp_path).returncode == 2
    assert (tmp_path / ".coverage.arriving").read_bytes() == b""


def test_original_fragment_changed_after_audit_is_preserved_and_refused(
    tmp_path: Path,
) -> None:
    """Combining frozen bytes cannot authorize a changed original contribution."""
    consumer_project(tmp_path)
    shutil.copyfile(
        FIXTURES / "changing_shard_consumer.py",
        tmp_path / "tests/test_contribution.py",
    )
    shutil.copyfile(
        FIXTURES / "changing_contribution.py", tmp_path / "changing_contribution.py"
    )
    result = run_consumer(tmp_path, "-p", "changing_contribution")
    assert (tmp_path / "coverage.json").is_file()
    assert result.returncode != 0, result.stdout + result.stderr
    assert not (tmp_path / "coverage-run.json").exists()
    assert gate(tmp_path).returncode == 2
    assert (tmp_path / ".coverage.changing").read_bytes() == b""


@pytest.mark.parametrize("private", [False, True])
def test_instrumented_child_after_receipt_invalidates_selected_measurement(
    tmp_path: Path, *, private: bool
) -> None:
    """The independent gate must detect real shards written after publication."""
    project = tmp_path / "checkout"
    project.mkdir()
    consumer_project(project)
    evidence = tmp_path / "private-evidence" if private else project
    options = (
        [
            f"--coverage-evidence-dir={evidence}",
            f"--cov-report=json:{evidence / 'coverage.json'}",
        ]
        if private
        else []
    )
    result = run_consumer(project, *options)
    assert result.returncode == 0, result.stdout + result.stderr
    arguments = [
        "--report",
        str(evidence / "coverage.json"),
        "--receipt",
        str(evidence / "coverage-run.json"),
        "--data",
        str(evidence / ".coverage"),
    ]
    assert gate(project, *arguments).returncode == 0
    artifacts = {
        name: (evidence / name).read_bytes()
        for name in (".coverage", "coverage.json", "coverage-run.json")
    }
    child = subprocess.run(  # noqa: S603  # Real instrumented owned application child.
        [
            sys.executable,
            "-m",
            "coverage",
            "run",
            "--parallel-mode",
            f"--data-file={evidence / '.coverage'}",
            "src/batocera_gow/application.py",
        ],
        cwd=project,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert child.returncode == 0, child.stdout + child.stderr
    assert list(evidence.glob(".coverage.*"))
    assert {name: (evidence / name).read_bytes() for name in artifacts} == artifacts
    refused = gate(project, *arguments) if private else gate(project)
    assert refused.returncode == 2, refused.stdout + refused.stderr


@pytest.mark.parametrize("contribution", [True, False])
def test_privileged_uid_drop_contributes_to_private_audited_measurement(
    tmp_path: Path, *, contribution: bool
) -> None:
    """A real post-drop return is measured without exposing the receipt directory."""
    consumer_project(tmp_path)
    shutil.copyfile(
        FIXTURES.parent / "privileged_coverage.py", tmp_path / "privileged_coverage.py"
    )
    shutil.copyfile(FIXTURES / "privileged_child.py", tmp_path / "privileged_child.py")
    shutil.copyfile(
        FIXTURES / "privileged_application.py",
        tmp_path / "src/batocera_gow/application.py",
    )
    shutil.copyfile(
        FIXTURES / "privileged_consumer.py", tmp_path / "tests/test_consumer.py"
    )
    if not contribution:
        (tmp_path / "omit-child-site").touch()
    evidence = tmp_path / "private-evidence"
    evidence.mkdir(mode=0o700)
    result = run_consumer(
        tmp_path,
        f"--coverage-evidence-dir={evidence}",
        f"--cov-report=json:{evidence / 'coverage.json'}",
    )
    if not contribution:
        assert result.returncode != 0
        assert "produced no coverage contribution" in result.stdout
        assert not (evidence / "coverage-run.json").exists()
        assert (
            gate(
                tmp_path,
                "--report",
                str(evidence / "coverage.json"),
                "--receipt",
                str(evidence / "coverage-run.json"),
                "--data",
                str(evidence / ".coverage"),
            ).returncode
            == 2
        )
        return
    assert result.returncode == 0, result.stdout + result.stderr
    report = json.loads((evidence / "coverage.json").read_text(encoding="utf-8"))
    application = report["files"]["src/batocera_gow/application.py"]
    assert application["missing_lines"] == []
    receipt = json.loads((evidence / "coverage-run.json").read_text(encoding="utf-8"))
    assert receipt["combination"]["complete"] is True
    assert receipt["combination"]["calls"] == receipt["combination"]["completed"] == 1
    assert receipt["combination"]["fragments"] == receipt["combination"]["validated"]
    assert receipt["combination"]["fragments"] >= 2
    for name in (".coverage", "coverage.json", "coverage-run.json"):
        info = (evidence / name).stat()
        assert info.st_uid == os.getuid()
        assert info.st_mode & 0o777 == 0o600
    assert evidence.stat().st_mode & 0o777 == 0o700
    accepted = gate(
        tmp_path,
        "--report",
        str(evidence / "coverage.json"),
        "--receipt",
        str(evidence / "coverage-run.json"),
        "--data",
        str(evidence / ".coverage"),
    )
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
