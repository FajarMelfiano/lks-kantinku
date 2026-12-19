-- KantinKu database schema (PostgreSQL 16) + seed data
-- psql -h <rds-endpoint> -U kantinadmin -d kantindb -f sql/schema.sql

CREATE TABLE IF NOT EXISTS menus (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(80)  NOT NULL UNIQUE,
    category    VARCHAR(16)  NOT NULL CHECK (category IN ('MAKANAN', 'MINUMAN', 'SNACK')),
    price       INTEGER      NOT NULL CHECK (price BETWEEN 500 AND 100000),
    stock       INTEGER      NOT NULL DEFAULT 0 CHECK (stock >= 0),
    is_active   BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS orders (
    id          SERIAL PRIMARY KEY,
    order_code  VARCHAR(16)  NOT NULL UNIQUE,
    customer    VARCHAR(120) NOT NULL,
    pickup_time CHAR(5)      NOT NULL,
    note        VARCHAR(200) NOT NULL DEFAULT '',
    total       INTEGER      NOT NULL,
    status      VARCHAR(16)  NOT NULL DEFAULT 'PENDING'
                CHECK (status IN ('PENDING', 'QUEUED', 'PREPARING', 'READY', 'PICKED_UP', 'CANCELLED')),
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS order_items (
    id          SERIAL PRIMARY KEY,
    order_id    INTEGER      NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    menu_id     INTEGER      NOT NULL REFERENCES menus(id),
    menu_name   VARCHAR(80)  NOT NULL,
    qty         INTEGER      NOT NULL CHECK (qty BETWEEN 1 AND 5),
    price       INTEGER      NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_status   ON orders (status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders (customer, created_at DESC);

INSERT INTO menus (name, category, price, stock) VALUES
    ('Nasi Goreng Telur',   'MAKANAN', 10000, 40),
    ('Mie Ayam Bakso',      'MAKANAN', 12000, 30),
    ('Nasi Pecel',          'MAKANAN',  8000, 35),
    ('Soto Ayam Lamongan',  'MAKANAN', 11000, 25),
    ('Es Teh Manis',        'MINUMAN',  3000, 80),
    ('Es Jeruk',            'MINUMAN',  4000, 60),
    ('Air Mineral',         'MINUMAN',  3000, 100),
    ('Tahu Isi',            'SNACK',    1500, 50),
    ('Pisang Goreng',       'SNACK',    2000, 50),
    ('Roti Bakar Cokelat',  'SNACK',    6000, 20)
ON CONFLICT (name) DO NOTHING;
