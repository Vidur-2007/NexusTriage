# Backup, restore and retention

The server keeps everything in one SQLite file: by default `FULL_CODE/backend/nexus.db`, or `NEXUS_DB_PATH` if that is set. It runs in WAL mode, so a `nexus.db-wal` file sits next to it while the server runs. Settings are in `backend/config/features/system.yaml`.

## Backups

Backups use SQLite's online backup API (`sqlite3.Connection.backup`). That makes a consistent copy while the server keeps running and writing, including whatever is still only in the WAL. Copying `nexus.db` with `cp` while the server runs can give you a torn copy.

- **Automatic:** a startup task writes `backend/backups/nexus-<date>-<time>.db` every `backup_every_min` minutes (60 by default; set it to 0 to turn it off). Only the newest `keep_backups` files (24 by default) are kept.
- **Manual:** use **Back up now** on the System page, or call `POST /api/system/backup` with `{"role": "admin"}`. Each backup is written to the audit log as `system_backup` and recorded as a system event. Once a sign-in pack (F18) is installed, only `admin` may take a backup.
- **Git:** `backend/backups/` is gitignored. Never commit a backup: it holds patient records.
- **Check:** `/api/system` and the System page show the last backup (file, size, time), the database and WAL sizes, free disk, and the result of `PRAGMA integrity_check`, which runs at every start.

## Restore (manual)

1. **Stop the server:** press Ctrl+C in the `python -m nexus serve` terminal. A clean stop is recorded as a `stop` event.
2. **Keep the current file:** move it aside, for example `mv nexus.db nexus.db.before-restore`. Remove `nexus.db-wal` and `nexus.db-shm` if they are present. They belong to the old file and must not be replayed onto the restored one.
3. **Copy the backup into place:** `cp backups/nexus-20261218-120000-000000.db nexus.db`, using whichever backup you chose.
4. **Optional integrity check:** `sqlite3 nexus.db "PRAGMA integrity_check"` should print `ok`.
5. **Start the server:** `python -m nexus serve`. The startup integrity check runs again, and the System page lists the restart under downtime.
6. **Verify the audit log:** open the Audit page. The chain check must say valid. Entries made after the backup was taken are not in the restored file; that is expected, and the copy you set aside in step 2 still has them.

## Retention: `tools/purge.py`

```
cd FULL_CODE/backend
python tools/purge.py --older-than-days 90 --dry-run   # counts only
python tools/purge.py --older-than-days 90 --backup    # back up first, then delete
```

- **Deleted:** rows older than the cutoff in `queue_items`, `actions`, `triage_history`, `intake_records`, `alerts`, `tokens` and `feature_records`. That includes kiosk drafts, incidents, scenarios and system events.
- **Never deleted:** `audit_log`. The audit log is append-only and hash-chained, and each entry's hash covers the entry before it. Removing old entries would break the chain for every later entry, and the Audit page's check would then fail. Removing them would also defeat the point of the log, which is to show what was done and by whom.
- **Recorded:** the purge itself is appended as an audit entry (`purge`, role `system`) listing how many rows it removed from each table.
- **When to run it:** with the server stopped and after a backup. It is safe while the server runs, because writes are serialised, but a live queue may lose patients older than the cutoff.
