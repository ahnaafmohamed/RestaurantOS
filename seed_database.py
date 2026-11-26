import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'restaurant.db')
# Connect to the database
conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Clean existing demo data to avoid duplicate seed runs
cursor.execute('DELETE FROM recipes')
cursor.execute('DELETE FROM menu_items')
cursor.execute('DELETE FROM ingredients')
cursor.execute('DELETE FROM customers')
# Reset autoincrement counters so IDs start fresh
cursor.execute("DELETE FROM sqlite_sequence WHERE name IN ('recipes','menu_items','ingredients','customers')")
conn.commit()

# 1. ADD INGREDIENTS (Raw items with maxStock)
ingredients = [
    ("Burger Bun", 50, "unit", 100),
    ("Beef Patty", 40, "unit", 80),
    ("Cheese Slice", 45, "unit", 100),
    ("Chicken Breast", 30, "unit", 60),
    ("Bacon", 25, "strips", 50),
    ("Lettuce", 35, "bunches", 70),
    ("Tomato", 20, "unit", 50),
    ("Potato", 100, "lbs", 200),
    ("Vegetable Patty", 15, "unit", 40),
    ("Coca-Cola", 50, "bottles", 100),
    ("Water", 60, "bottles", 120),
    ("Orange Juice", 20, "bottles", 50),
]

ingredient_ids = {}
for name, stock, unit, maxStock in ingredients:
    cursor.execute(
        "INSERT INTO ingredients (name, stock, unit, maxStock) VALUES (?, ?, ?, ?)",
        (name, stock, unit, maxStock)
    )
    ingredient_ids[name] = cursor.lastrowid

menu_items = [
    ("Classic Burger", 8.99, "Burgers", ""),
    ("Cheeseburger", 9.99, "Burgers", ""),
    ("Chicken Burger", 10.49, "Burgers", ""),
    ("Bacon Burger", 11.99, "Burgers", ""),
    ("Veggie Burger", 8.49, "Burgers", ""),
    ("French Fries", 3.49, "Sides", ""),
    ("Coca-Cola", 2.49, "Drinks", ""),
    ("Water", 1.49, "Drinks", ""),
    ("Orange Juice", 3.49, "Drinks", ""),
]

menu_item_ids = {}
for name, price, category, image in menu_items:
    cursor.execute(
        "INSERT INTO menu_items (name, price, category, image_url) VALUES (?, ?, ?, ?)",
        (name, price, category, image)
    )
    menu_item_ids[name] = cursor.lastrowid

# 3. ADD RECIPES (Link ingredients to menu items)
recipes = [
    ("Classic Burger", "Burger Bun", 1),
    ("Classic Burger", "Beef Patty", 1),
    ("Cheeseburger", "Burger Bun", 1),
    ("Cheeseburger", "Beef Patty", 1),
    ("Cheeseburger", "Cheese Slice", 2),
    ("Chicken Burger", "Burger Bun", 1),
    ("Chicken Burger", "Chicken Breast", 1),
    ("Bacon Burger", "Burger Bun", 1),
    ("Bacon Burger", "Beef Patty", 1),
    ("Bacon Burger", "Bacon", 2),
    ("Veggie Burger", "Burger Bun", 1),
    ("Veggie Burger", "Vegetable Patty", 1),
    ("French Fries", "Potato", 0.2),
    ("Coca-Cola", "Coca-Cola", 1),
    ("Water", "Water", 1),
    ("Orange Juice", "Orange Juice", 1),
]

for menu_name, ing_name, qty in recipes:
    cursor.execute(
        "INSERT INTO recipes (menu_item_id, ingredient_id, quantity_needed) VALUES (?, ?, ?)",
        (menu_item_ids[menu_name], ingredient_ids[ing_name], qty)
    )

# 4. ADD SAMPLE CUSTOMERS (Loyalty Program)
customers = [
    ("Sarah Johnson", "sarah@email.com", 72, 720.00, 18),
    ("Mike Chen", "mike@email.com", 45, 450.00, 12),
    ("Emma Davis", "emma@email.com", 28, 280.00, 8),
    ("Alex Rodriguez", "alex@email.com", 15, 150.00, 5),
    ("Lisa Wong", "lisa@email.com", 89, 890.00, 22),
]

for name, email, points, total_spent, visits in customers:
    cursor.execute(
        "INSERT INTO customers (name, email, points, total_spent, visits) VALUES (?, ?, ?, ?, ?)",
        (name, email, points, total_spent, visits)
    )

conn.commit()
conn.close()

print("✅ Database seeded with ingredients, menu items, recipes, and customers!")
