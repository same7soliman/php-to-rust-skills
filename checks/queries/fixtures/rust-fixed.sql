SET NAMES utf8mb4
SELECT * FROM accounts WHERE id = 8 LIMIT 1
SELECT * FROM shelves WHERE account_id = 8 AND id = 5 AND shelves.deleted_at IS NULL LIMIT 1
SELECT * FROM items WHERE shelf_id IN (5) AND deleted_at IS NULL
SELECT *\nFROM labels\nWHERE item_id IN (31, 32)
BEGIN
SELECT * FROM stock WHERE shelf_id = 5 AND sku = 'it''s B-2' LIMIT 1 FOR UPDATE
SELECT * FROM stock WHERE shelf_id = 6 AND sku = 'it\\'s B-2' LIMIT 1 FOR UPDATE
UPDATE stock SET quantity = 1, updated_at = '2026-02-01 10:00:00' WHERE id = 40
UPDATE stock SET quantity = 3, updated_at = '2026-02-01 10:00:00' WHERE id = 41
INSERT INTO stock_moves (from_shelf, to_shelf, sku, quantity, created_at) VALUES (5, 6, 'B-2', 2, '2026-02-01 10:00:00')
COMMIT
