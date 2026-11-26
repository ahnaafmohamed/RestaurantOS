import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'restaurant.db')
# Connect to the database
connection = sqlite3.connect(DB_PATH)
cursor = connection.cursor()

# 1. THE INGREDIENTS TABLE (Raw items)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS ingredients (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        stock REAL NOT NULL,
        unit TEXT NOT NULL,
        maxStock REAL NOT NULL DEFAULT 100
    )
''')
# Remove any duplicate ingredient rows before enforcing uniqueness
cursor.execute('''
    DELETE FROM ingredients
    WHERE rowid NOT IN (
        SELECT MIN(rowid)
        FROM ingredients
        GROUP BY name
    )
''')
cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_ingredients_name ON ingredients(name)")

# 2. THE MENU ITEMS TABLE (Finished dishes)
# We store a public image URL for the menu item.
cursor.execute('''
    CREATE TABLE IF NOT EXISTS menu_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        price REAL NOT NULL,
        category TEXT,
        image_url TEXT,
        image_path TEXT
    )
''')
# Remove duplicate menu items before enforcing unique name
cursor.execute('''
    DELETE FROM menu_items
    WHERE rowid NOT IN (
        SELECT MIN(rowid)
        FROM menu_items
        GROUP BY name
    )
''')
cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_menu_items_name ON menu_items(name)")

# Ensure older databases still support image_url. This adds the column only if missing.
cursor.execute("PRAGMA table_info(menu_items)")
columns = [row[1] for row in cursor.fetchall()]
if 'image_url' not in columns:
    cursor.execute('ALTER TABLE menu_items ADD COLUMN image_url TEXT')

# 3. THE RECIPES TABLE (The Link)
# This table tells us which ingredients make which menu item.
# It uses 'Foreign Keys' to link to the IDs in the other tables.
cursor.execute('''
    CREATE TABLE IF NOT EXISTS recipes (
        menu_item_id INTEGER,
        ingredient_id INTEGER,
        quantity_needed REAL,
        FOREIGN KEY (menu_item_id) REFERENCES menu_items (id),
        FOREIGN KEY (ingredient_id) REFERENCES ingredients (id)
    )
''')
# Remove duplicate recipe associations before adding a uniqueness index
cursor.execute('''
    DELETE FROM recipes
    WHERE rowid NOT IN (
        SELECT MIN(rowid)
        FROM recipes
        GROUP BY menu_item_id, ingredient_id
    )
''')
cursor.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_recipes_unique ON recipes(menu_item_id, ingredient_id)")

# 4. THE CUSTOMERS TABLE (Loyalty Program)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE,
        points INTEGER DEFAULT 0,
        total_spent REAL DEFAULT 0.0,
        visits INTEGER DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

# 5. THE SALES TABLE (Analytics & Predictions)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS sales (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL UNIQUE,
        daily_sales REAL NOT NULL,
        transactions INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

# 6. THE ORDERS & ORDER ITEMS TABLES (Financial receipts)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        total_amount REAL NOT NULL,
        tax REAL NOT NULL,
        discount REAL NOT NULL,
        customer_id INTEGER,
        payment_method TEXT DEFAULT 'Cash',
        status TEXT DEFAULT 'completed',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

# Schema migration for existing databases
cursor.execute("PRAGMA table_info(orders)")
order_columns = [row[1] for row in cursor.fetchall()]
if 'payment_method' not in order_columns:
    cursor.execute("ALTER TABLE orders ADD COLUMN payment_method TEXT DEFAULT 'Cash'")
if 'status' not in order_columns:
    cursor.execute("ALTER TABLE orders ADD COLUMN status TEXT DEFAULT 'completed'")

cursor.execute('''
    CREATE TABLE IF NOT EXISTS order_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER,
        menu_item_id INTEGER,
        quantity REAL NOT NULL,
        price REAL NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders (id)
    )
''')

# 7. THE USERS TABLE (User Management)
cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
''')

# Initialize default users if table is empty
cursor.execute("SELECT COUNT(*) FROM users")
if cursor.fetchone()[0] == 0:
    cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", ("manager", "manager", "manager"))
    cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", ("cashier", "cashier", "cashier"))

connection.commit()
connection.close()

# Generate realistic fake sales data (past 90 days)
print("Generating realistic sales data for analytics...")
import sqlite3
from datetime import datetime, timedelta
import random

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

# Check if data already exists
c.execute("SELECT COUNT(*) FROM sales")
existing_sales = c.fetchone()[0]

today = datetime.now().date()
if existing_sales == 0:
    start_date = today - timedelta(days=90)
    print("  → Generating sales data from 90 days ago until today")
else:
    c.execute("SELECT date FROM sales ORDER BY date ASC")
    rows = c.fetchall()
    dates = [datetime.strptime(row[0], "%Y-%m-%d").date() for row in rows if row[0]]

    c.execute("SELECT date FROM sales WHERE daily_sales < 500 OR transactions < 1")
    bad_dates = [row[0] for row in c.fetchall()]
    if bad_dates:
        print(f"  → Repairing invalid sales rows: {bad_dates}")
        for date_str in bad_dates:
            row_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            day_of_week = row_date.weekday()
            base_sales = 1000 if day_of_week < 5 else 1400
            variance = random.gauss(0, 200)
            repaired_sales = max(500, base_sales + variance)
            repaired_transactions = random.randint(15, 45)
            c.execute(
                "UPDATE sales SET daily_sales = ?, transactions = ? WHERE date = ?",
                (round(repaired_sales, 2), repaired_transactions, date_str)
            )
            print(f"    fixed {date_str}: ${repaired_sales:.2f} ({repaired_transactions} transactions)")

    if not dates:
        start_date = today - timedelta(days=90)
        print("  → Sales table exists but is empty, generating past 90 days")
    else:
        start_date = None
        for prev_date, next_date in zip(dates, dates[1:]):
            expected_next = prev_date + timedelta(days=1)
            if next_date > expected_next:
                start_date = expected_next
                print(f"  → Filling missing sales dates from {start_date.strftime('%Y-%m-%d')} through today")
                break

        if start_date is None:
            last_date = dates[-1]
            if last_date >= today:
                print(f"  → Sales data already covers through today ({last_date.strftime('%Y-%m-%d')})")
                conn.close()
                raise SystemExit
            start_date = last_date + timedelta(days=1)
            print(f"  → Extending sales data from {start_date.strftime('%Y-%m-%d')} through today")

current_date = start_date
while current_date <= today:
    date_str = current_date.strftime("%Y-%m-%d")
    
    # Realistic sales pattern: weekends higher, base ~$1000, variance
    day_of_week = current_date.weekday()
    base_sales = 1000 if day_of_week < 5 else 1400  # Weekends higher
    variance = random.gauss(0, 200)  # Normal distribution variance
    daily_sales = max(500, base_sales + variance)  # Min $500
    transactions = random.randint(15, 45)
    
    try:
        c.execute(
            "INSERT INTO sales (date, daily_sales, transactions) VALUES (?, ?, ?)",
            (date_str, round(daily_sales, 2), transactions)
        )
        print(f"  {date_str}: ${daily_sales:.2f} ({transactions} transactions)")
    except Exception:
        pass  # Skip if date already exists
    
    current_date += timedelta(days=1)

conn.commit()
print("✅ Sales data generated successfully!")

conn.close()

print("All tables created successfully!")