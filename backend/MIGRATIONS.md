# Database migrations (RoomMate)

Strategy: **additive only**. `init_db()` runs SQLAlchemy
`create_all(checkfirst)` plus check-first index creation at startup.
No table/column is dropped or altered in place, so production TiDB
data survives redeploys. Alembic was considered and deferred: for this
single-service app the additive approach is safer than introducing a
migration chain mid-flight; adopt Alembic before the first destructive
schema change.

## Added 2026-12-26 (audit upgrade)
New tables (created automatically on backend start):
- `monthly_member_snapshots` — frozen per-member expected contribution
  per month (historical accuracy).
- `shopping_items` — grocery shopping list.
- `notification_reads` — per-user notification read state.

New indexes (created check-first; safe if already present):
- `ix_contrib_room_date` on contributions(room_id, date)
- `ix_expense_room_date` on expenses(room_id, date)
- `ix_snapshot_room_month`, `ix_shopping_room_status`

Manual equivalent (MySQL/TiDB), only if startup creation is disabled:
```sql
CREATE INDEX ix_contrib_room_date ON contributions (room_id, date);
CREATE INDEX ix_expense_room_date ON expenses (room_id, date);
```
(New tables are easier left to `create_all`.)

## Backup recommendation
TiDB Cloud Starter: enable/verify automated backups in the console and
periodically export with `mysqldump` (or TiDB `dumpling`) to private
storage. Test a restore into a scratch database before relying on it.
Never commit dumps or connection strings to GitHub.
