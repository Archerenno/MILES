"""Tests for ``miles.server``: the socket, the server and running it on a thread."""

import socket
import sys
import threading
import time

import httpx
import pytest

from miles.config import Settings
from miles.server import HOST, PortUnavailableError, bind_socket, build_server


def test_build_server_is_local_on_the_configured_port(tmp_path, free_port) -> None:
    settings = Settings(db_path=tmp_path / "miles.db", port=free_port)
    server = build_server(settings)
    assert server.config.host == "127.0.0.1"
    assert server.config.port == free_port
    assert not settings.db_path.exists()


def test_bind_socket_listens_on_the_local_address(free_port: int) -> None:
    with bind_socket(free_port) as sock:
        assert sock.getsockname() == ("127.0.0.1", free_port)
        # Connecting works only if the socket is already listening.
        socket.create_connection((HOST, free_port), timeout=5).close()


def test_bind_socket_refuses_a_port_another_program_uses(free_port: int) -> None:
    with socket.socket() as other:
        other.bind((HOST, free_port))
        other.listen()
        with pytest.raises(PortUnavailableError) as caught:
            bind_socket(free_port)
    assert caught.value.port == free_port


def test_bind_socket_refuses_a_second_copy_of_miles(free_port: int) -> None:
    with bind_socket(free_port):
        with pytest.raises(PortUnavailableError):
            bind_socket(free_port)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows socket behaviour")
def test_no_other_program_can_share_the_port(free_port: int) -> None:
    with bind_socket(free_port), socket.socket() as other:
        other.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        with pytest.raises(OSError):
            other.bind((HOST, free_port))


def test_server_on_a_thread_answers_health_and_releases_the_port(
    tmp_path, free_port
) -> None:
    server = build_server(Settings(db_path=tmp_path / "miles.db", port=free_port))
    with bind_socket(free_port) as sock:
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]})
        thread.start()
        try:
            deadline = time.monotonic() + 30
            while not server.started and thread.is_alive():
                assert time.monotonic() < deadline, "the server did not start"
                time.sleep(0.02)
            response = httpx.get(
                f"http://{HOST}:{free_port}/api/health", trust_env=False
            )
            assert response.status_code == 200
            assert response.json()["name"] == "MILES"
        finally:
            server.should_exit = True
            thread.join(timeout=30)
    assert not thread.is_alive()
    bind_socket(free_port).close()
