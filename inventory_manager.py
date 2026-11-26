import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'restaurant.db')

# This function connects, does a task, and closes safely
def run_query(query, params=()):
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.cursor()
        cursor.execute(query, params)
        conn.commit()
        return cursor.fetchall()

# 1. FUNCTION: Add a brand new ingredient to the pantry
def add_new_ingredient(name, stock, unit):
    query = "INSERT INTO ingredients (name, stock, unit) VALUES (?, ?, ?)"
    run_query(query, (name, stock, unit))
    print(f"✅ Success: {name} added to inventory.")

# 2. FUNCTION: View the pantry (To make sure it's working)
def show_pantry():
    query = "SELECT * FROM ingredients"
    items = run_query(query)
    print("\n--- Current Inventory ---")
    for item in items:
        # item[0] is ID, [1] is Name, [2] is Stock, [3] is Unit
        print(f"ID: {item[0]} | {item[1]}: {item[2]} {item[3]}")
    print("-------------------------\n")
# 3. FUNCTION: Add a finished Menu Item (like a Burger)
def add_menu_item(name, price, category, image_url=""):
    query = "INSERT INTO menu_items (name, price, category, image_url) VALUES (?, ?, ?, ?)"
    run_query(query, (name, price, category, image_url))
    print(f"🍔 Menu Item Created: {name}")

# 4. FUNCTION: The "Linker" - Connect ingredients to a Menu Item
def link_recipe(menu_item_id, ingredient_id, qty):
    query = "INSERT INTO recipes (menu_item_id, ingredient_id, quantity_needed) VALUES (?, ?, ?)"
    run_query(query, (menu_item_id, ingredient_id, qty))
    print(f"🔗 Linked Ingredient ID {ingredient_id} to Menu ID {menu_item_id} (Qty: {qty})")

# 5. FUNCTION: View the full Menu with Recipes (To see the magic)
def show_menu_details():
    # This is a 'JOIN' query. It pulls data from 3 tables at once!
    query = '''
        SELECT menu_items.name, ingredients.name, recipes.quantity_needed
        FROM recipes
        JOIN menu_items ON recipes.menu_item_id = menu_items.id
        JOIN ingredients ON recipes.ingredient_id = ingredients.id
    '''
    results = run_query(query)
    print("\n--- Restaurant Recipe Book ---")
    for row in results:
        print(f"Menu Item: {row[0]} | Needs: {row[2]} of {row[1]}")

# --- LET'S TEST IT ---
if __name__ == "__main__":
    # 1. Create a Menu Item
    add_menu_item("Classic Burger", 12.99, "Burgers", "burger.jpg")
    
    # 2. Link Ingredients (Assuming ID 1 is Buns and ID 2 is Beef from our last step)
    link_recipe(1, 1, 1)   # Menu ID 1 (Burger) needs 1 unit of Ing ID 1 (Bun)
    link_recipe(1, 2, 1)   # Menu ID 1 (Burger) needs 1 unit of Ing ID 2 (Beef)
    
    # 3. See the result
    show_menu_details()