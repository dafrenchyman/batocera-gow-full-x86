"""Installed consumer children and independently observed credentials."""

from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from batocera_gow.runtime import resources
from batocera_gow.runtime.diagnostics.input.receiver import consumer_process, native
from batocera_gow.runtime.display.producer import ProducerMode
from batocera_gow.runtime.selection import profile_selection
from tests.integration.local.runtime.diagnostics.input.transport import (
    executable_fixtures,
)

FIXTURE = Path(executable_fixtures.__file__).parent / "transport_consumer.py"


@pytest.fixture
def external_consumer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[consumer_process.ConsumerProcess, Path]]:
    """Exercise installed module discovery; replace only the external SDL actor."""
    marker = tmp_path / "phase"
    monkeypatch.setenv("TRANSPORT_FIXTURE_PHASE", str(marker))
    original_read = Path.read_text

    def confined_status(
        path: Path, encoding: str = "utf-8", errors: str | None = None
    ) -> str:
        text = original_read(path, encoding=encoding, errors=errors)
        if str(path).startswith("/proc/") and path.name == "status":
            return "\n".join(
                line.split(":", 1)[0]
                + (": 1" if line.startswith("NoNewPrivs:") else ": 0000000000000000")
                if line.startswith(
                    (
                        "CapInh:",
                        "CapPrm:",
                        "CapEff:",
                        "CapBnd:",
                        "CapAmb:",
                        "NoNewPrivs:",
                    )
                )
                else line
                for line in text.splitlines()
            )
        return text

    monkeypatch.setattr(Path, "read_text", confined_status)
    monkeypatch.delenv("GOW_NATIVE_LEASE", raising=False)
    installed = tmp_path / "installed"
    package = installed / "batocera_gow"
    runtime = package / "runtime"
    runtime.mkdir(parents=True)
    (package / "__init__.py").write_text(
        f"__path__.append({str(Path(native.__file__).parents[4])!r})\n",
        encoding="utf-8",
    )
    (runtime / "__init__.py").write_text(
        f"__path__.append({str(Path(native.__file__).parents[3])!r})\n",
        encoding="utf-8",
    )
    for relative, source_directory in (
        ("diagnostics", Path(native.__file__).parents[2]),
        ("diagnostics/input", Path(native.__file__).parents[1]),
        ("diagnostics/input/receiver", Path(native.__file__).parent),
    ):
        owner = runtime / relative
        owner.mkdir()
        (owner / "__init__.py").write_text(
            f"__path__.append({str(source_directory)!r})\n", encoding="utf-8"
        )
    (runtime / "diagnostics/input/receiver/sdl_consumer.py").symlink_to(
        FIXTURE.resolve()
    )
    unrelated = tmp_path / "application-home"
    unrelated.mkdir()
    monkeypatch.chdir(unrelated)
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.setattr(resources, "RUNTIME_ROOT", installed)
    process = consumer_process.ConsumerProcess(
        backend="wayland",
        mode=ProducerMode(width=320, height=240, refresh=60),
        selection=profile_selection("batocera-v44-v3"),
    )
    try:
        yield process, marker
    finally:
        process.close()


def observe_credential_operands(
    monkeypatch: pytest.MonkeyPatch, operands: Mapping[str, str]
) -> None:
    """Replace only kernel privilege operands; retain real identity and lifetimes."""
    original_read = Path.read_text

    def observed_status(
        path: Path, encoding: str = "utf-8", errors: str | None = None
    ) -> str:
        text = original_read(path, encoding=encoding, errors=errors)
        if str(path).startswith("/proc/") and path.name == "status":
            return "\n".join(
                f"{key}: {operands[key]}" if key in operands else line
                for line in text.splitlines()
                for key in [line.split(":", 1)[0]]
            )
        return text

    monkeypatch.setattr(Path, "read_text", observed_status)
