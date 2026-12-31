import asyncio
from pathlib import Path

import pytest
from pytest_mock import MockerFixture
from support import http_error

from tidakeep.core.download.transport import STREAM_TIMEOUT, stream_to_file


def _response(mocker: MockerFixture, async_cm, chunks: list[bytes]):
    content = mocker.Mock()

    async def iter_chunked(size: int):
        for chunk in chunks:
            yield chunk

    content.iter_chunked = iter_chunked

    res = mocker.Mock()
    res.content = content
    return async_cm(res)


def test_stream_to_file_uses_given_session(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    session = mocker.Mock()
    session.get.side_effect = [
        _response(mocker, async_cm, [b"abc", b"def"]),
        _response(mocker, async_cm, [b"ghi"]),
    ]
    destination = tmp_path / "file.bin"
    progress: list[int] = []

    asyncio.run(
        stream_to_file(
            ["https://a", "https://b"],
            destination,
            progress.append,
            session,
        )
    )

    assert destination.read_bytes() == b"abcdefghi"
    assert progress == [3, 3, 3]
    for call, url in zip(session.get.call_args_list, ["https://a", "https://b"]):
        assert call.args == (url,)
        assert call.kwargs["timeout"] is STREAM_TIMEOUT


def test_stream_to_file_does_not_create_session(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    client_session = mocker.patch(
        "tidakeep.core.download.transport.aiohttp.ClientSession"
    )
    session = mocker.Mock()
    session.get.return_value = _response(mocker, async_cm, [b"x"])

    asyncio.run(
        stream_to_file(["https://a"], tmp_path / "file.bin", lambda _: None, session)
    )

    client_session.assert_not_called()


def test_stream_to_file_http_error_leaves_no_file(
    mocker: MockerFixture, tmp_path: Path, async_cm
):
    res = mocker.Mock()
    res.raise_for_status.side_effect = http_error(403)
    session = mocker.Mock()
    session.get.return_value = async_cm(res)

    with pytest.raises(type(http_error(403))):
        asyncio.run(
            stream_to_file(
                ["https://stream"], tmp_path / "out.flac", mocker.Mock(), session
            )
        )

    assert list(tmp_path.iterdir()) == []
