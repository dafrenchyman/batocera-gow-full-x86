"""Check supplied Python files against the 500 physical code-line limit.

Blank lines, comments and actual docstrings do not count. Other syntax sharing a
docstring line still counts, as do nonblank lines of ordinary multiline literals.
This repository-only command does not discover files or enable commit hooks.
"""

import argparse
import ast
import io
import sys
import tokenize
from collections.abc import Sequence
from pathlib import Path

CODE_LINE_LIMIT = 500


class Arguments(argparse.Namespace):
    """Keep the explicitly supplied inventory typed at the CLI boundary."""

    paths: list[Path]

    def __init__(self) -> None:
        """Initialize the inventory before argparse fills it."""
        super().__init__()
        self.paths = []


def _character_column(line: str, byte_column: int) -> int:
    """Translate AST UTF-8 byte offsets to tokenize's character offsets."""
    return len(line.encode("utf-8")[:byte_column].decode("utf-8"))


def _has_code(line: str, excluded: Sequence[tuple[int, int]]) -> bool:
    """Find non-whitespace outside possibly overlapping comment/docstring spans."""
    previous_end = 0
    for start, end in sorted(excluded):
        if line[previous_end:start].strip():
            return True
        previous_end = max(previous_end, end)
    return bool(line[previous_end:].strip())


def count_code_lines(source: str, filename: str = "<unknown>") -> int:
    """Count physical code lines in valid Python source without executing it.

    Args:
        source: Decoded Python source text.
        filename: Source name used in parse errors.

    Returns:
        Number of nonblank physical lines with syntax or ordinary literal data
        outside comments and actual module/class/function docstring expressions.

    Raises:
        SyntaxError: If Python cannot parse the source.
        tokenize.TokenError: If Python cannot tokenize the source.
        ValueError: If parsed docstring locations are incomplete.
    """
    tree = ast.parse(source, filename=filename)
    # Token and AST line numbers follow LF, not str.splitlines' Unicode separators.
    lines = source.split("\n")
    excluded: dict[int, list[tuple[int, int]]] = {}
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            excluded.setdefault(token.start[0], []).append(
                (token.start[1], token.end[1])
            )

    for node in ast.walk(tree):
        if (
            not isinstance(
                node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            )
            or not node.body
        ):
            continue
        expression = node.body[0]
        if not (
            isinstance(expression, ast.Expr)
            and isinstance(expression.value, ast.Constant)
            and isinstance(expression.value.value, str)
        ):
            continue
        end_line = expression.end_lineno
        end_column = expression.end_col_offset
        if end_line is None or end_column is None:
            message = "Parsed docstring has no end position."
            raise ValueError(message)
        for row in range(expression.lineno, end_line + 1):
            line = lines[row - 1]
            start = (
                _character_column(line, expression.col_offset)
                if row == expression.lineno
                else 0
            )
            end = _character_column(line, end_column) if row == end_line else len(line)
            excluded.setdefault(row, []).append((start, end))

    # Inspect remaining source, not only tokens: tokenize omits explicit backslash
    # continuations, which are still code when outside a docstring or comment.
    return sum(
        _has_code(line, excluded.get(row, ()))
        for row, line in enumerate(lines, start=1)
    )


def main(argv: list[str] | None = None) -> int:
    """Report every selected over-limit or unreadable/unparsable input and fail."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="Python files to audit")
    arguments = Arguments()
    parser.parse_args(args=argv, namespace=arguments)
    failed = False
    for path in arguments.paths:
        try:
            with tokenize.open(path) as stream:
                count = count_code_lines(stream.read(), filename=str(path))
        except (
            OSError,
            SyntaxError,
            UnicodeError,
            ValueError,
            tokenize.TokenError,
        ) as error:
            sys.stderr.write(f"{path}: cannot check: {error}\n")
            failed = True
            continue
        if count > CODE_LINE_LIMIT:
            sys.stdout.write(
                f"{path}: {count} code lines (maximum {CODE_LINE_LIMIT})\n"
            )
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
