"""Adapt stock resolution commands to one immutable Wolf producer mode.

Native refresh zero means unspecified, not a measured zero-Hz producer. Only
that current mode receives nominal Hz in queries. Accepted selections still
configure the real output and require an independent unchanged-state readback.
"""

import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from pathlib import Path

MAX_MODE_BYTES = 4096
MAX_OUTPUT_NAME_LENGTH = 256
MIN_OUTPUT_NAME_CODEPOINT = ord("!")


@dataclass(frozen=True)
class ProducerMode:
    """Immutable producer dimensions in pixels and nominal integer Hz."""

    width: int
    height: int
    refresh: int

    def __post_init__(self) -> None:
        """Refuse noninteger and nonpositive producer metadata."""
        for name, value in asdict(self).items():
            if type(value) is not int or value <= 0:
                message = f"Producer {name} must be a positive integer"
                raise ValueError(message)

    @classmethod
    def from_environment(cls, env: Mapping[str, str]) -> "ProducerMode":
        """Read every actual GAMESCOPE value without defaults.

        Raises:
            ValueError: If a required value is absent or not positive integer text.
        """
        values: list[int] = []
        for key in ("GAMESCOPE_WIDTH", "GAMESCOPE_HEIGHT", "GAMESCOPE_REFRESH"):
            raw = env.get(key, "")
            if not re.fullmatch(r"[0-9]+", raw) or int(raw) <= 0:
                message = f"{key} must contain an actual positive producer integer"
                raise ValueError(message)
            values.append(int(raw))
        return cls(width=values[0], height=values[1], refresh=values[2])


def _object(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or any(not isinstance(key, str) for key in value):
        message = "Expected a JSON object with string keys"
        raise ValueError(message)
    return {str(key): item for key, item in value.items()}


@dataclass
class _State:
    outputs: list[dict[str, object]]
    output: dict[str, object]
    current: dict[str, object]

    @classmethod
    def parse(cls, text: str, mode: ProducerMode) -> "_State":
        state = cls.parse_raw(text)
        if (state.current["width"], state.current["height"]) != (
            mode.width,
            mode.height,
        ):
            message = "Actual nested geometry does not match the immutable producer"
            raise ValueError(message)
        return state

    @classmethod
    def parse_raw(cls, text: str) -> "_State":
        """Read actual backend geometry without assigning producer dimensions."""
        raw: object = json.loads(text)
        if not isinstance(raw, list):
            message = "Backend state must be a JSON output array"
            raise ValueError(message)  # noqa: TRY004 - malformed external JSON state, not a Python caller argument type.
        outputs = [_object(item) for item in raw]
        enabled = [output for output in outputs if output.get("enabled") is True]
        if len(enabled) != 1:
            message = "Expected exactly one enabled nested output"
            raise ValueError(message)
        output = enabled[0]
        if not isinstance(output.get("name"), str) or not output["name"]:
            message = "Backend output has no real name"
            raise ValueError(message)
        raw_modes = output.get("modes")
        if not isinstance(raw_modes, list):
            message = "Backend output has no mode array"
            raise ValueError(message)  # noqa: TRY004 - malformed external JSON mode array.
        modes = [_object(item) for item in raw_modes]
        output["modes"] = modes
        currents = [item for item in modes if item.get("current") is True]
        if len(currents) != 1:
            message = "Expected exactly one current nested mode"
            raise ValueError(message)
        current = currents[0]
        width, height = current.get("width"), current.get("height")
        if (
            not isinstance(width, int)
            or isinstance(width, bool)
            or not isinstance(height, int)
            or isinstance(height, bool)
            or width <= 0
            or height <= 0
        ):
            message = "Actual nested geometry must contain positive integer pixels"
            raise ValueError(message)
        refresh = current.get("refresh")
        if (
            isinstance(refresh, bool)
            or not isinstance(refresh, (int, float))
            or not Decimal(str(refresh)).is_finite()
            or refresh < 0
        ):
            message = "Backend current refresh must be a finite nonnegative Hz number"
            raise ValueError(message)
        return cls(outputs=outputs, output=output, current=current)


@dataclass
class _Outcome:
    requested: list[str]
    producer: ProducerMode | None = None
    stage: str = "configuration"
    forwarded: list[str] = field(default_factory=list)
    backend_calls: list[dict[str, object]] = field(default_factory=list)
    before: list[dict[str, object]] | None = None
    after: list[dict[str, object]] | None = None
    verified: bool = False
    returncode: int = 2
    error: str | None = None


class _BackendError(Exception):
    def __init__(self, result: subprocess.CompletedProcess[str]) -> None:
        self.result = result
        super().__init__(f"Real wlr-randr failed with exit {result.returncode}")


def _receipt_directory(environment: Mapping[str, str]) -> Path:
    path = Path(
        environment.get("GOW_RESOLUTION_RECEIPT_DIR", "/run/gow/resolution-adapter")
    )
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.geteuid()
        or stat.S_IMODE(info.st_mode) != stat.S_IRWXU
    ):
        message = "Resolution receipt directory must be an owned private directory"
        raise ValueError(message)
    return path


def _write_receipt(directory: Path, outcome: _Outcome) -> None:
    descriptor, filename = tempfile.mkstemp(
        prefix="outcome-", suffix=".json", dir=directory
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(obj=asdict(outcome), fp=stream, allow_nan=False, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        directory_fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    except (OSError, ValueError):
        Path(filename).unlink(missing_ok=True)
        raise


class ResolutionAdapter:
    """Query or reselect the current producer mode through the real backend.

    Args:
        mode: Validated, immutable producer pixels and nominal integer Hz.
        backend: Absolute stock command, never the PATH-selected wrapper.
        environment: Explicit child environment including a private
            GOW_RESOLUTION_RECEIPT_DIR. A snapshot is taken at construction.

    Every public operation returns captured stdout, stderr and status, and writes
    a unique durable JSON outcome. Validation and receipt failures return 2.
    Real backend failures retain their nonzero status and diagnostic streams.
    No operation changes producer metadata or silently accepts an alternate mode.
    """

    def __init__(
        self,
        mode: ProducerMode,
        backend: Path = Path("/usr/bin/wlr-randr"),
        *,
        environment: Mapping[str, str],
    ) -> None:
        """Borrow the backend command and snapshot this session's environment."""
        if not backend.is_absolute():
            message = "Resolution backend must be an absolute path"
            raise ValueError(message)
        self.mode = mode
        self.backend = backend
        self.environment = dict(environment)

    def query(self, *, json_output: bool = False) -> subprocess.CompletedProcess[str]:
        """Return real output metadata with nominal Hz only on current refresh0."""
        return self.execute(["--json"] if json_output else [])

    def apply(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        """Submit an explicit fixed-state selection and independently verify it.

        Unsupported output, resize, refresh, custom-mode and unrelated operations
        are refused before a real mutation. Existing on/position/transform/scale
        selections are forwarded only when they preserve the current state.
        """
        return self._run(args, operation_required=True)

    def execute(self, args: Sequence[str]) -> subprocess.CompletedProcess[str]:
        """Run one command with an independent outcome, even if stock masks it."""
        return self._run(args)

    def synchronize_startup(self) -> subprocess.CompletedProcess[str]:
        """Establish real producer pixels before native stock consumers start.

        Only the supported single nested raw0 output may be resized, once, with
        omitted refresh. An independent readback must pass the ordinary producer
        guard and preserve all non-mode metadata. Failures retain normal outcome
        receipts and prevent the caller from launching stock consumers.
        """
        return self._run([], startup=True)

    def _run(
        self,
        args: Sequence[str],
        *,
        operation_required: bool = False,
        startup: bool = False,
    ) -> subprocess.CompletedProcess[str]:
        requested = list(args)
        outcome = _Outcome(requested=requested, producer=self.mode)
        try:
            directory = _receipt_directory(self.environment)
        except (OSError, ValueError) as error:
            return self._error_result(requested, error)
        try:
            if operation_required and (not requested or requested == ["--json"]):
                message = "apply requires an explicit output operation"
                raise ValueError(message)  # noqa: TRY301 - this refusal must use the common mandatory outcome-receipt boundary.
            result = (
                self._synchronize_startup(outcome)
                if startup
                else self._execute(requested, outcome)
            )
        except _BackendError as error:
            result = error.result
            outcome.error = str(error)
        except (OSError, ValueError, subprocess.TimeoutExpired) as error:
            result = self._error_result(requested, error)
            outcome.error = str(error)
        outcome.returncode = result.returncode
        try:
            _write_receipt(directory, outcome)
        except (OSError, ValueError) as error:
            diagnostic = f"resolution adapter receipt failed: {error}\n"
            return subprocess.CompletedProcess(
                args=requested,
                returncode=result.returncode or 2,
                stdout=result.stdout,
                stderr=result.stderr + diagnostic,
            )
        return result

    @staticmethod
    def _error_result(
        args: list[str], error: Exception
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            args=args, returncode=2, stdout="", stderr=f"resolution adapter: {error}\n"
        )

    def _call(
        self, args: list[str], outcome: _Outcome
    ) -> subprocess.CompletedProcess[str]:
        result = subprocess.run(  # noqa: S603 - explicit real backend and validated fixed-mode argv; no shell.
            args=[str(self.backend), *args],
            env=self.environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=8,
            check=False,
        )
        outcome.backend_calls.append(
            {"args": args, "returncode": result.returncode, "stderr": result.stderr}
        )
        if result.returncode:
            raise _BackendError(result)
        return result

    def _synchronize_startup(
        self, outcome: _Outcome
    ) -> subprocess.CompletedProcess[str]:
        outcome.stage = "startup-query"
        initial = self._call(["--json"], outcome)
        state = _State.parse_raw(initial.stdout)
        outcome.before = state.outputs
        self._validate_startup_state(state)
        if (state.current["width"], state.current["height"]) != (
            self.mode.width,
            self.mode.height,
        ):
            outcome.forwarded = [
                "--output",
                str(state.output["name"]),
                "--custom-mode",
                f"{self.mode.width}x{self.mode.height}",
            ]
            outcome.stage = "startup-apply"
            self._call(outcome.forwarded, outcome)
        outcome.stage = "startup-verify"
        result = self._call(["--json"], outcome)
        after = _State.parse(result.stdout, self.mode)
        outcome.after = after.outputs
        self._validate_startup_state(after)
        before_metadata = {
            key: value for key, value in state.output.items() if key != "modes"
        }
        after_metadata = {
            key: value for key, value in after.output.items() if key != "modes"
        }
        if before_metadata != after_metadata:
            message = "Unrequested nested output metadata changed during startup"
            raise ValueError(message)
        outcome.verified = True
        outcome.stage = "startup-verified"
        return result

    @staticmethod
    def _validate_startup_state(state: _State) -> None:
        position = _object(state.output.get("position"))
        if any(type(position.get(axis)) is not int for axis in ("x", "y")):
            message = "Native startup position must contain integer coordinates"
            raise ValueError(message)
        if (
            len(state.outputs) != 1
            or state.current["refresh"] != 0
            or state.output.get("adaptive_sync") is not True
            or state.output.get("transform") != "normal"
            or type(state.output.get("scale")) not in (int, float)
            or state.output["scale"] != 1
        ):
            message = "Unsupported native startup output state"
            raise ValueError(message)
        name = str(state.output["name"])
        if len(name) > MAX_OUTPUT_NAME_LENGTH or any(
            ord(character) < MIN_OUTPUT_NAME_CODEPOINT for character in name
        ):
            message = "Invalid native startup output name"
            raise ValueError(message)

    def _execute(
        self, args: list[str], outcome: _Outcome
    ) -> subprocess.CompletedProcess[str]:
        outcome.stage = "query-state"
        initial = self._call(["--json"], outcome)
        state = _State.parse(initial.stdout, self.mode)
        outcome.before = state.outputs
        if not args or args == ["--json"]:
            outcome.stage = "query"
            return self._query(args=args, state=state, outcome=outcome)
        outcome.stage = "validate"
        forwarded = self._selection(args, state)
        outcome.forwarded = forwarded
        outcome.stage = "apply"
        result = self._call(forwarded, outcome)
        outcome.stage = "verify"
        after = self._call(["--json"], outcome)
        observed: object = json.loads(after.stdout)
        if isinstance(observed, list):
            outcome.after = [_object(item) for item in observed]
        if observed != state.outputs:
            message = "Real output state changed after fixed-session selection"
            raise ValueError(message)
        outcome.verified = True
        outcome.stage = "verified"
        return result

    def _query_json(self, state: _State) -> str:
        """Add nominal zero-refresh metadata without changing before-state data."""
        outputs = deepcopy(state.outputs)
        if state.current["refresh"] == 0:
            for output in outputs:
                if output["name"] != state.output["name"]:
                    continue
                raw_modes = output["modes"]
                if not isinstance(raw_modes, list):
                    message = "Backend output has no mode array"
                    raise ValueError(message)  # noqa: TRY004 - malformed external JSON state.
                modes = [_object(item) for item in raw_modes]
                output["modes"] = modes
                for mode in modes:
                    if mode.get("current") is True:
                        mode["refresh"] = self.mode.refresh
        return json.dumps(outputs) + "\n"

    def _query(
        self, args: list[str], state: _State, outcome: _Outcome
    ) -> subprocess.CompletedProcess[str]:
        if args:
            return subprocess.CompletedProcess(
                args=args,
                returncode=0,
                stdout=self._query_json(state),
                stderr="",
            )
        result = self._call([], outcome)
        if state.current["refresh"] != 0:
            return result
        pattern = re.compile(
            rf"^(    {self.mode.width}x{self.mode.height} px)"
            r"(?:, 0(?:\.0+)? Hz)?"
            r"( \((?:preferred, )?current(?:, preferred)?\))(\r?\n)?$"
        )
        lines = result.stdout.splitlines(keepends=True)
        selected = False
        count = 0
        for index, line in enumerate(lines):
            if line and not line[0].isspace():
                selected = line.startswith(str(state.output["name"]) + " ")
            match = pattern.fullmatch(line) if selected else None
            if match:
                lines[index] = (
                    match[1]
                    + f", {self.mode.refresh}.000000 Hz"
                    + match[2]
                    + (match[3] or "")
                )
                count += 1
        if count != 1:
            message = "Expected one real current-mode text line for the selected output"
            raise ValueError(message)
        return subprocess.CompletedProcess(
            args=args, returncode=0, stdout="".join(lines), stderr=result.stderr
        )

    def _selection(self, args: list[str], state: _State) -> list[str]:
        forwarded: list[str] = []
        selected = False
        seen: set[str] = set()
        index = 0
        while index < len(args):
            option = args[index]
            index += 1
            if option in seen:
                message = f"Duplicate operation is unsupported: {option}"
                raise ValueError(message)
            seen.add(option)
            if option == "--dryrun":
                forwarded.append(option)
                continue
            if option == "--on" and selected:
                forwarded.append(option)
                continue
            if index == len(args):
                message = f"Missing or unsupported option value: {option}"
                raise ValueError(message)
            value = args[index]
            index += 1
            if option == "--output":
                if value != state.output["name"]:
                    message = "Unknown or inactive output selection"
                    raise ValueError(message)
                selected = True
            elif not selected:
                message = "An explicit output selection is required"
                raise ValueError(message)
            else:
                value = self._operation_value(option, value, state)
            forwarded.extend([option, value])
        if not selected or not seen.intersection(
            {"--on", "--mode", "--pos", "--transform", "--scale"}
        ):
            message = "An explicit supported output operation is required"
            raise ValueError(message)
        return forwarded

    def _operation_value(self, option: str, value: str, state: _State) -> str:
        if option == "--mode":
            return self._mode_selection(value, state)
        if not self._unchanged_operation(option, value, state):
            message = f"Unsupported fixed-session operation: {option}"
            raise ValueError(message)
        return value

    def _mode_selection(self, value: str, state: _State) -> str:
        match = re.fullmatch(
            r"([0-9]+)x([0-9]+)(?:@([0-9]+(?:\.[0-9]+)?)(?:Hz)?)?", value
        )
        if not match or (int(match[1]), int(match[2])) != (
            self.mode.width,
            self.mode.height,
        ):
            message = "Unsupported fixed-session dimensions or custom mode"
            raise ValueError(message)
        native_rate = Decimal(str(state.current["refresh"]))
        rate = Decimal(self.mode.refresh) if native_rate == 0 else native_rate
        if match[3] is not None and Decimal(match[3]) != rate:
            message = "Unsupported fixed-session refresh"
            raise ValueError(message)
        size = f"{self.mode.width}x{self.mode.height}"
        return size if native_rate == 0 else f"{size}@{native_rate}Hz"

    @staticmethod
    def _unchanged_operation(option: str, value: str, state: _State) -> bool:
        if option == "--transform":
            return value == state.output.get("transform")
        if option == "--pos":
            position = _object(state.output.get("position"))
            return value == f"{position.get('x')},{position.get('y')}"
        scale = state.output.get("scale")
        if (
            option == "--scale"
            and isinstance(scale, (int, float))
            and not isinstance(scale, bool)
            and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value)
        ):
            return Decimal(value) == Decimal(str(scale))
        return False


def load_producer_mode(path: Path) -> ProducerMode:
    """Read startup's immutable root-owned producer JSON, never mutable env data.

    The regular file must be root-owned, not group/world writable, and contain
    positive integer width, height and refresh. Symlinks and oversized files are
    rejected. The startup owner writes it outside application-writable state.

    Raises:
        OSError: If the file cannot be opened securely or read.
        ValueError: If ownership, permissions, shape or producer values are invalid.
    """
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "r", encoding="utf-8") as stream:
        info = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != 0
            or info.st_mode & 0o022
            or info.st_size > MAX_MODE_BYTES
        ):
            message = (
                "Producer mode file must be a small root-owned nonwritable regular file"
            )
            raise ValueError(message)
        raw = _object(json.load(stream))
    values: list[int] = []
    for key in ("width", "height", "refresh"):
        value = raw.get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            message = f"Producer mode file {key} must be a positive integer"
            raise ValueError(message)
        values.append(value)
    return ProducerMode(width=values[0], height=values[1], refresh=values[2])


def main(
    argv: Sequence[str] | None = None, *, environment: Mapping[str, str] | None = None
) -> int:
    """Run the PATH command using only startup's root-owned producer identity.

    GOW_SESSION_MODE_FILE selects the immutable startup JSON. Inherited
    GAMESCOPE values never replace it. GOW_RESOLUTION_RECEIPT_DIR selects the
    application-owned private runtime directory for independent outcomes.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    env = dict(os.environ if environment is None else environment)
    try:
        mode_file = env.get("GOW_SESSION_MODE_FILE")
        if not mode_file:
            message = (
                "GOW_SESSION_MODE_FILE is required; "
                "inherited producer values are not authority"
            )
            raise ValueError(message)  # noqa: TRY301 - configuration refusal must also publish its independent outcome receipt.
        mode = load_producer_mode(Path(mode_file))
    except (OSError, ValueError) as error:
        outcome = _Outcome(requested=args, error=str(error))
        try:
            _write_receipt(_receipt_directory(env), outcome)
        except (OSError, ValueError) as receipt_error:
            sys.stderr.write(f"resolution adapter receipt failed: {receipt_error}\n")
        sys.stderr.write(f"resolution adapter: {error}\n")
        return 2
    result = ResolutionAdapter(mode=mode, environment=env).execute(args)
    sys.stdout.write(result.stdout)
    sys.stderr.write(result.stderr)
    return result.returncode if result.returncode >= 0 else 128 - result.returncode


if __name__ == "__main__":
    sys.exit(main())
