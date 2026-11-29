-- Stage 16 Migration: Enterprise Query Performance Index Optimization

-- 1. Sales & Revenue Indexes
CREATE INDEX IF NOT EXISTS idx_sales_date ON sales (date);
CREATE INDEX IF NOT EXISTS idx_sales_product_date ON sales (product_id, date);
CREATE INDEX IF NOT EXISTS idx_sales_customer_id ON sales (customer_id);

-- 2. Daily Inventory & Stockout Indexes
CREATE INDEX IF NOT EXISTS idx_inventory_product_date ON inventory (product_id, date);
CREATE INDEX IF NOT EXISTS idx_inventory_date_stockout ON inventory (date, stockout_flag);
CREATE INDEX IF NOT EXISTS idx_inventory_closing_stock ON inventory (closing_stock);

-- 3. Purchase Orders & Supplier Reliability Indexes
CREATE INDEX IF NOT EXISTS idx_purchase_orders_supplier_date ON purchase_orders (supplier_id, order_date);
CREATE INDEX IF NOT EXISTS idx_purchase_orders_status ON purchase_orders (status);

-- 4. POS Transaction & Movement Reconciliation Indexes
CREATE INDEX IF NOT EXISTS idx_pos_tx_type_status ON pos_transactions (transaction_type, status);
CREATE INDEX IF NOT EXISTS idx_inv_movements_type_ref ON inventory_movements (movement_type, movement_reference_type);
CREATE INDEX IF NOT EXISTS idx_inv_movements_prod_date ON inventory_movements (product_id, movement_date);
