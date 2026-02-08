from io import BytesIO

from server.mcp_stdio import _read_message


def test_read_message_invalid_header_does_not_signal_eof() -> None:
    stream = BytesIO(b"Content-Length: nope\r\n\r\nContent-Length: 2\r\n\r\n{}")

    first = _read_message(stream)
    assert first.status == "invalid"

    second = _read_message(stream)
    assert second.status == "ok"
    assert second.message == {}


def test_read_message_invalid_json_does_not_signal_eof() -> None:
    stream = BytesIO(b"Content-Length: 3\r\n\r\nabcContent-Length: 2\r\n\r\n{}")

    first = _read_message(stream)
    assert first.status == "invalid"

    second = _read_message(stream)
    assert second.status == "ok"
    assert second.message == {}


def test_read_message_eof_signals_eof_status() -> None:
    stream = BytesIO(b"")
    out = _read_message(stream)
    assert out.status == "eof"
