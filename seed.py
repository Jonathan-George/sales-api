import sqlite3
import random
from datetime import datetime, timedelta
from faker import Faker

fake = Faker()
DB = "sales.db"

PRODUCTS = [
    ("Laptop Pro 15",     "Electronics",  1299.99),
    ("Wireless Mouse",    "Electronics",    29.99),
    ("USB-C Hub",         "Electronics",    49.99),
    ("Standing Desk",     "Furniture",     399.99),
    ("Ergonomic Chair",   "Furniture",     249.99),
    ("Notebook Pack",     "Stationery",      9.99),
    ("Whiteboard 4x3",    "Stationery",     89.99),
    ("Monitor 27\"",      "Electronics",   349.99),
    ("Webcam HD",         "Electronics",    79.99),
    ("Desk Lamp",         "Furniture",      34.99),
    ("Keyboard Mech",     "Electronics",   119.99),
    ("Headset Pro",       "Electronics",    99.99),
    ("Office Chair Mat",  "Furniture",      59.99),
    ("Sticky Notes Bulk", "Stationery",      7.99),
    ("External SSD 1TB",  "Electronics",   109.99),
]

REPS = [
    "Alice Johnson", "Bob Martinez", "Carol Smith",
    "David Lee",     "Eva Brown",    "Frank Wilson",
]

STATUSES = ["pending", "processing", "shipped", "delivered", "cancelled"]

def create_tables(conn):
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS customers (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        email       TEXT UNIQUE NOT NULL,
        phone       TEXT,
        company     TEXT,
        city        TEXT,
        country     TEXT,
        created_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS products (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        category    TEXT,
        price       REAL NOT NULL,
        stock       INTEGER DEFAULT 100
    );

    CREATE TABLE IF NOT EXISTS sales_reps (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        name        TEXT NOT NULL,
        email       TEXT UNIQUE NOT NULL,
        region      TEXT
    );

    CREATE TABLE IF NOT EXISTS orders (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER REFERENCES customers(id),
        rep_id      INTEGER REFERENCES sales_reps(id),
        status      TEXT DEFAULT 'pending',
        total       REAL DEFAULT 0,
        notes       TEXT,
        created_at  TEXT,
        updated_at  TEXT DEFAULT CURRENT_TIMESTAMP
    );

    CREATE TABLE IF NOT EXISTS order_items (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id    INTEGER REFERENCES orders(id),
        product_id  INTEGER REFERENCES products(id),
        quantity    INTEGER NOT NULL,
        unit_price  REAL NOT NULL
    );
    """)
    conn.commit()

def seed(conn):
    # Products
    conn.executemany(
        "INSERT INTO products (name, category, price) VALUES (?,?,?)", PRODUCTS
    )

    # Sales reps
    regions = ["North", "South", "East", "West", "Central", "International"]
    for i, name in enumerate(REPS):
        first = name.split()[0].lower()
        conn.execute(
            "INSERT INTO sales_reps (name, email, region) VALUES (?,?,?)",
            (name, f"{first}@salesteam.com", regions[i % len(regions)])
        )

    # Customers
    for _ in range(100):
        conn.execute(
            "INSERT INTO customers (name, email, phone, company, city, country, created_at) VALUES (?,?,?,?,?,?,?)",
            (
                fake.name(),
                fake.unique.email(),
                fake.phone_number()[:20],
                fake.company(),
                fake.city(),
                fake.country(),
                fake.date_time_between(start_date="-2y", end_date="now").isoformat(),
            )
        )

    conn.commit()

    product_rows = conn.execute("SELECT id, price FROM products").fetchall()
    customer_ids = [r[0] for r in conn.execute("SELECT id FROM customers")]
    rep_ids      = [r[0] for r in conn.execute("SELECT id FROM sales_reps")]

    # Orders
    for _ in range(500):
        created = fake.date_time_between(start_date="-1y", end_date="now")
        cid = random.choice(customer_ids)
        rid = random.choice(rep_ids)
        status = random.choices(STATUSES, weights=[5,10,20,60,5])[0]

        cur = conn.execute(
            "INSERT INTO orders (customer_id, rep_id, status, notes, created_at) VALUES (?,?,?,?,?)",
            (cid, rid, status, fake.sentence() if random.random() < 0.3 else None, created.isoformat())
        )
        order_id = cur.lastrowid

        total = 0
        for prod_id, price in random.sample(product_rows, k=random.randint(1, 4)):
            qty = random.randint(1, 5)
            conn.execute(
                "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (?,?,?,?)",
                (order_id, prod_id, qty, price)
            )
            total += qty * price

        conn.execute("UPDATE orders SET total=? WHERE id=?", (round(total, 2), order_id))

    conn.commit()
    print("✅ Database seeded successfully.")

if __name__ == "__main__":
    conn = sqlite3.connect(DB)
    create_tables(conn)
    seed(conn)
    conn.close()
