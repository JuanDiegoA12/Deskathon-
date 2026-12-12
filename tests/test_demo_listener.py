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
