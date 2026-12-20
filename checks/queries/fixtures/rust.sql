SET time_zone = '+00:00'
SELECT id, name FROM accounts WHERE id = 7
SELECT id, account_id, code FROM shelves WHERE account_id = 7 AND id = 3
SELECT id, shelf_id, sku FROM items WHERE shelf_id = 3 AND deleted_at IS NULL
SELECT item_id, text FROM labels WHERE item_id = 21
SELECT item_id, text FROM labels WHERE item_id = 22
SELECT item_id, text FROM labels WHERE item_id = 23
BEGIN
UPDATE stock SET quantity = quantity - 2, updated_at = NOW() WHERE shelf_id = 3 AND sku = 'A-1'
UPDATE stock SET quantity = quantity + 2, updated_at = NOW() WHERE shelf_id = 4 AND sku = 'A-1'
INSERT INTO stock_moves (from_shelf, to_shelf, sku, quantity, created_at) VALUES (3, 4, 'A-1', 2, NOW())
COMMIT
