import socket

import pytest


def test_demo_reserves_exclusive_loopback_socket_until_uvicorn_takes_over():
    from timba.demo_listener import reserve_listener

    with reserve_listener(0) as listener:
        address, port = listener.getsockname()
        assert address == "127.0.0.1"
        assert listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) == 1
        with pytest.raises(SystemExit, match=f"127.0.0.1:{port}"):
            reserve_listener(port)
    with reserve_listener(port):
        pass


def test_installed_library_persists_and_fedora_demo_creates_new_files(tmp_path):
    from timba.demo_listener import prepare_workspace

    installed = prepare_workspace(tmp_path, persistent=True)
    marker = installed / "proyectos.sqlite3"
    marker.write_text("existente")
    assert prepare_workspace(tmp_path, persistent=True) == installed
    assert marker.read_text() == "existente"
    assert installed.stat().st_mode & 0o777 == 0o700
    assert prepare_workspace(tmp_path, persistent=False) != prepare_workspace(tmp_path, persistent=False)
