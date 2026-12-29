"""Recognize only exact source-caught stock43 evmapy logging envelopes."""

import re

from .logging_errors import LOGGING_BYTE_LIMIT, LOGGING_LINE_LIMIT

# Exact stock43 call sites. These form the startup call graph, not a general
# traceback exception allowlist. The original bytes remain in private evidence.
_EVMAPY_CALLS = {
    "__main__:122:main": (
        "logger.info(\"%s %s initializing\", info['name'], info['version'])"
    ),
    "__main__:123:main": 'logger.info("running as user %s", "root")',
    "__main__:124:main": (
        "logger.info(\"using configuration directory %s\", info['config_dir'])"
    ),
    "__main__:125:main": "x = evmapy.multiplexer.Multiplexer()",
    "multiplexer:86:__init__": "self._controller = evmapy.controller.Controller(self)",
    "multiplexer:89:__init__": "target_keys = self._scan_devices()",
    "multiplexer:139:_log_device_count": (
        'self._logger.info("handling %d device(s)", len(self.devices))'
    ),
    "multiplexer:148:_scan_devices": 'self._logger.info("scanning devices...")',
    "multiplexer:153:_scan_devices": "target_keys_dev = self._add_device(dev_path)",
    "multiplexer:156:_scan_devices": "self._log_device_count()",
    "multiplexer:171:_add_device": "source = evmapy.source.Source(device)",
    "multiplexer:177:_add_device": "self._logger.error(str(exc))",
    "source:63:__init__": "self.load_config()",
    "source:92:load_config": "(self._config, self._raw_config) = evmapy.config.load(",
    "config:201:load": "config_input = read(path)",
    "config:208:load": "raise ConfigError(exc, path)",
    "config:209:load": 'logging.getLogger().info("%s: loaded %s", device.fn, path)',
    "config:223:read": "with open(path) as config_file:",
    "controller:76:send_request": (
        "client_socket.sendto(request_data, _get_control_socket_path())"
    ),
    "controller:129:__init__": "send_request({",
    "controller:136:__init__": 'self._logger.info("removing stale control socket")',
}
_EVMAPY_START = ("__main__:125:main", "multiplexer:89:__init__")
_EVMAPY_SCAN = (*_EVMAPY_START, "multiplexer:153:_scan_devices")
_EVMAPY_SOURCE = (
    "multiplexer:171:_add_device",
    "source:63:__init__",
    "source:92:load_config",
)
_EVMAPY_STACKS: dict[tuple[str, ...], bytes] = {
    ("__main__:122:main",): b"'%s %s initializing'",
    ("__main__:123:main",): b"'running as user %s'",
    ("__main__:124:main",): b"'using configuration directory %s'",
    (
        "__main__:125:main",
        "multiplexer:86:__init__",
        "controller:136:__init__",
    ): b"'removing stale control socket'",
    (*_EVMAPY_START, "multiplexer:148:_scan_devices"): b"'scanning devices...'",
    (
        *_EVMAPY_START,
        "multiplexer:156:_scan_devices",
        "multiplexer:139:_log_device_count",
    ): b"'handling %d device(s)'",
    (*_EVMAPY_SCAN, *_EVMAPY_SOURCE, "config:209:load"): b"'%s: loaded %s'",
}
_EXCEPTION_CHAIN = (
    b"\nDuring handling of the above exception, another exception occurred:\n\n"
)
_SYSLOG_ERROR = (
    b"Traceback (most recent call last):\n"
    b'  File "/usr/lib/python3.12/logging/handlers.py", line 1004, in emit\n'
    b"    self.socket.send(msg)\n"
    b"OSError: [Errno 9] Bad file descriptor\n"
    + _EXCEPTION_CHAIN
    + b"Traceback (most recent call last):\n"
    b'  File "/usr/lib/python3.12/logging/handlers.py", '
    b"line 872, in _connect_unixsocket\n"
    b"    self.socket.connect(address)\n"
    b"FileNotFoundError: [Errno 2] No such file or directory\n"
    + _EXCEPTION_CHAIN
    + b"Traceback (most recent call last):\n"
    b'  File "/usr/lib/python3.12/logging/handlers.py", line 1007, in emit\n'
    b"    self._connect_unixsocket(self.address)\n"
    b'  File "/usr/lib/python3.12/logging/handlers.py", '
    b"line 883, in _connect_unixsocket\n"
    b"    self.socket.connect(address)\n"
    b"FileNotFoundError: [Errno 2] No such file or directory\n"
)


def _evmapy_frames(lines: list[bytes]) -> tuple[str, ...] | None:
    """Validate exact source-pinned frames and statements, including caret rows."""
    frames: list[str] = []
    index = 0
    while index < len(lines):
        match = re.fullmatch(
            rb'  File "/usr/lib/python3.12/site-packages/evmapy/([a-z_]+)\.py", '
            rb"line ([0-9]+), in ([A-Za-z_]+)",
            lines[index],
        )
        if match is None or index + 1 >= len(lines):
            return None
        key = b":".join(match.groups()).decode("ascii")
        statement = _EVMAPY_CALLS.get(key)
        if statement is None or lines[index + 1] != b"    " + statement.encode():
            return None
        frames.append(key)
        index += 2
        if index < len(lines) and re.fullmatch(rb" +[~^]+", lines[index]):
            index += 1
    return tuple(frames)


def _evmapy_context(prefix: bytes, stack: tuple[str, ...], event: str | None) -> bool:
    """Recognize only source-caught stale-control and SAME final-config contexts."""
    if not prefix:
        return stack[-1] not in (
            "controller:136:__init__",
            "multiplexer:177:_add_device",
        )
    parts = prefix.split(_EXCEPTION_CHAIN)
    if parts[-1] != b"":
        return False
    traces: list[tuple[tuple[str, ...] | None, bytes]] = []
    for part in parts[:-1]:
        lines = part.splitlines()
        if not lines or lines[0] != b"Traceback (most recent call last):":
            return False
        traces.append((_evmapy_frames(lines[1:-1]), lines[-1]))
    if stack[-1] == "controller:136:__init__":
        return traces == [
            (
                ("controller:129:__init__", "controller:76:send_request"),
                b"FileNotFoundError: [Errno 2] No such file or directory",
            )
        ]
    if (
        stack != (*_EVMAPY_SCAN, "multiplexer:177:_add_device")
        or event is None
        or re.fullmatch(r"event[0-9]+", event) is None
    ):
        return False
    path = b"/var/run/evmapy/" + event.encode("ascii") + b".json"
    detail = b"[Errno 2] No such file or directory: '" + path + b"'"
    return traces == [
        (("config:201:load", "config:223:read"), b"FileNotFoundError: " + detail),
        (
            (*_EVMAPY_SOURCE, "config:208:load"),
            b"evmapy.config.ConfigError: " + path + b": " + detail,
        ),
    ]


def handled_evmapy_output(output: bytes, event: str | None) -> bytes | None:
    """Remove only complete handled stock blocks from the classification view."""
    lines = output.splitlines(keepends=True)
    retained: list[bytes] = []
    index = 0
    while index < len(lines):
        if lines[index] != b"--- Logging error ---\n":
            retained.append(lines[index])
            index += 1
            continue
        end = index + 1
        while end < len(lines) and not lines[end].startswith(b"Arguments: "):
            end += 1
        block = b"".join(lines[index + 1 : end + 1])
        if (
            end == len(lines)
            or len(block) > LOGGING_BYTE_LIMIT
            or end - index > LOGGING_LINE_LIMIT
        ):
            return None
        body, separator, callstack = block.partition(b"Call stack:\n")
        if not separator or not body.endswith(_SYSLOG_ERROR):
            return None
        prefix = body[: -len(_SYSLOG_ERROR)]
        stack_lines = callstack.splitlines()
        if stack_lines[:2] != [
            b'  File "/usr/bin/evmapy", line 8, in <module>',
            b"    sys.exit(main())",
        ] or not stack_lines[-2].startswith(b"Message: "):
            return None
        stack = _evmapy_frames(stack_lines[2:-2])
        if not stack or not _evmapy_context(prefix, stack, event):
            return None
        message = _EVMAPY_STACKS.get(stack)
        if (
            stack == (*_EVMAPY_SCAN, "multiplexer:177:_add_device")
            and event is not None
        ):
            path = b"/var/run/evmapy/" + event.encode("ascii") + b".json"
            message = (
                b'"'
                + path
                + b": [Errno 2] No such file or directory: '"
                + path
                + b"'\""
            )
        if message is None or stack_lines[-2] != b"Message: " + message:
            return None
        index = end + 1
    return b"".join(retained)
