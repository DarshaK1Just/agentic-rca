from pathlib import Path

from rca.uploads import SessionUploads


def test_uploads_are_private_to_each_session_and_do_not_touch_shared_data(tmp_path):
    first = SessionUploads()
    second = SessionUploads()
    try:
        path, added = first.save("../../incident.log", b"private incident\n")
        assert added
        assert Path(path).read_bytes() == b"private incident\n"
        assert first.paths() == [path]
        assert second.paths() == []
        assert Path(path).parent != Path(second.directory)
        assert not (tmp_path / "incident.log").exists()
    finally:
        first.close()
        second.close()
    assert not Path(path).exists()


def test_same_name_different_content_does_not_overwrite_and_duplicates_are_idempotent():
    uploads = SessionUploads()
    try:
        first, _ = uploads.save("incident.log", b"first")
        second, added = uploads.save("incident.log", b"second")
        repeat, repeated = uploads.save("incident.log", b"first")
        assert added and not repeated
        assert first != second and first == repeat
        assert Path(first).read_bytes() == b"first"
        assert Path(second).read_bytes() == b"second"
    finally:
        uploads.close()
