"""SQLite database and idempotent CSV loading operations."""
import os
import sqlite3
from typing import Optional

import pandas as pd

from validation import RecipeModel
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_NAME = str(BASE_DIR / "recipes.db")


def get_connection(database_name: str = DATABASE_NAME) -> sqlite3.Connection:
    connection = sqlite3.connect(database_name)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database(database_name: str = DATABASE_NAME) -> None:
    query = """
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
    with get_connection(database_name) as connection:
        connection.execute(query)


def save_recipe(recipe: RecipeModel, database_name: str = DATABASE_NAME) -> tuple[int, bool]:
    """Insert a new recipe; update it if the Spoonacular ID already exists."""
    values = recipe.model_dump()
    columns = ", ".join(values.keys())
    placeholders = ", ".join(["?"] * len(values))
    update_fields = ", ".join(
        f"{column}=excluded.{column}" for column in values if column != "spoonacular_id"
    )
    query = f"""INSERT INTO recipes ({columns}) VALUES ({placeholders})
    ON CONFLICT(spoonacular_id) DO UPDATE SET {update_fields}"""
    with get_connection(database_name) as connection:
        existing = None
        if recipe.spoonacular_id is not None:
            existing = connection.execute(
                "SELECT id FROM recipes WHERE spoonacular_id = ?", (recipe.spoonacular_id,)
            ).fetchone()
        cursor = connection.execute(query, tuple(values.values()))
        if existing:
            return int(existing["id"]), False
        return int(cursor.lastrowid), True


def upsert_csv(data: pd.DataFrame, csv_path: str = "etl_recipes.csv") -> dict[str, int]:
    """Reload existing CSV, merge by Spoonacular ID, and rewrite without duplicates.

    `index=False` prevents pandas from writing its row index as an extra column.
    Rewriting the merged dataset (rather than blindly appending) makes reruns safe.
    """
    new_rows = data.copy()
    if os.path.exists(csv_path) and os.path.getsize(csv_path) > 0:
        existing = pd.read_csv(csv_path)
        combined = pd.concat([existing, new_rows], ignore_index=True)
    else:
        combined = new_rows

    before_deduplication = len(combined)
    key = "spoonacular_id" if "spoonacular_id" in combined.columns and combined["spoonacular_id"].notna().any() else "title"
    combined = combined.drop_duplicates(subset=[key], keep="last")
    combined.to_csv(csv_path, index=False)
    reloaded = pd.read_csv(csv_path)
    return {
        "rows_before_deduplication": before_deduplication,
        "rows_saved": len(reloaded),
        "duplicates_prevented": before_deduplication - len(reloaded),
    }


def load_csv(csv_path: str = "etl_recipes.csv") -> pd.DataFrame:
    """Reload the ETL CSV file with pandas."""
    if not os.path.exists(csv_path):
        return pd.DataFrame()
    return pd.read_csv(csv_path)


def load_recipes(database_name: str = DATABASE_NAME) -> pd.DataFrame:
    with get_connection(database_name) as connection:
        return pd.read_sql_query("SELECT * FROM recipes ORDER BY created_at DESC", connection)


def delete_recipe(recipe_id: int, database_name: str = DATABASE_NAME) -> None:
    with get_connection(database_name) as connection:
        connection.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
