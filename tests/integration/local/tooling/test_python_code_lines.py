"""Exercise the repository checker through its supplied-file CLI."""

import subprocess
import sys
from pathlib import Path

import pytest

CHECKER = Path(__file__).parents[4] / "scripts/check_python_code_lines.py"


def run_checker(paths: list[Path], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run maintained stdlib-only tooling without site packages or checkout imports."""
    return subprocess.run(  # noqa: S603 -- fixed interpreter and maintained checker, no shell.
        [sys.executable, "-I", "-S", "-B", str(CHECKER), *map(str, paths)],
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        check=False,
        timeout=10,
    )


@pytest.mark.parametrize(
    ("source", "count"),
    [
        pytest.param("", 0, id="empty"),
        pytest.param("\n  # comment\n\t\n", 0, id="comments-and-blanks"),
        pytest.param("value = 1  # comment\n", 1, id="inline-comment"),
        pytest.param("left = 1; right = 2\n", 1, id="count-physical-line-once"),
        pytest.param(
            '"""Module documentation.\nMore documentation.\n"""\n',
            0,
            id="module-docstring",
        ),
        pytest.param(
            'class Example:\n    """Class documentation."""\n', 1, id="class-docstring"
        ),
        pytest.param(
            'def example():\n    """Function documentation."""\n',
            1,
            id="function-docstring",
        ),
        pytest.param(
            'async def example():\n    """Async documentation."""\n',
            1,
            id="async-docstring",
        ),
        pytest.param(
            "def outer():\n"
            '    """Outer."""\n'
            "    class Inner:\n"
            '        """Inner."""\n'
            "        def method(self):\n"
            '            """Method."""\n',
            3,
            id="nested-docstring-owners",
        ),
        pytest.param('("é"\n "文")\n', 0, id="utf8-parenthesized-docstring"),
        pytest.param('"""\U00010400""";x\n', 1, id="utf8-docstring-before-short-code"),
        pytest.param(
            '("""Documentation."""  # comment\n)\n',
            0,
            id="parenthesized-docstring-comment",
        ),
        pytest.param('"é" \\\n "文"\n', 0, id="continued-concatenated-docstring"),
        pytest.param(
            'def café(): (\n    """é 文"""\n)\n', 1, id="utf8-definition-and-docstring"
        ),
        pytest.param(
            'def example(): """Documentation."""\n',
            1,
            id="definition-sharing-docstring-line",
        ),
        pytest.param(
            '"""Module\ndocumentation\n"""; value = 1\n', 1, id="code-after-docstring"
        ),
        pytest.param(
            'def example(): """Documentation\nends here."""; return 1\n',
            2,
            id="code-on-both-docstring-boundaries",
        ),
        pytest.param(
            '"""Doc."""\n"ordinary string"\n',
            1,
            id="only-first-expression-is-docstring",
        ),
        pytest.param(
            'if True:\n    """Not a docstring."""\n',
            2,
            id="conditional-string-expression",
        ),
        pytest.param('b"not a docstring"\n', 1, id="bytes-not-docstring"),
        pytest.param('f"not a docstring"\n', 1, id="fstring-not-docstring"),
        pytest.param(
            'value = """data\n# string data\n\nprose\n   \n"""\n',
            4,
            id="ordinary-multiline-literal",
        ),
        pytest.param('value = "data\\\n# more data"\n', 2, id="continued-string-data"),
        pytest.param(
            'value = "line\u2028separator\u0085data"\n',
            1,
            id="unicode-not-physical-newline",
        ),
        pytest.param(
            "value = (\n    1 + \\\n    \\\n    2\n)\n",
            5,
            id="explicit-continuation-syntax",
        ),
    ],
)
def test_counting_contract_reports_exact_physical_code_lines(
    tmp_path: Path, source: str, count: int
) -> None:
    """Make small counting errors observable above an independent 500-line prefix."""
    path = tmp_path / "selected.py"
    path.write_text(source + "pass\n" * 500, encoding="utf-8")
    result = run_checker([path], tmp_path)
    assert result.returncode == (1 if count else 0), result.stderr
    assert result.stdout == (
        f"{path}: {500 + count} code lines (maximum 500)\n" if count else ""
    )
    assert result.stderr == ""


@pytest.mark.parametrize("count", [500, 501])
def test_limit_distinguishes_500_from_501(tmp_path: Path, count: int) -> None:
    """Accept exactly the cap and report a single excess line."""
    path = tmp_path / "boundary.py"
    path.write_text("pass\n" * count, encoding="utf-8")
    result = run_checker([path], tmp_path)
    assert result.returncode == (0 if count == 500 else 1)
    assert result.stdout == (
        "" if count == 500 else f"{path}: 501 code lines (maximum 500)\n"
    )
    assert result.stderr == ""


def test_only_supplied_files_are_checked_and_every_offender_is_reported(
    tmp_path: Path,
) -> None:
    """Ignore unrelated invalid files and report both selected offenders in order."""
    (tmp_path / "unselected.py").write_text("not valid Python!", encoding="utf-8")
    paths = [tmp_path / name for name in ("first.py", "passing.py", "last.py")]
    for path, count in zip(paths, [501, 1, 502], strict=True):
        path.write_text("pass\n" * count, encoding="utf-8")
    result = run_checker(paths, tmp_path)
    assert result.returncode == 1
    assert result.stdout.splitlines() == [
        f"{paths[0]}: 501 code lines (maximum 500)",
        f"{paths[2]}: 502 code lines (maximum 500)",
    ]
    assert result.stderr == ""


@pytest.mark.parametrize(
    "source",
    [
        b"def broken(:\n",
        b'"""unterminated\n',
        b"\xff\n",
        b"# coding: nonexistent-encoding\n",
        b"value = '\x00'\n",
    ],
    ids=["syntax", "tokenization", "invalid-utf8", "unknown-encoding", "nul"],
)
def test_invalid_input_fails_and_names_the_path(tmp_path: Path, source: bytes) -> None:
    """Reject syntax and decoding errors rather than silently counting partial input."""
    path = tmp_path / "invalid.py"
    path.write_bytes(source)
    result = run_checker([path], tmp_path)
    assert result.returncode == 1
    assert result.stdout == ""
    assert f"{path}: cannot check:" in result.stderr
    assert "Traceback" not in result.stderr


def test_unreadable_input_does_not_hide_other_selected_failures(tmp_path: Path) -> None:
    """Report missing files and directories while still auditing readable inputs."""
    missing = tmp_path / "missing.py"
    directory = tmp_path / "directory.py"
    directory.mkdir()
    over_limit = tmp_path / "over_limit.py"
    over_limit.write_text("pass\n" * 501, encoding="utf-8")
    result = run_checker([missing, directory, over_limit], tmp_path)
    assert result.returncode == 1
    assert f"{missing}: cannot check:" in result.stderr
    assert f"{directory}: cannot check:" in result.stderr
    assert result.stdout == f"{over_limit}: 501 code lines (maximum 500)\n"
    assert "Traceback" not in result.stderr


def test_declared_source_encoding_is_respected(tmp_path: Path) -> None:
    """Read Python's encoding cookie, not a forced UTF-8-only approximation."""
    path = tmp_path / "latin1.py"
    path.write_bytes(b'# coding: latin-1\n"""caf\xe9"""\n' + b"pass\n" * 500)
    result = run_checker([path], tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert result.stderr == ""


def test_no_filenames_is_a_usage_error(tmp_path: Path) -> None:
    """Require an explicit inventory instead of silently scanning the checkout."""
    result = run_checker([], tmp_path)
    assert result.returncode == 2
    assert "usage:" in result.stderr
    assert result.stdout == ""
