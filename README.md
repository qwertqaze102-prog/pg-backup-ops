# pg-backup-ops

[![ci](https://github.com/qwertqaze102-prog/pg-backup-ops/actions/workflows/ci.yml/badge.svg)](https://github.com/qwertqaze102-prog/pg-backup-ops/actions/workflows/ci.yml)

Small Python wrapper around `pg_dump` for backups that actually get checked: gzip compression, `.sha256` sidecars, integrity verification, and count-based rotation with JSON logs. No third-party Python dependencies.

![pg-backup-ops flow](assets/backup-flow.svg)

## Commands

Run a backup and keep the newest 14 archives:

```bash
export PGPASSWORD=secret
python3 pgbackup.py backup --host db.internal --user postgres --db appdb --out /backups --keep 14
```

Verify checksums and gzip integrity across all archives in a directory:

```bash
python3 pgbackup.py verify --dir /backups
```

Test without a live database:

```bash
python3 pgbackup.py backup --db appdb --out /tmp/pg-test --dry-run
python3 pgbackup.py verify --dir /tmp/pg-test
```

## Docker Compose

```bash
docker compose up --build
```

## Container images & signature verification

Release builds publish multi-arch images (`linux/amd64`, `linux/arm64`) to `ghcr.io/qwertqaze102-prog/pg-backup-ops` signed with keyless Sigstore `cosign`:

```bash
cosign verify ghcr.io/qwertqaze102-prog/pg-backup-ops:v1.0.0 \
  --certificate-identity-regexp='^https://github\.com/qwertqaze102-prog/pg-backup-ops/' \
  --certificate-oidc-issuer='https://token.actions.githubusercontent.com'
```

## Tests

```bash
python3 -m pytest -q
```

## License

MIT
