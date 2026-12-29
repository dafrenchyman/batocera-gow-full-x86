"""Owned loopback TLS peer with a deliberately public synthetic identity."""

import socket
import ssl
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from .values import LOCATION


def create_loopback_tls(tmp_path: Path) -> tuple[Path, ssl.SSLContext]:
    """Supply a real TLS peer with a certificate trusted only by the test curl."""
    certificate = tmp_path / "loopback.pem"
    key = tmp_path / "loopback.key"
    # Deliberately public test identity. The key is only used by the loopback peer.
    key.write_text(
        "-----BEGIN PRIVATE KEY-----\n"  # pragma: allowlist secret
        # pragma: allowlist nextline secret
        "MIGHAgEAMBMGByqGSM49AgEGCCqGSM49AwEHBG0wawIBAQQg3X0JjHijXWXlYkOt\n"
        # pragma: allowlist nextline secret
        "P1GneCHu55xbVUMibKGL5R4xJ56hRANCAASosYTvjfj7sN7apW+anwK/9NwAo5HM\n"
        # pragma: allowlist nextline secret
        "ypl3G3W0CQL1s1oeJbCBAxfZtvvdzXn3tfA4OIga9NjZ2WkgfgCG9jug\n"
        "-----END PRIVATE KEY-----\n",
        encoding="ascii",
    )
    certificate.write_text(
        "-----BEGIN CERTIFICATE-----\n"
        # pragma: allowlist nextline secret
        "MIIBlTCCATugAwIBAgIUDu7loa7wjiSviOU69DwcLWaE9A8wCgYIKoZIzj0EAwIw\n"
        # pragma: allowlist nextline secret
        "FDESMBAGA1UEAwwJbG9jYWxob3N0MCAXDTIwMDEwMTAwMDAwMFoYDzIxMjAwMTAx\n"
        # pragma: allowlist nextline secret
        "MDAwMDAwWjAUMRIwEAYDVQQDDAlsb2NhbGhvc3QwWTATBgcqhkjOPQIBBggqhkjO\n"
        # pragma: allowlist nextline secret
        "PQMBBwNCAASosYTvjfj7sN7apW+anwK/9NwAo5HMypl3G3W0CQL1s1oeJbCBAxfZ\n"
        # pragma: allowlist nextline secret
        "tvvdzXn3tfA4OIga9NjZ2WkgfgCG9jugo2kwZzAdBgNVHQ4EFgQUDiptrrE6X8ZX\n"
        # pragma: allowlist nextline secret
        "6RmmgiyUurfkBPcwHwYDVR0jBBgwFoAUDiptrrE6X8ZX6RmmgiyUurfkBPcwDwYD\n"
        # pragma: allowlist nextline secret
        "VR0TAQH/BAUwAwEB/zAUBgNVHREEDTALgglsb2NhbGhvc3QwCgYIKoZIzj0EAwID\n"
        # pragma: allowlist nextline secret
        "SAAwRQIhALWoWv1LPE60EJwvrugyD2YH8fni3Y5VejbinaggKZ9HAiAzQHQ9xV45\n"
        # pragma: allowlist nextline secret
        "sgZoZEJlClg5Umg+94c+liNZpXR4zjxuVQ==\n"
        "-----END CERTIFICATE-----\n",
        encoding="ascii",
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(certificate, key)
    return certificate, tls


@contextmanager
def loopback_exchange(
    tls: ssl.SSLContext,
    *,
    reply: bytes,
    hold_open: bool,
    read_body: bool = True,
    method: str = "PATCH",
) -> Iterator[tuple[int, list[bytes]]]:
    """Serve a response on loopback and record the request body read by TLS."""
    stop = threading.Event()
    observed: list[bytes] = []
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        listener.settimeout(2)

        def serve() -> None:
            peer, _ = listener.accept()
            with peer:
                peer.settimeout(2)
                with (
                    tls.wrap_socket(peer, server_side=True) as session,
                    session.makefile("rb") as stream,
                ):
                    assert stream.readline().startswith(method.encode("ascii") + b" ")
                    length = 0
                    while (line := stream.readline()) not in {b"\r\n", b""}:
                        if line.lower().startswith(b"content-length:"):
                            length = int(line.partition(b":")[2])
                    if read_body:
                        observed.append(stream.read(length))
                    session.sendall(reply)
                    if hold_open:
                        stop.wait(2)
                    else:
                        with suppress(OSError):
                            session.unwrap().close()

        worker = threading.Thread(target=serve)
        worker.start()
        try:
            yield listener.getsockname()[1], observed
        finally:
            stop.set()
            worker.join(3)
            assert not worker.is_alive()


def patch_reply(*, location: str = LOCATION, range_value: str = "0-10") -> bytes:
    """Declare more response bytes than the peer will send."""
    return (
        "HTTP/1.1 202 Accepted\r\n"
        f"Range: {range_value}\r\nLocation: {location}\r\n"
        "Content-Length: 30\r\n\r\nx"
    ).encode("ascii")
