-- Stage 15 Migration: Real-World Market Intelligence & POS Transaction Ingestion Tables

-- 1. Reference Types for Inventory Movements
INSERT INTO movement_reference_types (type, description) VALUES
    ('POS_SALE', 'Outbound inventory reduction via POS sales transaction'),
    ('POS_RETURN', 'Inbound inventory replenishment via POS customer return')
ON CONFLICT (type) DO NOTHING;

-- 2. Market Prices Table (CEDA Agmarknet Commodity Intelligence)
CREATE TABLE IF NOT EXISTS market_prices (
    price_id SERIAL PRIMARY KEY,
    commodity VARCHAR(100) NOT NULL,
    state VARCHAR(100) NOT NULL,
    district VARCHAR(100) NOT NULL,
    market VARCHAR(100) NOT NULL,
    market_date DATE NOT NULL,
    arrival_quantity NUMERIC(12,2) DEFAULT 0.00,
    min_price NUMERIC(12,2) NOT NULL,
    max_price NUMERIC(12,2) NOT NULL,
    modal_price NUMERIC(12,2) NOT NULL,
    raw_payload_hash VARCHAR(64) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_market_price_entry UNIQUE (commodity, market, market_date)
);

CREATE INDEX IF NOT EXISTS idx_market_prices_commodity_date ON market_prices (commodity, market_date);
CREATE INDEX IF NOT EXISTS idx_market_prices_state_district ON market_prices (state, district);

-- 3. Market Sync History Table
CREATE TABLE IF NOT EXISTS market_sync_history (
    sync_id SERIAL PRIMARY KEY,
    sync_timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    source_endpoint VARCHAR(255) NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('SUCCESS', 'PARTIAL', 'FAILED')),
    records_retrieved INTEGER DEFAULT 0,
    records_inserted INTEGER DEFAULT 0,
    execution_time_seconds NUMERIC(8,3) DEFAULT 0.000,
    error_message TEXT
);

CREATE INDEX IF NOT EXISTS idx_market_sync_status ON market_sync_history (status, sync_timestamp);

-- 4. POS Ingestion Batches Table (Audit & Idempotency)
CREATE TABLE IF NOT EXISTS pos_batches (
    batch_id VARCHAR(64) PRIMARY KEY,
    source_system VARCHAR(50) NOT NULL,
    ingested_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    operator VARCHAR(50) NOT NULL DEFAULT 'SYSTEM',
    total_transactions INTEGER NOT NULL DEFAULT 0,
    sales_count INTEGER NOT NULL DEFAULT 0,
    returns_count INTEGER NOT NULL DEFAULT 0,
    cancelled_count INTEGER NOT NULL DEFAULT 0,
    total_revenue NUMERIC(14,2) NOT NULL DEFAULT 0.00,
    status VARCHAR(20) NOT NULL DEFAULT 'COMPLETED'
);

-- 5. POS Transactions Table
CREATE TABLE IF NOT EXISTS pos_transactions (
    transaction_id VARCHAR(64) PRIMARY KEY,
    batch_id VARCHAR(64) NOT NULL REFERENCES pos_batches(batch_id) ON DELETE CASCADE,
    source_system VARCHAR(50) NOT NULL,
    external_transaction_id VARCHAR(100) NOT NULL,
    transaction_type VARCHAR(20) NOT NULL CHECK (transaction_type IN ('SALE', 'RETURN', 'CANCELLED')),
    product_id VARCHAR(50) NOT NULL REFERENCES products(product_id) ON DELETE RESTRICT,
    customer_id VARCHAR(50) REFERENCES customers(customer_id) ON DELETE SET NULL,
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    unit_price NUMERIC(10,2) NOT NULL CHECK (unit_price >= 0.00),
    discount NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    tax NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    net_amount NUMERIC(12,2) NOT NULL,
    transaction_timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PROCESSED',
    CONSTRAINT uq_pos_source_external UNIQUE (source_system, external_transaction_id)
);

CREATE INDEX IF NOT EXISTS idx_pos_tx_product_date ON pos_transactions (product_id, transaction_timestamp);
CREATE INDEX IF NOT EXISTS idx_pos_tx_batch ON pos_transactions (batch_id);
