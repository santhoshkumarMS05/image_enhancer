"""
Wipe all enhancement history: every row in the `images` table plus every file
in backend/uploads/ and backend/enhanced/ (thumbnails included).
User accounts are kept.

Usage (from backend/):
    python scripts/reset_history.py --yes
"""
import os
import shutil
import sys

import psycopg2
from dotenv import load_dotenv

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BACKEND, ".env"))

if "--yes" not in sys.argv:
    sys.exit("This deletes ALL enhancement history (database rows + image files). "
             "Run again with --yes to confirm.")

conn = psycopg2.connect(
    dbname=os.getenv("DB_NAME", "image_enhancer"),
    user=os.getenv("DB_USER", "postgres"),
    password=os.getenv("DB_PASSWORD", ""),
    host=os.getenv("DB_HOST", "localhost"),
    port=os.getenv("DB_PORT", "5432"),
)
cur = conn.cursor()
cur.execute("SELECT COUNT(*) FROM images;")
n = cur.fetchone()[0]
cur.execute("TRUNCATE TABLE images RESTART IDENTITY;")
conn.commit()
cur.close()
conn.close()
print(f"[DB] deleted {n} image records (user accounts kept)")

for folder in ("uploads", "enhanced"):
    path = os.path.join(BACKEND, folder)
    removed = 0
    if os.path.isdir(path):
        for name in os.listdir(path):
            p = os.path.join(path, name)
            if os.path.isdir(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
            removed += 1
    os.makedirs(path, exist_ok=True)
    print(f"[FILES] cleared {removed} items from {folder}/")
print("Done. History is empty.")
