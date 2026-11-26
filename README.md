# 🍽️ restEZ: Smart Restaurant Billing & Inventory Manager

**restEZ** is a lightweight, full-stack restaurant billing (POS) and inventory management application. It features a real-time billing interface, automated inventory tracking, and a built-in predictive analysis script to help restaurant managers anticipate stock demands and prevent food waste.


## 📂 Project Architecture & Files

Here is how the codebase is organized:

* **`index.html`**: The frontend user interface for the cashier to log sales and manage inventory.
* **`api.py`**: The backend API server that handles communication between the frontend interface and the database.
* **`inventory_manager.py`**: Core Python logic managing stock updates, depletion, and low-inventory threshold triggers.
* **`check_predict_api.py`**: The analytical module designed to run demand forecasting calculations based on historical transaction trends.
* **`database_setup.py` & `seed_database.py`**: Python scripts used to initialize the database schema and populate it with realistic mock starter data.
* **`restaurant.db`**: The local SQLite relational database storing all menu items, current inventory levels, and transaction histories.
* **`launch_app.bat` & `launch_app.ps1`**: Convenient double-click startup scripts to launch both the backend server and frontend GUI instantly on Windows.


## ⚙️ How It Works


[ Cashier POS UI ] ──────> [ api.py (Backend API) ] ──────> [ restaurant.db ]
(index.html)                                                 (SQLite)
│
▼
[ check_predict_api.py ]
(Predictive Analytics)


1. **Transaction & Depletion**: When an item is sold on the frontend POS screen (`index.html`), a secure API call hits `api.py`. The system immediately logs the transaction and subtracts the exact ingredient amounts from `restaurant.db`.
2. **Restock Alerts**: `inventory_manager.py` constantly monitors current stock levels against a safe baseline, warning the manager if ingredients are running critically low.
3. **Smart Forecasting**: The analytics module (`check_predict_api.py`) evaluates historical sales patterns over time to forecast future ingredient demands, taking the guesswork out of vendor ordering.


## 🚀 Quick Setup & Run

### 1. Set Up Your Environment
Ensure you have your python virtual environment activated:
```bash
conda activate billing_env


### 2. Initialize the Database

Before running the app for the first time, build and seed your local database:

bash
python database_setup.py
python seed_database.py


### 3. Launch the App

Simply run the batch startup script to boot the API and launch the GUI interface:

bash
./launch_app.bat


*(Or run `python api.py` to start the backend server manually.)*


## 🛠️ Tech Stack

* **Frontend**: HTML5, CSS3, JavaScript (Fetch API)
* **Backend**: Python (FastAPI / Uvicorn ASGI server)
* **Database**: SQLite (`restaurant.db`)
* **Developer Tools**: Anaconda, Git, VS Code


```
