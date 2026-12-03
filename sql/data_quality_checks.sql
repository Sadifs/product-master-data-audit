-- Product master data quality checks in SQL (DuckDB).
-- Re-implements the core rules independently of the Python code so the two can be compared
-- (scripts/sql_crosscheck.py). Run from the repo root after downloading data/raw/.

-- One row per product, with the fields the rules use
CREATE OR REPLACE TABLE items AS
SELECT
    trim(code)                                   AS code,
    product_name,
    trim(split_part(coalesce(brands_en, ''), ',', 1)) AS brand,
    main_category_en,
    quantity,
    creator
FROM read_csv('data/raw/opf_products.csv.gz', delim = '\t', quote = '', all_varchar = true, sample_size = -1);

-- R1-R2: barcode format and GS1 check digit.
-- Check digit: from the digit just left of the check digit, weights alternate 3, 1, 3...,
-- the check digit brings the weighted sum up to the next multiple of 10.
CREATE OR REPLACE TABLE gtin AS
SELECT
    code,
    CASE
        WHEN code IS NULL OR code = ''                    THEN 'MISSING'
        WHEN NOT regexp_full_match(code, '[0-9]+')        THEN 'NON_NUMERIC'
        WHEN length(code) NOT IN (8, 12, 13, 14)          THEN 'INVALID_LENGTH'
        WHEN CAST(right(code, 1) AS INTEGER) <> (10 - list_sum(list_transform(
                 range(1, length(code)),
                 lambda i: CAST(substr(code, length(code) - i, 1) AS INTEGER) * CASE WHEN i % 2 = 1 THEN 3 ELSE 1 END
             )) % 10) % 10                                 THEN 'INVALID_CHECK_DIGIT'
        ELSE 'VALID_FORMAT'
    END AS gtin_status
FROM items;

-- R5: required attributes (blank = missing or whitespace only)
CREATE OR REPLACE TABLE checks AS
SELECT
    i.code,
    i.creator,
    g.gtin_status,
    (i.product_name IS NULL OR trim(i.product_name) = '')         AS missing_name,
    (i.brand = '')                                                 AS missing_brand,
    (i.main_category_en IS NULL OR trim(i.main_category_en) = '') AS missing_category,
    (i.quantity IS NULL OR trim(i.quantity) = '')                 AS missing_quantity
FROM items i JOIN gtin g USING (code);

-- A record is blocked if its barcode is unusable or it has no product name
CREATE OR REPLACE VIEW blocked AS
SELECT * FROM checks
WHERE missing_name OR gtin_status IN ('MISSING', 'NON_NUMERIC', 'INVALID_LENGTH', 'INVALID_CHECK_DIGIT');

-- Scorecard
SELECT 'items'                AS metric, count(*)                                       AS records FROM checks
UNION ALL SELECT 'MISSING_PRODUCT_NAME', count(*) FILTER (WHERE missing_name)          FROM checks
UNION ALL SELECT 'MISSING_BRAND',        count(*) FILTER (WHERE missing_brand)         FROM checks
UNION ALL SELECT 'MISSING_CATEGORY',     count(*) FILTER (WHERE missing_category)      FROM checks
UNION ALL SELECT 'MISSING_QUANTITY',     count(*) FILTER (WHERE missing_quantity)      FROM checks
UNION ALL SELECT 'INVALID_LENGTH',       count(*) FILTER (WHERE gtin_status = 'INVALID_LENGTH')      FROM checks
UNION ALL SELECT 'INVALID_CHECK_DIGIT',  count(*) FILTER (WHERE gtin_status = 'INVALID_CHECK_DIGIT') FROM checks
UNION ALL SELECT 'blocked',              count(*)                                       FROM blocked;

-- Root cause: which sources create the most blocked records.
-- Organization, import, and app accounts are named, individual volunteers are not.
SELECT CASE WHEN creator LIKE 'org-%' OR creator LIKE '%app'
              OR creator IN ('openfoodfacts-contributors', 'kiliweb', 'foodless', 'xpiry', 'product-scan-com')
            THEN creator ELSE 'Individual contributor' END AS source,
       count(*) AS blocked_records,
       round(100.0 * count(*) / (SELECT count(*) FROM blocked), 1) AS pct_of_blocked
FROM blocked
GROUP BY creator
ORDER BY blocked_records DESC
LIMIT 5;
