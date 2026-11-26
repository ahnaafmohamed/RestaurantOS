from fastapi import FastAPI, Response, Body, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import inventory_manager as manager 
import pandas as pd
from fastapi.responses import StreamingResponse, FileResponse
import io
import sqlite3
import os
import shutil
from pathlib import Path

app = FastAPI()

# Absolute paths for Database and Image storage directory
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'restaurant.db')
IMAGES_DIR = Path(BASE_DIR) / "images"
IMAGES_DIR.mkdir(exist_ok=True)

# Static file serving for uploaded images
app.mount("/images", StaticFiles(directory=str(IMAGES_DIR)), name="images")

# Serve the frontend from the backend so image routes and API calls use the same origin
@app.get("/")
def serve_frontend():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))

# 1. SECURITY: Allows Vue.js to talk to Python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_methods=["*"],
    allow_headers=["*"],
)

# 1.5 ROUTE: Login
@app.post("/login")
async def login(credentials: dict = Body(...)):
    username = credentials.get("username")
    password = credentials.get("password")
    try:
        user = manager.run_query("SELECT role FROM users WHERE username = ? AND password = ?", (username, password))
        if user:
            return {"status": "success", "role": user[0][0]}
        return {"status": "error", "message": "Invalid username or password"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 1.6 ROUTE: Change Password (Manager only)
@app.post("/change-password")
async def change_password(data: dict = Body(...)):
    manager_password = data.get("manager_password")
    target_user = data.get("target_user")  # "manager" or "cashier"
    new_password = data.get("new_password")
    
    try:
        # Verify manager password
        manager_auth = manager.run_query("SELECT id FROM users WHERE username = 'manager' AND password = ?", (manager_password,))
        if not manager_auth:
            return {"status": "error", "message": "Invalid manager password"}
        
        # Update target user password
        manager.run_query(
            "UPDATE users SET password = ?, updated_at = CURRENT_TIMESTAMP WHERE username = ?",
            (new_password, target_user)
        )
        return {"status": "success", "message": f"Password updated for {target_user}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 1.7 ROUTE: Get all users (Manager only)
@app.get("/get-users")
def get_users():
    try:
        users = manager.run_query("SELECT id, username, role, updated_at FROM users")
        return {
            "status": "success",
            "users": [{"id": u[0], "username": u[1], "role": u[2], "updated_at": u[3]} for u in users]
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 2. ROUTE: Get inventory for the website
@app.get("/get-inventory")
def get_inventory():
    items = manager.run_query("SELECT id, name, stock, unit, maxStock FROM ingredients")
    return [
        {"id": i[0], "name": i[1], "stock": i[2], "unit": i[3], "maxStock": i[4]} 
        for i in items
    ]

# 2.1 ROUTE: Add a new ingredient to the pantry
@app.post("/add-ingredient")
async def add_ingredient(ingredient_data: dict):
    try:
        manager.run_query(
            "INSERT INTO ingredients (name, stock, unit, maxStock) VALUES (?, ?, ?, ?)",
            (
                ingredient_data['name'],
                ingredient_data['stock'],
                ingredient_data['unit'],
                ingredient_data.get('maxStock', 100)
            )
        )
        return {"status": "success", "message": "Ingredient added successfully"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 2.5 ROUTE: Get menu items for the website
@app.get("/get-menu-items")
def get_menu_items():
    items = manager.run_query("SELECT id, name, price, category, COALESCE(image_url, image_path, '') FROM menu_items")
    seen = set()
    clean_items = []
    for i in items:
        if i[1] in seen:
            continue
        seen.add(i[1])
        clean_items.append({"id": i[0], "name": i[1], "price": i[2], "category": i[3], "image_url": i[4]})
    return clean_items

# 2.6 ROUTE: Get recipes for a menu item
@app.get("/get-recipe/{menu_item_id}")
def get_recipe(menu_item_id: int):
    recipes = manager.run_query("""
        SELECT r.ingredient_id, r.quantity_needed, i.name, i.unit
        FROM recipes r
        JOIN ingredients i ON r.ingredient_id = i.id
        WHERE r.menu_item_id = ?
    """, (menu_item_id,))
    return [
        {"ingredient_id": r[0], "quantity_needed": r[1], "name": r[2], "unit": r[3]}
        for r in recipes
    ]

# 2.7 ROUTE: Add new menu item with file upload
@app.post("/add-menu-item")
async def add_menu_item(
    name: str = Form(...),
    price: float = Form(...),
    category: str = Form(...),
    recipes: str = Form(...),
    image: UploadFile = File(None)
):
    try:
        import json
        
        # Handle image upload if provided
        image_url = ''
        if image and image.filename:
            # Generate a unique filename
            timestamp = __import__('time').time()
            file_ext = Path(image.filename).suffix
            new_filename = f"menu_{timestamp}{file_ext}"
            image_path = IMAGES_DIR / new_filename
            
            # Save the file
            with open(image_path, "wb") as f:
                contents = await image.read()
                f.write(contents)
            
            image_url = f"/images/{new_filename}"
        
        # Add the menu item
        manager.run_query(
            "INSERT INTO menu_items (name, price, category, image_url) VALUES (?, ?, ?, ?)",
            (name, price, category, image_url)
        )

        # Get the new menu item ID
        new_item = manager.run_query("SELECT last_insert_rowid()")
        menu_item_id = new_item[0][0]

        # Add recipes (if any exist and are valid)
        recipes_list = json.loads(recipes) if recipes else []
        print(f"\n=== RECIPE INSERTION DEBUG ===")
        print(f"Raw recipes payload: {recipes}")
        print(f"Parsed recipes_list: {recipes_list}")
        print(f"Type of recipes_list: {type(recipes_list)}")
        
        # Filter and validate recipes
        valid_recipes = []
        for r in recipes_list:
            print(f"Processing recipe: {r} (type: {type(r)})")
            if r.get('ingredient_id') and r.get('quantity_needed'):
                valid_recipes.append(r)
                print(f"  → Valid recipe added")
            else:
                print(f"  → Skipped (missing ingredient_id or quantity_needed)")
        
        print(f"Valid recipes count: {len(valid_recipes)}")
        
        inserted_count = 0
        failed_recipes = []
        
        for idx, recipe in enumerate(valid_recipes):
            try:
                ing_id = int(recipe['ingredient_id'])
                qty = float(recipe['quantity_needed'])
                print(f"\nRecipe {idx+1}: Inserting menu_item_id={menu_item_id}, ingredient_id={ing_id}, qty={qty}")
                
                manager.run_query(
                    "INSERT INTO recipes (menu_item_id, ingredient_id, quantity_needed) VALUES (?, ?, ?)",
                    (menu_item_id, ing_id, qty)
                )
                inserted_count += 1
                print(f"  ✓ Successfully inserted")
                
            except ValueError as ve:
                print(f"  ✗ ValueError: Could not convert types - {ve}")
                failed_recipes.append((recipe, str(ve)))
            except Exception as e:
                print(f"  ✗ Exception: {e}")
                import traceback
                traceback.print_exc()
                failed_recipes.append((recipe, str(e)))

        # Verify recipes were added
        verify_recipes = manager.run_query(
            "SELECT COUNT(*) FROM recipes WHERE menu_item_id = ?",
            (menu_item_id,)
        )
        recipe_count = verify_recipes[0][0]
        print(f"\nVerification: {recipe_count} recipes now linked to menu_item_id {menu_item_id}")
        print(f"Inserted: {inserted_count}, Failed: {len(failed_recipes)}")
        print(f"=== END RECIPE INSERTION DEBUG ===\n")
        
        # Return detailed response
        response_data = {
            "status": "success",
            "message": "Menu item added successfully",
            "id": menu_item_id,
            "recipes_inserted": inserted_count,
            "recipes_requested": len(valid_recipes),
            "total_recipes_linked": recipe_count
        }
        
        if failed_recipes:
            response_data["warnings"] = f"{len(failed_recipes)} recipe(s) failed to insert"
        
        return response_data
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 2.8 ROUTE: Get customers
@app.get("/get-customers")
def get_customers():
    items = manager.run_query("SELECT id, name, email, points, total_spent, visits FROM customers")
    return [
        {"id": i[0], "name": i[1], "email": i[2], "points": i[3], "totalSpent": i[4], "visits": i[5]}
        for i in items
    ]

# 2.9 ROUTE: Add new customer
@app.post("/add-customer")
async def add_customer(customer_data: dict):
    try:
        manager.run_query(
            "INSERT INTO customers (name, email, points, total_spent, visits) VALUES (?, ?, ?, ?, ?)",
            (customer_data['name'], customer_data['email'], customer_data.get('points', 0),
             customer_data.get('total_spent', 0.0), customer_data.get('visits', 0))
        )

        # Get the new customer ID
        new_customer = manager.run_query("SELECT last_insert_rowid()")
        customer_id = new_customer[0][0]

        return {"status": "success", "message": "Customer added successfully", "id": customer_id}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 2.10 ROUTE: Update customer after sale
@app.post("/update-customer-sale")
async def update_customer_sale(sale_data: dict):
    try:
        customer_id = sale_data['customer_id']
        total_spent = sale_data['total_spent']

        # Update customer's total spent and visits
        manager.run_query(
            "UPDATE customers SET total_spent = total_spent + ?, visits = visits + 1 WHERE id = ?",
            (total_spent, customer_id)
        )

        # Add loyalty points (1 point per $10 spent)
        points_earned = int(total_spent // 10)
        if points_earned > 0:
            manager.run_query(
                "UPDATE customers SET points = points + ? WHERE id = ?",
                (points_earned, customer_id)
            )

        return {"status": "success", "points_earned": points_earned}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 3. ROUTE: The Billing Logic (Deducting stock)
@app.post("/complete-sale")
async def complete_sale(payload: dict = Body(...)):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("BEGIN")
        
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT, total_amount REAL, tax REAL, discount REAL, customer_id INTEGER, payment_method TEXT DEFAULT 'Cash', status TEXT DEFAULT 'completed', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        
        cursor.execute("PRAGMA table_info(orders)")
        cols = [r[1] for r in cursor.fetchall()]
        if 'payment_method' not in cols: cursor.execute("ALTER TABLE orders ADD COLUMN payment_method TEXT DEFAULT 'Cash'")
        if 'status' not in cols: cursor.execute("ALTER TABLE orders ADD COLUMN status TEXT DEFAULT 'completed'")

        cursor.execute('''CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, order_id INTEGER, menu_item_id INTEGER, quantity REAL, price REAL, FOREIGN KEY(order_id) REFERENCES orders(id))''')

        order_data = payload.get('items', [])
        total_sale_amount = payload.get('total', 0.0)
        tax = payload.get('tax', 0.0)
        discount = payload.get('discount', 0.0)
        customer_id = payload.get('customer_id')
        payment_method = payload.get('payment_method', 'Cash')

        # Insert full receipt into orders
        cursor.execute(
            "INSERT INTO orders (total_amount, tax, discount, customer_id, payment_method, status) VALUES (?, ?, ?, ?, ?, 'completed')",
            (total_sale_amount, tax, discount, customer_id, payment_method)
        )
        order_id = cursor.lastrowid

        for row in order_data:
            menu_item_id = int(row['item_id'])
            order_qty = float(row['qty'])
            item_price = float(row.get('price', 0.0))

            cursor.execute(
                "INSERT INTO order_items (order_id, menu_item_id, quantity, price) VALUES (?, ?, ?, ?)",
                (order_id, menu_item_id, order_qty, item_price)
            )

            cursor.execute(
                "SELECT ingredient_id, quantity_needed FROM recipes WHERE menu_item_id = ?",
                (menu_item_id,)
            )
            recipe_lines = cursor.fetchall()
            
            # Allow ingredient-less items (like mojito that only needs water)
            # If no recipes exist, it's a valid ingredient-less item
            if recipe_lines:
                for ing_id, qty_needed in recipe_lines:
                    total_to_deduct = qty_needed * order_qty
                    cursor.execute(
                        "SELECT stock FROM ingredients WHERE id = ?",
                        (ing_id,)
                    )
                    current_stock = cursor.fetchone()
                    if current_stock is None:
                        raise ValueError(f"Ingredient {ing_id} not found")
                    if current_stock[0] < total_to_deduct:
                        raise ValueError(f"Not enough stock for ingredient {ing_id}")
                    cursor.execute(
                        "UPDATE ingredients SET stock = stock - ? WHERE id = ?",
                        (total_to_deduct, ing_id)
                    )

        # Record the sale
        from datetime import datetime
        today_str = datetime.now().strftime("%Y-%m-%d")
        cursor.execute("SELECT id FROM sales WHERE date = ?", (today_str,))
        if cursor.fetchone():
            # A record for today exists, so update it
            cursor.execute(
                "UPDATE sales SET daily_sales = daily_sales + ?, transactions = transactions + 1 WHERE date = ?",
                (total_sale_amount, today_str)
            )
        else:
            # No record for today, so insert a new one
            cursor.execute(
                "INSERT INTO sales (date, daily_sales, transactions) VALUES (?, ?, ?)",
                (today_str, total_sale_amount, 1)
            )

        conn.commit()
        return {"status": "success", "message": "Inventory and sales updated!", "order_id": order_id}
    except Exception as e:
        conn.rollback()
        print(f"Error during sale: {e}")
        return {"status": "error", "message": str(e)}
    finally:
        conn.close()

# 4. ROUTE: Delete menu item
@app.delete("/delete-menu-item/{menu_item_id}")
async def delete_menu_item(menu_item_id: int):
    try:
        # Get the image path if it exists
        result = manager.run_query("SELECT image_url FROM menu_items WHERE id = ?", (menu_item_id,))
        if result:
            image_url = result[0][0]
            # Delete the image file if it exists
            if image_url and image_url.startswith('/images/'):
                image_filename = image_url.replace('/images/', '')
                image_path = IMAGES_DIR / image_filename
                if image_path.exists():
                    image_path.unlink()
        
        # Delete recipes associated with the menu item
        manager.run_query("DELETE FROM recipes WHERE menu_item_id = ?", (menu_item_id,))
        
        # Delete the menu item
        manager.run_query("DELETE FROM menu_items WHERE id = ?", (menu_item_id,))
        
        return {"status": "success", "message": "Menu item deleted successfully"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 5. ROUTE: Edit individual ingredient stock
@app.post("/edit-ingredient/{ingredient_id}")
async def edit_ingredient(ingredient_id: int, ingredient_data: dict):
    try:
        new_stock = ingredient_data.get('stock')
        new_maxStock = ingredient_data.get('maxStock')
        
        if new_stock is not None and new_maxStock is not None:
            manager.run_query(
                "UPDATE ingredients SET stock = ?, maxStock = ? WHERE id = ?",
                (new_stock, new_maxStock, ingredient_id)
            )
        elif new_stock is not None:
            manager.run_query(
                "UPDATE ingredients SET stock = ? WHERE id = ?",
                (new_stock, ingredient_id)
            )
        else:
            return {"status": "error", "message": "No valid data to update"}
        
        return {"status": "success", "message": "Ingredient updated successfully"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 5.1 ROUTE: Decrease ingredient stock (for bad items)
@app.post("/decrease-ingredient/{ingredient_id}")
async def decrease_ingredient(ingredient_id: int, decrease_data: dict):
    try:
        decrease_amount = decrease_data.get('amount', 0)
        
        if decrease_amount <= 0:
            return {"status": "error", "message": "Decrease amount must be positive"}
        
        # Get current stock
        result = manager.run_query(
            "SELECT stock FROM ingredients WHERE id = ?",
            (ingredient_id,)
        )
        
        if not result:
            return {"status": "error", "message": "Ingredient not found"}
        
        current_stock = result[0][0]
        new_stock = max(0, current_stock - decrease_amount)  # Don't go below 0
        
        manager.run_query(
            "UPDATE ingredients SET stock = ? WHERE id = ?",
            (new_stock, ingredient_id)
        )
        
        return {"status": "success", "message": f"Ingredient decreased by {decrease_amount}", "new_stock": new_stock}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 5.2 ROUTE: Delete ingredient permanently
@app.delete("/delete-ingredient/{ingredient_id}")
async def delete_ingredient(ingredient_id: int):
    try:
        # Check if ingredient exists
        result = manager.run_query(
            "SELECT name FROM ingredients WHERE id = ?",
            (ingredient_id,)
        )
        
        if not result:
            return {"status": "error", "message": "Ingredient not found"}
        
        ingredient_name = result[0][0]
        
        # Check if ingredient is used in any recipes
        recipe_check = manager.run_query(
            "SELECT COUNT(*) FROM recipes WHERE ingredient_id = ?",
            (ingredient_id,)
        )
        
        if recipe_check[0][0] > 0:
            # Get menu items that use this ingredient
            menu_items_using = manager.run_query(
                """SELECT DISTINCT menu_items.name FROM recipes 
                   JOIN menu_items ON recipes.menu_item_id = menu_items.id 
                   WHERE recipes.ingredient_id = ?""",
                (ingredient_id,)
            )
            
            used_in_items = [item[0] for item in menu_items_using]
            
            return {
                "status": "error",
                "message": f"Cannot delete - ingredient used in these items: {', '.join(used_in_items)}",
                "usedIn": used_in_items
            }
        
        # Safe to delete - delete recipes first, then ingredient
        manager.run_query(
            "DELETE FROM recipes WHERE ingredient_id = ?",
            (ingredient_id,)
        )
        
        manager.run_query(
            "DELETE FROM ingredients WHERE id = ?",
            (ingredient_id,)
        )
        
        return {"status": "success", "message": f"Ingredient {ingredient_name} deleted successfully"}
    
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 6. ROUTE: Get sales data (Analytics)
@app.get("/sales/daily")
def get_daily_sales():
    """Get daily sales for the past 90 days"""
    try:
        sales_data = manager.run_query("""
            SELECT date, daily_sales, transactions FROM
            (SELECT * FROM sales ORDER BY date DESC LIMIT 90)
            ORDER BY date ASC
        """)
        return [
            {"date": s[0], "sales": s[1], "transactions": s[2]}
            for s in sales_data
        ]
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/sales/monthly")
def get_monthly_sales():
    """Get monthly aggregates"""
    try:
        from datetime import datetime, timedelta
        
        sales_data = manager.run_query("""
            SELECT 
                strftime('%Y-%m', date) as month,
                SUM(daily_sales) as total_sales,
                AVG(daily_sales) as avg_daily,
                COUNT(*) as days_count,
                SUM(transactions) as total_transactions
            FROM sales
            GROUP BY strftime('%Y-%m', date)
            ORDER BY month DESC
            LIMIT 6
        """)
        
        return [
            {
                "month": s[0],
                "total_sales": round(s[1], 2) if s[1] else 0,
                "avg_daily": round(s[2], 2) if s[2] else 0,
                "days": s[3],
                "transactions": s[4]
            }
            for s in sales_data
        ]
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/sales/predict")
def predict_sales():
    """Predict next 30 days of sales using random forest with improved accuracy"""
    try:
        from sklearn.ensemble import RandomForestRegressor
        from sklearn.model_selection import cross_val_score
        import numpy as np
        from datetime import datetime, timedelta
        
        # Get historical data (increased to 120 days for better training)
        sales_data = manager.run_query("""
            SELECT date, daily_sales FROM
            (SELECT * FROM sales ORDER BY date DESC LIMIT 120)
            ORDER BY date ASC
        """)
        
        if not sales_data or len(sales_data) < 30:
            return {"status": "error", "message": "Insufficient data for prediction"}
        
        # Prepare data
        dates = [datetime.strptime(s[0], "%Y-%m-%d") for s in sales_data]
        sales = np.array([s[1] for s in sales_data])
        
        # Enhanced features: weekday, day, month, quarter, is_weekend, time_index, rolling_avg_7
        X = []
        for i, d in enumerate(dates):
            rolling_avg = np.mean(sales[max(0, i-6):i+1]) if i > 0 else sales[0]
            X.append([
                d.weekday(),           # 0-6 (Monday-Sunday)
                d.day,                 # 1-31
                d.month,               # 1-12
                (d.month-1)//3 + 1,    # Quarter 1-4
                1 if d.weekday() >= 5 else 0,  # Is weekend
                i,                     # Time index
                rolling_avg            # 7-day rolling average
            ])
        X = np.array(X)
        
        # Improved model with more estimators and better parameters
        model = RandomForestRegressor(
            n_estimators=500,        # Increased from 100
            max_depth=10,            # Limit depth to prevent overfitting
            min_samples_split=5,     # Minimum samples to split
            min_samples_leaf=2,      # Minimum samples per leaf
            random_state=42,
            n_jobs=-1                # Use all CPU cores
        )
        
        # Train model
        model.fit(X, sales)
        
        # Calculate cross-validation accuracy
        cv_scores = cross_val_score(model, X, sales, cv=5, scoring='r2')
        accuracy = np.mean(cv_scores) * 100  # Convert to percentage
        
        # Predict next 30 days
        last_date = dates[-1]
        future_X = []
        for i in range(1, 31):
            pred_date = last_date + timedelta(days=i)
            # Use last 7 days rolling average for future predictions
            recent_avg = np.mean(sales[-7:]) if len(sales) >= 7 else np.mean(sales)
            future_X.append([
                pred_date.weekday(),
                pred_date.day,
                pred_date.month,
                (pred_date.month-1)//3 + 1,
                1 if pred_date.weekday() >= 5 else 0,
                len(dates) + i - 1,
                recent_avg
            ])
        
        predictions = model.predict(future_X)
        
        # Create prediction dates with improved confidence
        pred_data = []
        for i, pred in enumerate(predictions):
            pred_date = (last_date + timedelta(days=i+1)).strftime("%Y-%m-%d")
            # Calculate confidence based on prediction variance
            pred_std = np.std([tree.predict([future_X[i]])[0] for tree in model.estimators_])
            confidence = max(0.85, min(0.98, 1 - (pred_std / pred)))  # 85-98% range
            
            pred_data.append({
                "date": pred_date,
                "predicted_sales": round(float(pred), 2),
                "confidence": round(confidence, 2)
            })
        
        # Calculate insights
        historical_avg = np.mean(sales)
        predicted_avg = np.mean(predictions)
        growth_rate = ((predicted_avg - historical_avg) / historical_avg * 100) if historical_avg > 0 else 0
        
        return {
            "status": "success",
            "predictions": pred_data,
            "insights": {
                "model_accuracy": round(accuracy, 1),
                "historical_avg_daily": round(float(historical_avg), 2),
                "predicted_avg_daily": round(float(predicted_avg), 2),
                "growth_rate_percent": round(growth_rate, 1),
                "predicted_monthly_sales": round(float(predicted_avg) * 30, 2),
                "training_data_points": len(sales_data),
                "features_used": 7
            }
        }
    except Exception as e:
        print(f"Error in prediction: {e}")
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": str(e)}

# 6.5 ROUTE: Generate Report Insights
@app.get("/report/insights/{report_type}")
def get_report_insights(report_type: str):
    try:
        insights = []
        payment_breakdown = {"Cash": 0.0, "Card": 0.0}
        
        # 1. Check stock health
        low_stock = manager.run_query("SELECT name FROM ingredients WHERE stock < maxStock * 0.2")
        if low_stock:
            names = [row[0] for row in low_stock]
            if len(names) > 3:
                insights.append(f"Action Required: Critical restock needed for {', '.join(names[:3])} and {len(names)-3} others.")
            else:
                insights.append(f"Action Required: Restock needed for {', '.join(names)}.")
        else:
            insights.append("Inventory check passed: Stock levels are healthy across all tracked items.")
            
        # 2. Check sales performance
        if report_type == 'daily':
            sales = manager.run_query("SELECT daily_sales, transactions FROM sales ORDER BY date DESC LIMIT 2")
            if len(sales) >= 2:
                today, yesterday = sales[0][0], sales[1][0]
                diff = today - yesterday
                pct = (diff / yesterday * 100) if yesterday > 0 else 0
                if diff > 0:
                    insights.append(f"Growth detected! Today's revenue is up by {pct:.1f}% compared to yesterday.")
                else:
                    insights.append(f"Sales dropped by {abs(pct):.1f}% today. Review operations to identify any bottlenecks.")
            else:
                insights.append("Not enough daily data to compute comparative trends.")
                
            # Fetch daily payment breakdown
            breakdown = manager.run_query("""
                SELECT payment_method, SUM(total_amount) 
                FROM orders 
                WHERE date(created_at) = (SELECT MAX(date(created_at)) FROM orders WHERE status != 'voided')
                AND status != 'voided'
                GROUP BY payment_method
            """)
            if breakdown:
                for row in breakdown:
                    if row[0]:
                        method = row[0].capitalize()
                        if method in payment_breakdown: payment_breakdown[method] = float(row[1])
                
        elif report_type == 'monthly':
            sales = manager.run_query("""
                SELECT strftime('%Y-%m', date) as month, SUM(daily_sales) 
                FROM sales GROUP BY month ORDER BY month DESC LIMIT 2
            """)
            if len(sales) >= 2:
                this_month, last_month = sales[0][1], sales[1][1]
                diff = this_month - last_month
                pct = (diff / last_month * 100) if last_month > 0 else 0
                if diff > 0:
                    insights.append(f"Excellent monthly trajectory! Revenue increased by {pct:.1f}% compared to last month.")
                    insights.append("Recommendation: Maintain stock of top-selling items to ride the momentum.")
                else:
                    insights.append(f"Monthly revenue is down {abs(pct):.1f}%. Consider running targeted promotions or refreshing the menu offerings.")
            else:
                insights.append("Building monthly momentum. Keep up the consistent service!")
                
            # Fetch monthly payment breakdown
            breakdown = manager.run_query("""
                SELECT payment_method, SUM(total_amount) 
                FROM orders 
                WHERE strftime('%Y-%m', created_at) = (SELECT MAX(strftime('%Y-%m', created_at)) FROM orders WHERE status != 'voided')
                AND status != 'voided'
                GROUP BY payment_method
            """)
            if breakdown:
                for row in breakdown:
                    if row[0]:
                        method = row[0].capitalize()
                        if method in payment_breakdown: payment_breakdown[method] = float(row[1])

        # 3. General AI tip
        import random
        tips = [
            "Tip: Engaging with customers directly can boost loyalty program signups.",
            "Tip: Highlighting side items during the checkout process can increase average order value.",
            "Tip: Keep an eye on ingredient expiry to minimize food waste.",
            "Tip: Consider offering a 'Chef's Special' to quickly move high-stock ingredients."
        ]
        insights.append(random.choice(tips))

        return {"status": "success", "remarks": insights, "payment_breakdown": payment_breakdown}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 7. ROUTE: Export inventory to CSV
@app.get("/export-csv")
def export_csv():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM ingredients", conn)
    conn.close()

    stream = io.StringIO()
    df.to_csv(stream, index=False)

    return StreamingResponse(
        io.BytesIO(stream.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=inventory_report.csv"}
    )

# 8.5 ROUTE: Export Database
@app.get("/export-db")
def export_db():
    return FileResponse(DB_PATH, media_type="application/octet-stream", filename="restaurant_backup.db")

# 9. ROUTE: Get Transactions
@app.get("/transactions")
def get_transactions():
    try:
        orders = manager.run_query("""
            SELECT o.id, o.total_amount, o.tax, o.discount, o.payment_method, o.status, o.created_at, c.name
            FROM orders o
            LEFT JOIN customers c ON o.customer_id = c.id
            ORDER BY o.id DESC LIMIT 100
        """)
        res = []
        for o in orders:
            items = manager.run_query("""
                SELECT oi.quantity, oi.price, COALESCE(m.name, 'Deleted Item')
                FROM order_items oi
                LEFT JOIN menu_items m ON oi.menu_item_id = m.id
                WHERE oi.order_id = ?
            """, (o[0],))
            res.append({
                "id": o[0], "total": o[1], "tax": o[2], "discount": o[3],
                "payment_method": o[4], "status": o[5], "created_at": o[6],
                "customer_name": o[7] or "Walk-in",
                "items": [{"qty": i[0], "price": i[1], "name": i[2]} for i in items]
            })
        return {"status": "success", "transactions": res}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# 10. ROUTE: Void Transaction & Refund
@app.post("/void-transaction/{order_id}")
def void_transaction(order_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("BEGIN")
        cursor.execute("SELECT total_amount, customer_id, status, date(created_at) FROM orders WHERE id = ?", (order_id,))
        order = cursor.fetchone()
        if not order: raise ValueError("Order not found")
        total_amount, customer_id, status, order_date = order
        
        if status == 'voided': raise ValueError("Order already voided")
        cursor.execute("UPDATE orders SET status = 'voided' WHERE id = ?", (order_id,))
        
        # Restore inventory
        cursor.execute("SELECT menu_item_id, quantity FROM order_items WHERE order_id = ?", (order_id,))
        for menu_item_id, order_qty in cursor.fetchall():
            cursor.execute("SELECT ingredient_id, quantity_needed FROM recipes WHERE menu_item_id = ?", (menu_item_id,))
            for ing_id, qty_needed in cursor.fetchall():
                cursor.execute("UPDATE ingredients SET stock = stock + ? WHERE id = ?", (qty_needed * order_qty, ing_id))
                
        # Reverse sales metrics
        cursor.execute("UPDATE sales SET daily_sales = daily_sales - ?, transactions = transactions - 1 WHERE date = ?", (total_amount, order_date))
        
        if customer_id:
            cursor.execute("UPDATE customers SET total_spent = total_spent - ?, points = points - ? WHERE id = ?", (total_amount, int(total_amount // 10), customer_id))
            
        conn.commit()
        return {"status": "success", "message": "Transaction voided and stock restored."}
    except Exception as e:
        conn.rollback()
        return {"status": "error", "message": str(e)}
    finally:
        conn.close()

# 8. ROUTE: Export sales to CSV
@app.get("/export-sales-csv")
def export_sales_csv():
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM sales ORDER BY date ASC", conn)
    conn.close()

    stream = io.StringIO()
    df.to_csv(stream, index=False)

    return StreamingResponse(
        io.BytesIO(stream.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=sales_report.csv"}
    )