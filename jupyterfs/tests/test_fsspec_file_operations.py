from base64 import b64encode
from unittest.mock import Mock

import pytest
from tornado.web import HTTPError

from jupyterfs.manager.fsspec import FSSpecManager


@pytest.fixture
def manager(tmp_path):
    pytest.importorskip("fsspec")
    return FSSpecManager(tmp_path.as_uri())


@pytest.mark.parametrize("path", ["missing.txt", "missing.ipynb"])
@pytest.mark.parametrize("content", [False, True])
def test_get_missing_path_returns_not_found(manager, path, content):
    with pytest.raises(HTTPError) as exc:
        manager.get(path, content=content)
    assert exc.value.status_code == 404


def test_get_empty_file_metadata(manager, tmp_path):
    (tmp_path / "empty.txt").touch()

    model = manager.get("empty.txt", content=False)

    assert model["type"] == "file"
    assert model["size"] == 0


def test_directory_listing_skips_entries_deleted_before_stat(manager, tmp_path, monkeypatch):
    (tmp_path / "disappeared.txt").touch()
    (tmp_path / "present.txt").touch()
    entries = manager._fs.ls(manager.root, detail=True)
    (tmp_path / "disappeared.txt").unlink()
    monkeypatch.setattr(manager._fs, "ls", Mock(return_value=entries))

    model = manager.get("")

    assert [entry["name"] for entry in model["content"]] == ["present.txt"]


def _upload_chunk(manager, chunk, content):
    model = {"type": "file", "format": "base64", "chunk": chunk, "content": b64encode(content).decode("ascii")}
    return manager.save(model, "upload.bin")


def test_save_combines_chunks_and_publishes_on_final_chunk(manager, tmp_path):
    target = tmp_path / "upload.bin"
    target.write_bytes(b"previous contents")
    first = b"A" * (1024 * 1024)
    second = b"B" * (1024 * 1024)
    final = b"C" * 512

    assert _upload_chunk(manager, 1, first)["size"] == len(first)
    assert _upload_chunk(manager, 2, second)["size"] == len(first) + len(second)
    assert target.read_bytes() == b"previous contents"

    result = _upload_chunk(manager, -1, final)

    assert target.read_bytes() == first + second + final
    assert result["size"] == len(first) + len(second) + len(final)


def test_save_returns_metadata_for_new_upload_before_final_chunk(manager, tmp_path):
    assert _upload_chunk(manager, 1, b"first")["size"] == 5
    assert not (tmp_path / "upload.bin").exists()

    _upload_chunk(manager, -1, b"last")

    assert (tmp_path / "upload.bin").read_bytes() == b"firstlast"


def test_save_can_retry_final_chunk_after_backend_failure(manager, tmp_path, monkeypatch):
    _upload_chunk(manager, 1, b"first")

    with monkeypatch.context() as m:
        m.setattr(manager._fs, "open", Mock(side_effect=OSError("temporarily unavailable")))
        with pytest.raises(HTTPError) as exc:
            _upload_chunk(manager, -1, b"last")
        assert exc.value.status_code == 500

    _upload_chunk(manager, -1, b"last")

    assert (tmp_path / "upload.bin").read_bytes() == b"firstlast"
