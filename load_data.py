import glob
import os
import sqlite3

import pandas as pd

conn = sqlite3.connect("beauty.db")

for path in glob.glob("*.csv"):
    name = os.path.splitext(os.path.basename(path))[0].lower().replace("-", "_")
    df = pd.read_csv(path, low_memory=False)
    df.to_sql(name, conn, if_exists="replace", index=False)
    print(f"{name}: {len(df)} rows, columns: {list(df.columns)}")

conn.close()

import sqlite3

conn = sqlite3.connect("beauty.db")
cur = conn.cursor()

tables = [r[0] for r in cur.execute(
    "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'reviews_%'"
)]

cols = ("author_id, rating, is_recommended, helpfulness, total_feedback_count, "
        "total_neg_feedback_count, total_pos_feedback_count, submission_time, "
        "review_text, review_title, skin_tone, eye_color, skin_type, hair_color, "
        "product_id, product_name, brand_name, price_usd")

union = " UNION ALL ".join(f"SELECT {cols} FROM {t}" for t in tables)

cur.execute("DROP TABLE IF EXISTS reviews")
cur.execute(f"CREATE TABLE reviews AS {union}")
for t in tables:
    cur.execute(f"DROP TABLE {t}")

cur.execute("CREATE INDEX idx_reviews_product ON reviews(product_id)")
cur.execute("CREATE INDEX idx_products_id ON product_info(product_id)")
conn.commit()

print("reviews rows:", cur.execute("SELECT COUNT(*) FROM reviews").fetchone()[0])
conn.close()