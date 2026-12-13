#!/bin/bash
# Check an encrypted database in memory. Never overwrite a live database.
set -euo pipefail
file=$(realpath "${1:?supply a database .cms file}")
cd "$HOME/.config/celestial-backups"
openssl cms -decrypt -binary -inform DER -inkey recovery.key -recip recipient.crt -in "$file" | python3 -c '
import sqlite3, sys
db = sqlite3.connect(":memory:")
db.deserialize(sys.stdin.buffer.read())
if db.execute("pragma integrity_check").fetchall() != [("ok",)] or db.execute("pragma foreign_key_check").fetchone():
    sys.exit("Backup restore verification failed")
for table in ("tarot_card", "auth_user", "tarot_reading", "tarot_readingcard"):
    print(table, db.execute("select count(*) from " + table).fetchone()[0])
print("SQLite restore verified")
'
