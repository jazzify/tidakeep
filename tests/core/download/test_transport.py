import asyncio
from pathlib import Path

from pytest_mock import MockerFixture

from tidakeep.core.download.transport import STREAM_TIMEOUT, stream_to_file


def _response(mocker: MockerFixture, chunks: list[bytes]):
    content = mocker.Mock()

    async def iter_chunked(size: int):
        for chunk in chunks:
            yield chunk

    content.iter_chunked = iter_chunked

    res = mocker.Mock()
    res.content = content
    cm = mocker.Mock()
    cm.__aenter__ = mocker.AsyncMock(return_value=res)
    cm.__aexit__ = mocker.AsyncMock(return_value=False)
    return cm


def test_stream_to_file_uses_given_session(mocker: MockerFixture, tmp_path: Path):
    session = mocker.Mock()
    session.get.side_effect = [
        _response(mocker, [b"abc", b"def"]),
        _response(mocker, [b"ghi"]),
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


def test_stream_to_file_does_not_create_session(mocker: MockerFixture, tmp_path: Path):
    client_session = mocker.patch(
        "tidakeep.core.download.transport.aiohttp.ClientSession"
    )
    session = mocker.Mock()
    session.get.return_value = _response(mocker, [b"x"])

    asyncio.run(
        stream_to_file(["https://a"], tmp_path / "file.bin", lambda _: None, session)
    )

    client_session.assert_not_called()
