import sqlite3
from pathlib import Path

db = Path("instance") / "stocksmart.db"
conn = sqlite3.connect(db)

columns = [row[1] for row in conn.execute("PRAGMA table_info(product)")]
if "barcode" in columns:
    print("barcode column already exists")
else:
    conn.execute("ALTER TABLE product ADD COLUMN barcode VARCHAR(50)")
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_product_barcode "
        "ON product (barcode)"
    )
    conn.commit()
    print("barcode column added")

conn.close()