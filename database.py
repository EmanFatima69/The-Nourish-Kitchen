"""SQLite database and CSV loading operations."""
import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Optional

import pandas as pd

from validation import RecipeModel

BASE_DIR = Path(__file__).resolve().parent
DATABASE_NAME = str(BASE_DIR / "recipes.db")
CSV_FILE = str(BASE_DIR / "etl_recipes.csv")
REJECTED_FILE = str(BASE_DIR / "rejected.csv")

# Establish a connection to the SQLite database.
# This connection is used to execute database operations
def get_connection(database_name: str = DATABASE_NAME) -> sqlite3.Connection:
    connection = sqlite3.connect(database_name)
    connection.row_factory = sqlite3.Row
    return connection

# Create the required database table if it does not already exist.
# This ensures the database structure is available before storing recipes.
def initialize_database(database_name: str = DATABASE_NAME) -> None:
    recipes_query = """
    CREATE TABLE IF NOT EXISTS recipes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        spoonacular_id INTEGER UNIQUE,
        title TEXT NOT NULL,
        ready_in_minutes INTEGER,
        servings INTEGER,
        calories REAL,
        protein REAL,
        fat REAL,
        carbs REAL,
        cuisines TEXT,
        ingredients TEXT,
        instructions TEXT,
        image_url TEXT,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """
    # Every record received from the API is kept here before cleaning.
    raw_query = """
    CREATE TABLE IF NOT EXISTS raw_searches (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        record TEXT NOT NULL,
        searched_at TEXT DEFAULT CURRENT_TIMESTAMP
    )
    """
    with get_connection(database_name) as connection:
        connection.execute(recipes_query)
        connection.execute(raw_query)
        # Fill the empty cuisine of recipes that were saved earlier.
        connection.execute(
            "UPDATE recipes SET cuisines = 'Not specified' "
            "WHERE cuisines IS NULL OR TRIM(cuisines) = '' OR lower(cuisines) = 'not specified'"
        )

# Insert recipe information into the database.
# Parameterized queries help safely pass recipe values to SQLite
def log_raw_record(record: dict[str, Any], database_name: str = DATABASE_NAME) -> None:
    with get_connection(database_name) as connection:
        connection.execute(
            "INSERT INTO raw_searches (record) VALUES (?)",
            (json.dumps(record, default=str),),
        )


def load_raw_records(database_name: str = DATABASE_NAME) -> pd.DataFrame:
    with get_connection(database_name) as connection:
        rows = connection.execute("SELECT record FROM raw_searches ORDER BY id").fetchall()
    return pd.DataFrame([json.loads(row["record"]) for row in rows])


def find_recipe(spoonacular_id: Optional[int], title: str,
                database_name: str = DATABASE_NAME) -> Optional[int]:
    """Return the database ID if this recipe is already saved."""
    with get_connection(database_name) as connection:
        if spoonacular_id is not None:                 # Retrieve stored recipe records from the database
                                                       # for displaying or further processing.
            row = connection.execute(
                "SELECT id FROM recipes WHERE spoonacular_id = ?", (spoonacular_id,)
            ).fetchone()
        else:
            row = connection.execute(
                "SELECT id FROM recipes WHERE lower(title) = lower(?)", (title,)
            ).fetchone()
    return int(row["id"]) if row else None


def save_recipe(recipe: RecipeModel, database_name: str = DATABASE_NAME) -> tuple[int, bool]:
    """Insert a new recipe. A duplicate is not saved and not updated.

    Returns (database ID, True if a new row was inserted).
    """
    existing_id = find_recipe(recipe.spoonacular_id, recipe.title, database_name)
    if existing_id is not None:
        return existing_id, False

    values = recipe.model_dump()
    columns = ", ".join(values.keys())
    placeholders = ", ".join(["?"] * len(values))
    query = f"INSERT INTO recipes ({columns}) VALUES ({placeholders})"
    with get_connection(database_name) as connection:
        cursor = connection.execute(query, tuple(values.values()))
        return int(cursor.lastrowid), True


def write_csv(data: pd.DataFrame, csv_path: str = CSV_FILE) -> int:
    """Rewrite the CSV so it matches the database exactly. Return the reloaded row count.

    `index=False` prevents pandas from writing its row index as an extra column.
    The file is overwritten (never appended), so reruns add no duplicates and
    deleted recipes also disappear from the CSV.
    """
    data.to_csv(csv_path, index=False)
    return len(pd.read_csv(csv_path))


def load_csv(csv_path: str = CSV_FILE) -> pd.DataFrame:
    """Reload the ETL CSV file with pandas."""
    if not os.path.exists(csv_path) or os.path.getsize(csv_path) == 0:
        return pd.DataFrame()
    return pd.read_csv(csv_path)


def save_rejected(record: dict[str, Any], reason: str, csv_path: str = REJECTED_FILE) -> None:
    """Keep a rejected record with the reason, without repeating the same one."""
    new_row = pd.DataFrame([{
        "spoonacular_id": record.get("spoonacular_id"),
        "title": record.get("title"),
        "reason": reason,
        "record": json.dumps(record, default=str),
    }])
    existing = load_csv(csv_path)
    combined = new_row if existing.empty else pd.concat([existing, new_row], ignore_index=True)
    combined = combined[~combined["record"].duplicated(keep="last")]
    combined.to_csv(csv_path, index=False)


def load_recipes(database_name: str = DATABASE_NAME) -> pd.DataFrame:
    with get_connection(database_name) as connection:
        return pd.read_sql_query("SELECT * FROM recipes ORDER BY created_at DESC", connection)


def delete_recipe(recipe_id: int, database_name: str = DATABASE_NAME) -> None:
    with get_connection(database_name) as connection:
        connection.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
