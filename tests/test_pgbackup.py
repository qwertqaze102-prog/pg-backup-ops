import gzip
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import pgbackup  # noqa: E402


def _make_dump(directory: pathlib.Path, name: str, content: bytes = b"SELECT 1;\n") -> pathlib.Path:
    arc = directory / name
    with gzip.open(arc, "wb") as gz:
        gz.write(content)
    pgbackup.write_checksum(arc)
    return arc


def test_dry_run_backup_and_verify(tmp_path):
    assert pgbackup.main(["backup", "--db", "appdb", "--out", str(tmp_path), "--keep", "5", "--dry-run"]) == 0
    assert pgbackup.main(["verify", "--dir", str(tmp_path)]) == 0


def test_verify_detects_corruption(tmp_path):
    arc = _make_dump(tmp_path, "appdb-20261201T000000Z.sql.gz")
    arc.write_bytes(arc.read_bytes() + b"tampered")
    ok, msg = pgbackup.verify_archive(arc)
    assert not ok
    assert "mismatch" in msg


def test_rotation_keeps_newest(tmp_path):
    for day in range(1, 6):
        _make_dump(tmp_path, f"appdb-2026120{day}T000000Z.sql.gz")
    removed = pgbackup.rotate_backups(tmp_path, keep=2)
    assert len(removed) == 3
    remaining = sorted(p.name for p in tmp_path.glob("*.sql.gz"))
    assert remaining == ["appdb-20261204T000000Z.sql.gz", "appdb-20261205T000000Z.sql.gz"]
    assert len(list(tmp_path.glob("*.sha256"))) == 2


def test_verify_detects_missing_sidecar_and_empty_dir(tmp_path):
    assert pgbackup.main(["verify", "--dir", str(tmp_path)]) == 1
    arc = tmp_path / "orphan-20261201T000000Z.sql.gz"
    with gzip.open(arc, "wb") as gz:
        gz.write(b"SELECT 1;\n")
    ok, msg = pgbackup.verify_archive(arc)
    assert not ok
    assert "missing checksum sidecar" in msg


def test_verify_detects_corrupt_gzip_with_valid_checksum(tmp_path):
    arc = tmp_path / "badgz-20261201T000000Z.sql.gz"
    arc.write_bytes(b"not-a-gzip-stream")
    pgbackup.write_checksum(arc)
    ok, msg = pgbackup.verify_archive(arc)
    assert not ok
    assert "gzip corrupt" in msg


def test_rotate_cli_subcommand(tmp_path):
    for day in range(1, 4):
        _make_dump(tmp_path, f"appdb-2026120{day}T000000Z.sql.gz")
    assert pgbackup.main(["rotate", "--dir", str(tmp_path), "--keep", "1"]) == 0
    assert len(list(tmp_path.glob("*.sql.gz"))) == 1
