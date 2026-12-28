#!/usr/bin/env python3
"""PostgreSQL backup, checksum manifest, retention, and verify CLI.

Subcommands:
  backup  — runs pg_dump (gzipped) + writes .sha256 sidecar + rotates old files
  verify  — validates gzip integrity and SHA-256 checksums across a backup dir
  rotate  — applies retention count policy to *.sql.gz + sidecars
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import pathlib
import subprocess
import sys


def sha256_file(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_checksum(archive: pathlib.Path) -> pathlib.Path:
    digest = sha256_file(archive)
    sidecar = archive.with_suffix(archive.suffix + ".sha256")
    sidecar.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return sidecar


def verify_archive(archive: pathlib.Path) -> tuple[bool, str]:
    sidecar = archive.with_suffix(archive.suffix + ".sha256")
    if not sidecar.is_file():
        return False, f"missing checksum sidecar: {sidecar.name}"
    expected = sidecar.read_text(encoding="utf-8").strip().split()[0]
    actual = sha256_file(archive)
    if expected != actual:
        return False, f"checksum mismatch for {archive.name}: expected {expected[:12]}, got {actual[:12]}"
    try:
        with gzip.open(archive, "rb") as gz:
            while gz.read(65536):
                pass
    except OSError as exc:
        return False, f"gzip corrupt for {archive.name}: {exc}"
    return True, f"ok {archive.name} ({actual[:12]})"


def rotate_backups(backup_dir: pathlib.Path, keep: int) -> list[pathlib.Path]:
    archives = sorted(backup_dir.glob("*.sql.gz"), key=lambda p: p.name, reverse=True)
    removed: list[pathlib.Path] = []
    for old in archives[keep:]:
        old.unlink(missing_ok=True)
        old.with_suffix(old.suffix + ".sha256").unlink(missing_ok=True)
        removed.append(old)
    return removed


def run_backup(args: argparse.Namespace) -> int:
    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = out_dir / f"{args.db}-{stamp}.sql.gz"

    if args.dry_run:
        payload = f"-- dry-run dump for {args.db} at {stamp}\nSELECT 1;\n".encode("utf-8")
        with gzip.open(archive, "wb") as gz:
            gz.write(payload)
    else:
        cmd = ["pg_dump", "-h", args.host, "-p", str(args.port), "-U", args.user, "-d", args.db]
        proc = subprocess.run(cmd, check=True, stdout=subprocess.PIPE)
        with gzip.open(archive, "wb") as gz:
            gz.write(proc.stdout)

    sidecar = write_checksum(archive)
    removed = rotate_backups(out_dir, args.keep) if args.keep > 0 else []
    print(json.dumps({
        "event": "backup_complete",
        "archive": str(archive),
        "checksum": sidecar.read_text(encoding="utf-8").split()[0],
        "rotated": [p.name for p in removed],
        "dry_run": args.dry_run,
    }))
    return 0


def run_verify(args: argparse.Namespace) -> int:
    backup_dir = pathlib.Path(args.dir)
    archives = sorted(backup_dir.glob("*.sql.gz"))
    if not archives:
        print(f"No .sql.gz backups found in {backup_dir}", file=sys.stderr)
        return 1
    failed = 0
    for arc in archives:
        ok, msg = verify_archive(arc)
        print(("PASS" if ok else "FAIL") + ": " + msg)
        if not ok:
            failed += 1
    return 1 if failed else 0


def run_rotate(args: argparse.Namespace) -> int:
    removed = rotate_backups(pathlib.Path(args.dir), args.keep)
    print(json.dumps({"event": "rotate_complete", "kept": args.keep, "removed": [p.name for p in removed]}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="PostgreSQL backup, checksum, and rotation tool")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("backup")
    b.add_argument("--host", default="127.0.0.1")
    b.add_argument("--port", type=int, default=5432)
    b.add_argument("--user", default="postgres")
    b.add_argument("--db", required=True)
    b.add_argument("--out", default="./backups")
    b.add_argument("--keep", type=int, default=14)
    b.add_argument("--dry-run", action="store_true")
    b.set_defaults(func=run_backup)

    v = sub.add_parser("verify")
    v.add_argument("--dir", required=True)
    v.set_defaults(func=run_verify)

    r = sub.add_parser("rotate")
    r.add_argument("--dir", required=True)
    r.add_argument("--keep", type=int, default=14)
    r.set_defaults(func=run_rotate)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
