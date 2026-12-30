# Database schema (beauty.db)

## product_info (8,494 rows)
product_id, product_name, brand_id, brand_name, loves_count, rating, reviews,
size, variation_type, variation_value, variation_desc, ingredients, price_usd,
value_price_usd, sale_price_usd, limited_edition, new, online_only,
out_of_stock, sephora_exclusive, highlights, primary_category,
secondary_category, tertiary_category, child_count, child_max_price,
child_min_price

## reviews (~1.09M rows, merged from 5 files)
author_id, rating, is_recommended, helpfulness, total_feedback_count,
total_neg_feedback_count, total_pos_feedback_count, submission_time,
review_text, review_title, skin_tone, eye_color, skin_type, hair_color,
product_id, product_name, brand_name, price_usd

Join key: product_id


## Dataset limitations
- Customer reviews are available exclusively for Skincare products.
- Some mini and full-size product variants share identical customer reviews.
- Products are treated as distinct catalog entries based on product_id.
- Review counts represent recorded review rows and may include shared reviews across product variants.
- Catalog product ratings and average individual customer review ratings are different metrics.
