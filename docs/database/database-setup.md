# Database Setup Guide

## Requirements
- PostgreSQL 13 or higher running locally (usually port `5432`).
- Python 3 with `psycopg[binary]` installed.
- Valid synthetic data inside `data/raw/` generated during Stage 2.

## Configuration
Before running any script, ensure your connection credentials are provided.
1. Copy `.env.example` to `.env`.
2. Edit `.env` with your actual local PostgreSQL user and password:
```env
DB_HOST=localhost
DB_PORT=5432
DB_NAME=smart_inventory
DB_USER=postgres
DB_PASSWORD=your_password
```

## Schema Creation & Data Loading
To execute the setup and data ingestion, run the data loader from the project root. The loader connects to the default `postgres` database first to create `smart_inventory` if it does not exist.
```bash
python database/load/load_raw_data.py
```
This script will safely apply `database/schema/schema.sql` and efficiently `COPY` the generated CSV data.

## Validation
After loading, it is critical to run the validation queries to verify data integrity (such as the inventory equation and relational consistency).
Run the queries within `database/queries/validation.sql` using `psql`, pgAdmin, or your preferred SQL client.

## Resetting the Database
The project does **not** provide destructive reset scripts. If you must rebuild from scratch, manually connect as an admin and drop the database, then re-run the loading script.
```sql
-- WARNING: Destructive! Do not run in production.
DROP DATABASE smart_inventory;
```
