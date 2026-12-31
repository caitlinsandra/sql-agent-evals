import os
import sqlite3

import pandas as pd

PRODUCT_FILE = "product_info.csv"

# File order matches the existing beauty.db reviews table.
REVIEW_FILES = (
    "reviews_0-250.csv",
    "reviews_1250-end.csv",
    "reviews_750-1250.csv",
    "reviews_250-500.csv",
    "reviews_500-750.csv",
)

REVIEW_COLUMNS = (
    "author_id, rating, is_recommended, helpfulness, total_feedback_count, "
    "total_neg_feedback_count, total_pos_feedback_count, submission_time, "
    "review_text, review_title, skin_tone, eye_color, skin_type, hair_color, "
    "product_id, product_name, brand_name, price_usd"
)


def _staging_table(path):
    return os.path.splitext(os.path.basename(path))[0].lower().replace("-", "_")


missing = [path for path in (PRODUCT_FILE, *REVIEW_FILES) if not os.path.exists(path)]
if missing:
    raise FileNotFoundError(
        "Missing Sephora source files: " + ", ".join(missing)
    )

conn = sqlite3.connect("beauty.db")

product_df = pd.read_csv(PRODUCT_FILE, low_memory=False)
product_df.to_sql(
    "product_info",
    conn,
    if_exists="replace",
    index=False
)
print(f"Imported {len(product_df):,} products")

staging_tables = []
for path in REVIEW_FILES:
    name = _staging_table(path)
    df = pd.read_csv(path, low_memory=False)
    df.to_sql(name, conn, if_exists="replace", index=False)
    staging_tables.append(name)
    print(f"{name}: {len(df):,} rows")

union = " UNION ALL ".join(
    f"SELECT {REVIEW_COLUMNS} FROM {table}" for table in staging_tables
)

cur = conn.cursor()
cur.execute("DROP TABLE IF EXISTS reviews")
cur.execute(f"CREATE TABLE reviews AS {union}")
for table in staging_tables:
    cur.execute(f"DROP TABLE {table}")

cur.execute("DROP INDEX IF EXISTS idx_reviews_product")
cur.execute("DROP INDEX IF EXISTS idx_products_id")
cur.execute("CREATE INDEX idx_reviews_product ON reviews(product_id)")
cur.execute("CREATE INDEX idx_products_id ON product_info(product_id)")
conn.commit()

review_count = cur.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
print(f"Imported {review_count:,} reviews")
print(product_df.head())
print(product_df.dtypes)

conn.close()
