"""Preserve runtime account values and private audio routing."""

import ctypes
import ctypes.util
import grp
import os
import pwd
from pathlib import Path

import pytest

from batocera_gow.runtime.session import environment as session_environment
from batocera_gow.runtime.session import identity as runtime

from .environment_fixtures import RootedPaths


class TestRuntimeValues:
    """Keep configuration parsing independent from host account defaults."""

    def test_identity_preserves_explicit_zero(self) -> None:
        """Accept root explicitly rather than replacing zero with defaults."""
        assert runtime.identity({}) == (1000, 1000)
        assert runtime.identity({"PUID": "0", "PGID": "0"}) == (0, 0)

    @pytest.mark.parametrize("value", ["", "-1", " 0", "1:2", "4294967295", "one"])
    def test_identity_rejects_invalid_ids(self, value: str) -> None:
        """Reject ambiguous, negative and out-of-range account identifiers."""
        with pytest.raises(RuntimeError):
            runtime.identity({"PUID": value})

    @pytest.mark.parametrize(("value", "expected"), [("1920", 1920), ("1", 1)])
    def test_dimensions(self, value: str, expected: int) -> None:
        """Accept positive decimal dimensions, including the smallest valid value."""
        assert runtime.numeric(value, "width", positive=True) == expected

    @pytest.mark.parametrize("value", ["0", "-2", "1x2", ""])
    def test_dimensions_reject_invalid_values(self, value: str) -> None:
        """Reject empty, nondecimal and nonpositive dimensions."""
        with pytest.raises(RuntimeError):
            runtime.numeric(value, "width", positive=True)

    @pytest.mark.parametrize(
        ("server", "expected"),
        [
            ("unix:/run/wolf/pulse", "unix:/run/wolf/pulse"),
            ("tcp:session-host:4713", "tcp:session-host:4713"),
            ("/run/wolf/pulse", "unix:/run/wolf/pulse"),
        ],
    )
    def test_pulse_routing_keeps_session_identity(
        self, server: str, expected: str
    ) -> None:
        """Normalize socket syntax without losing negotiated sink or source."""
        env = {
            "PULSE_SERVER": server,
            "PULSE_SINK": "virtual_sink_123",
            "PULSE_SOURCE": "virtual_sink_123.monitor",
        }
        result = session_environment.normalize_audio(env.copy())
        assert result["PULSE_SERVER"] == expected
        assert result["PULSE_SINK"] == env["PULSE_SINK"]
        assert result["PULSE_SOURCE"] == env["PULSE_SOURCE"]

    def test_pulse_routing_requires_session_sink(self) -> None:
        """Refuse routing that cannot identify the negotiated session sink."""
        with pytest.raises(RuntimeError):
            session_environment.normalize_audio({"PULSE_SERVER": "unix:/socket"})

    def test_alsa_session_route_survives_appliance_and_user_load_hooks(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        pytestconfig: pytest.Config,
    ) -> None:
        """Evaluate real ALSA hooks and keep Pulse defaults despite user overrides."""
        soname = os.environ.get(
            "GOW_TEST_LIBASOUND", ctypes.util.find_library("asound")
        )
        stock = Path(
            os.environ.get("GOW_TEST_ALSA_CONFIG", "/usr/share/alsa/alsa.conf")
        )
        if soname is None:
            pytest.skip("libasound is required; supply GOW_TEST_LIBASOUND")
        if not stock.is_file() and "GOW_TEST_ALSA_CONFIG" not in os.environ:
            pytest.skip("ALSA definitions are required; supply GOW_TEST_ALSA_CONFIG")
        library = ctypes.CDLL(soname)
        pointer = ctypes.c_void_p
        library.snd_config_update_r.argtypes = [
            ctypes.POINTER(pointer),
            ctypes.POINTER(pointer),
            ctypes.c_char_p,
        ]
        library.snd_config_update_free.argtypes = [pointer]
        library.snd_config_search.argtypes = [
            pointer,
            ctypes.c_char_p,
            ctypes.POINTER(pointer),
        ]
        library.snd_config_evaluate.argtypes = [
            pointer,
            pointer,
            pointer,
            ctypes.POINTER(pointer),
        ]
        library.snd_config_get_string.argtypes = [
            pointer,
            ctypes.POINTER(ctypes.c_char_p),
        ]
        library.snd_config_delete.argtypes = [pointer]
        root, update = pointer(), pointer()
        (tmp_path / ".asoundrc").write_text(
            "pcm.!default { type null }\nctl.!default { type hw card 0 }\n",
            encoding="utf-8",
        )
        monkeypatch.setenv("HOME", str(tmp_path))
        monkeypatch.setenv("PULSE_SERVER", "unix:/session-specific-pulse")
        monkeypatch.setenv("PULSE_SINK", "virtual_sink_test")
        monkeypatch.setenv("PULSE_SOURCE", "virtual_sink_test.monitor")
        # Only the host definition include is redirected. Keep the packaged
        # routing and hook policy intact, without creating a global /usr path.
        private_runtime = tmp_path / "runtime"
        private_runtime.mkdir()
        configuration_text = (
            pytestconfig.rootpath / "build-assets/runtime/alsa.conf"
        ).read_text(encoding="utf-8")
        (private_runtime / "alsa.conf").write_text(
            configuration_text.replace(
                "</usr/share/alsa/alsa.conf>", "<" + str(stock) + ">", 1
            ),
            encoding="utf-8",
        )
        monkeypatch.setattr(session_environment, "RUNTIME_ROOT", private_runtime)
        configuration = session_environment.normalize_audio(
            {
                "PULSE_SERVER": "unix:/session-specific-pulse",
                "PULSE_SINK": "virtual_sink_test",
                "PULSE_SOURCE": "virtual_sink_test.monitor",
            }
        )["ALSA_CONFIG_PATH"]
        try:
            assert (
                library.snd_config_update_r(
                    ctypes.byref(root), ctypes.byref(update), os.fsencode(configuration)
                )
                >= 0
            )
            for name in (b"pcm.default", b"ctl.default"):
                node = pointer()
                assert library.snd_config_search(root, name, ctypes.byref(node)) == 0
                assert library.snd_config_evaluate(node, root, None, None) >= 0
                expected = {"type": "pulse", "server": "unix:/session-specific-pulse"}
                if name == b"pcm.default":
                    expected["device"] = "virtual_sink_test"
                for key, value in expected.items():
                    field, text = pointer(), ctypes.c_char_p()
                    assert (
                        library.snd_config_search(
                            node, key.encode(), ctypes.byref(field)
                        )
                        == 0
                    )
                    assert library.snd_config_get_string(field, ctypes.byref(text)) == 0
                    assert text.value is not None
                    assert text.value.decode() == value
        finally:
            if root.value:
                library.snd_config_delete(root)
            if update.value:
                library.snd_config_update_free(update)


def test_account_creation_is_confined_and_existing_identity_is_not_rewritten(
    appliance: RootedPaths, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Append absent identities once and refuse an incompatible existing user."""
    group_file = appliance.file("/etc/group", "stock:x:12:\n")
    passwd_file = appliance.file("/etc/passwd", "stock:x:12:12::/:/bin/false\n")

    def missing_number(number: int) -> None:
        raise KeyError(number)

    def missing_name(name: str) -> None:
        raise KeyError(name)

    monkeypatch.setattr(grp, "getgrgid", missing_number)
    monkeypatch.setattr(grp, "getgrnam", missing_name)
    monkeypatch.setattr(pwd, "getpwuid", missing_number)
    monkeypatch.setattr(pwd, "getpwnam", missing_name)
    assert runtime.account(1234, 2345) == "gowfull1234"
    assert (
        group_file.read_text(encoding="utf-8") == "stock:x:12:\ngowfull2345:x:2345:\n"
    )
    assert passwd_file.read_text(encoding="utf-8") == (
        "stock:x:12:12::/:/bin/false\n"
        "gowfull1234:x:1234:2345:GoW full x86:/userdata/system:/bin/bash\n"
    )

    def existing_group(number: int) -> grp.struct_group:
        return grp.struct_group(("existing", "x", number, []))

    def incompatible_user(number: int) -> pwd.struct_passwd:
        return pwd.struct_passwd(("existing", "x", number, 99, "", "/", "/bin/false"))

    monkeypatch.setattr(grp, "getgrgid", existing_group)
    monkeypatch.setattr(pwd, "getpwuid", incompatible_user)
    before = passwd_file.read_bytes(), group_file.read_bytes()
    with pytest.raises(RuntimeError, match="incompatible primary GID"):
        runtime.account(1234, 2345)
    assert (passwd_file.read_bytes(), group_file.read_bytes()) == before
