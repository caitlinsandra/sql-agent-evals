"""Temporary SQLite fixtures for the deterministic CI suite.

These databases are small stand-ins for beauty.db and finance.db. They keep
the production schema and enough rows for frozen reference SQL to execute.
They never open or write the real project databases.
"""

import sqlite3
from pathlib import Path


BEAUTY_PRODUCT_COLUMNS = (
    "product_id, product_name, brand_id, brand_name, loves_count, rating, reviews, "
    "size, variation_type, variation_value, variation_desc, ingredients, price_usd, "
    "value_price_usd, sale_price_usd, limited_edition, new, online_only, "
    "out_of_stock, sephora_exclusive, highlights, primary_category, "
    "secondary_category, tertiary_category, child_count, child_max_price, "
    "child_min_price"
)

BEAUTY_REVIEW_COLUMNS = (
    "author_id, rating, is_recommended, helpfulness, total_feedback_count, "
    "total_neg_feedback_count, total_pos_feedback_count, submission_time, "
    "review_text, review_title, skin_tone, eye_color, skin_type, hair_color, "
    "product_id, product_name, brand_name, price_usd"
)

FINANCE_COLUMNS = (
    "step, customer, age, gender, zipcodeOri, merchant, zipMerchant, "
    "category, amount, fraud"
)


def _connect(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def create_beauty_fixture(path):
    """Create a beauty fixture with catalog and review tables."""
    conn = _connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE product_info (
                product_id TEXT,
                product_name TEXT,
                brand_id INTEGER,
                brand_name TEXT,
                loves_count INTEGER,
                rating REAL,
                reviews REAL,
                size TEXT,
                variation_type TEXT,
                variation_value TEXT,
                variation_desc TEXT,
                ingredients TEXT,
                price_usd REAL,
                value_price_usd REAL,
                sale_price_usd REAL,
                limited_edition INTEGER,
                new INTEGER,
                online_only INTEGER,
                out_of_stock INTEGER,
                sephora_exclusive INTEGER,
                highlights TEXT,
                primary_category TEXT,
                secondary_category TEXT,
                tertiary_category TEXT,
                child_count INTEGER,
                child_max_price REAL,
                child_min_price REAL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE reviews (
                author_id TEXT,
                rating INT,
                is_recommended REAL,
                helpfulness REAL,
                total_feedback_count INT,
                total_neg_feedback_count INT,
                total_pos_feedback_count INT,
                submission_time TEXT,
                review_text TEXT,
                review_title TEXT,
                skin_tone TEXT,
                eye_color TEXT,
                skin_type TEXT,
                hair_color TEXT,
                product_id TEXT,
                product_name TEXT,
                brand_name TEXT,
                price_usd REAL
            )
            """
        )

        products = []
        brands = [
            ("BrandA", 200.0),
            ("BrandB", 180.0),
            ("BrandC", 160.0),
            ("BrandD", 140.0),
            ("BrandE", 120.0),
        ]
        secondary = ("Cleansers", "Treatments", "Moisturizers")
        product_index = 0
        for brand_id, (brand_name, base_price) in enumerate(brands, start=1):
            for offset in range(20):
                product_index += 1
                product_id = f"P{product_index:04d}"
                price = base_price - offset
                sale = price - 10 if offset < 5 else price
                products.append(
                    (
                        product_id,
                        f"{brand_name} Product {offset + 1}",
                        brand_id,
                        brand_name,
                        10 + offset,
                        4.2,
                        100.0,
                        "1 oz",
                        "Size",
                        "Standard",
                        "Standard size",
                        "water",
                        price,
                        price,
                        sale,
                        0,
                        0,
                        1 if offset % 2 == 0 else 0,
                        1 if offset % 3 == 0 else 0,
                        0,
                        "hydrating",
                        "Skincare",
                        secondary[offset % 3],
                        "Face",
                        0,
                        price,
                        price,
                    )
                )

        other_categories = (
            "Bath & Body",
            "Fragrance",
            "Gifts",
            "Hair",
            "Makeup",
            "Men",
            "Mini Size",
            "Tools & Brushes",
        )
        for index, category in enumerate(other_categories, start=1):
            products.append(
                (
                    f"PX{index:03d}",
                    f"{category} Item",
                    99,
                    f"{category} Brand",
                    5,
                    4.0,
                    10.0,
                    "1 ct",
                    "Size",
                    "Standard",
                    "Standard size",
                    "n/a",
                    20.0 + index,
                    20.0 + index,
                    20.0 + index,
                    0,
                    0,
                    0,
                    0,
                    0,
                    None,
                    category,
                    category,
                    category,
                    0,
                    20.0 + index,
                    20.0 + index,
                )
            )

        conn.executemany(
            f"INSERT INTO product_info ({BEAUTY_PRODUCT_COLUMNS}) VALUES ({','.join('?' * 27)})",
            products,
        )

        reviews = []
        review_id = 0
        skincare_products = products[:100]
        skin_types = ("combination", "dry", "normal", "oily")
        for product_offset, product in enumerate(skincare_products):
            product_id, product_name, brand_name, price = (
                product[0],
                product[1],
                product[3],
                product[12],
            )
            # A few products need 100+ reviews and 50+ dry/oily ratings so
            # frozen reference SQL HAVING clauses still return rows.
            review_count = 120 if product_offset < 8 else 40
            for offset in range(review_count):
                review_id += 1
                rating = 1 if offset < 8 else (5 if offset < 60 else 4)
                if product_offset < 8:
                    skin_type = "dry" if offset < 60 else "oily"
                else:
                    skin_type = skin_types[offset % 4]
                reviews.append(
                    (
                        f"A{review_id:05d}",
                        rating,
                        1.0 if rating >= 4 else 0.0,
                        0.5,
                        3,
                        1,
                        10 + (offset % 7),
                        "2024-01-01",
                        "review text",
                        "review title",
                        "light",
                        "brown",
                        skin_type,
                        "brown",
                        product_id,
                        product_name,
                        brand_name,
                        price,
                    )
                )

        conn.executemany(
            f"INSERT INTO reviews ({BEAUTY_REVIEW_COLUMNS}) VALUES ({','.join('?' * 18)})",
            reviews,
        )
        conn.commit()
    finally:
        conn.close()
    return path


def create_finance_fixture(path):
    """Create a finance fixture with the transactions table."""
    conn = _connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE transactions (
                step INTEGER,
                customer TEXT,
                age TEXT,
                gender TEXT,
                zipcodeOri TEXT,
                merchant TEXT,
                zipMerchant TEXT,
                category TEXT,
                amount REAL,
                fraud INTEGER
            )
            """
        )
        rows = []
        merchants = [f"'M{index:03d}'" for index in range(1, 8)]
        categories = [
            "'es_travel'",
            "'es_health'",
            "'es_home'",
            "'es_sportsandtoys'",
            "'es_leisure'",
        ]
        ages = ["'0'", "'1'", "'2'", "'3'"]
        genders = ["'E'", "'F'", "'M'", "'U'"]

        # 1,200 clean transactions for one merchant so HAVING thresholds can pass.
        for index in range(1200):
            rows.append(
                (
                    index % 12,
                    f"'C{index % 12:03d}'",
                    ages[index % 4],
                    genders[index % 4],
                    "'10001'",
                    "'M000'",
                    "'10001'",
                    categories[index % 5],
                    20.0 + (index % 30),
                    0,
                )
            )

        # Keep several merchant/category pairs above 100 rows so Q17 can rank.
        for merchant_index, merchant in enumerate(merchants[:5]):
            category = categories[merchant_index]
            for offset in range(120):
                fraud = 1 if offset < (20 + merchant_index * 8) else 0
                rows.append(
                    (
                        merchant_index + 1,
                        f"'C{merchant_index + 40:03d}'",
                        "'1'",
                        genders[merchant_index % 4],
                        "'10001'",
                        merchant,
                        "'10001'",
                        category,
                        80.0 + merchant_index,
                        fraud,
                    )
                )

        for index in range(1400):
            fraud = 1 if index % 17 == 0 else 0
            amount = 550.0 if fraud else (150.0 if index % 5 == 0 else 35.0)
            rows.append(
                (
                    (index % 10) + 1,
                    f"'C{(index % 20) + 20:03d}'",
                    "'0'" if index < 1100 else ages[index % 4],
                    genders[index % 4],
                    "'10001'",
                    merchants[index % 7],
                    "'10001'",
                    categories[index % 5],
                    amount,
                    fraud,
                )
            )

        conn.executemany(
            f"INSERT INTO transactions ({FINANCE_COLUMNS}) VALUES ({','.join('?' * 10)})",
            rows,
        )
        conn.commit()
    finally:
        conn.close()
    return path


def create_pair(directory):
    """Create beauty and finance fixtures in one directory."""
    directory = Path(directory)
    beauty_path = str(directory / "beauty.db")
    finance_path = str(directory / "finance.db")
    create_beauty_fixture(beauty_path)
    create_finance_fixture(finance_path)
    return beauty_path, finance_path
