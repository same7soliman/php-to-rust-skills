select * from `accounts` where `id` = 7 limit 1
select * from `shelves` where `account_id` = 7 and `id` = 3 and `shelves`.`deleted_at` is null limit 1
select * from `items` where `items`.`shelf_id` in (3) and `items`.`deleted_at` is null
select * from `labels` where `labels`.`item_id` in (21, 22, 23)
start transaction
select * from `stock` where `shelf_id` = 3 and `sku` = 'A-1' limit 1 for update
select * from `stock` where `shelf_id` = 4 and `sku` = 'A-1' limit 1 for update
update `stock` set `quantity` = 5, `stock`.`updated_at` = '2026-01-15 07:00:00' where `id` = 11
update `stock` set `quantity` = 9, `stock`.`updated_at` = '2026-01-15 07:00:00' where `id` = 12
insert into `stock_moves` (`from_shelf`, `to_shelf`, `sku`, `quantity`, `created_at`) values (3, 4, 'A-1', 2, '2026-01-15 07:00:00')
commit
