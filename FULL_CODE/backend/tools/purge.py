"""Delete queue and feature records older than N days; never audit rows (see docs/backup-restore.md).

Run from FULL_CODE/backend, ideally with the server stopped and after a backup:
    python tools/purge.py --older-than-days 90 --dry-run
    python tools/purge.py --older-than-days 90 --backup
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from nexus.config import get_settings
from nexus.db import open_database
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.retention import purge
from nexus.features.l3.system import backup, resolve

log = logging.getLogger("purge")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--older-than-days", type=int, required=True)
    p.add_argument("--db", type=Path, default=None, help="default: NEXUS_DB_PATH or backend/nexus.db")
    p.add_argument("--dry-run", action="store_true", help="count only, delete nothing")
    p.add_argument("--backup", action="store_true", help="take an online backup into backups/ first")
    args = p.parse_args()
    if args.older_than_days < 1:
        p.error("--older-than-days must be at least 1")
    cfg = get_settings()
    db = open_database(args.db or cfg.resolved_db_path)
    try:
        if args.backup and not args.dry_run:
            scfg = feature_cfg(cfg, "system")
            info = backup(
                db, resolve(str(scfg.get("backups_dir", "backups"))), int(scfg.get("keep_backups", 24))
            )
            log.info("backup %s (%d bytes)", info.path, info.size_bytes)
        counts = purge(db, args.older_than_days, dry_run=args.dry_run, config_hash=cfg.config_hash)
    finally:
        db.dispose()
    verb = "would delete" if args.dry_run else "deleted"
    for table, n in counts.items():
        log.info("%s %6d  %s", verb, n, table)
    log.info(
        "audit_log: kept (append-only hash chain)%s",
        "" if args.dry_run else "; purge recorded as an audit entry",
    )


if __name__ == "__main__":
    main()
