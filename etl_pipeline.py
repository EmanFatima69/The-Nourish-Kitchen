"""Run Extract, Pandas Transform, Pydantic Validate, and Load stages."""
import os
import time
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv

from database import initialize_database, save_recipe, upsert_csv, load_recipes
from extraction import fetch_spoonacular_recipe
from settings import get_settings
from validation import RecipeModel, recipe_to_record

BASE_DIR = Path(__file__).resolve().parent
CSV_FILE = str(BASE_DIR / "etl_recipes.csv")
NUMERIC_COLUMNS = ["spoonacular_id", "ready_in_minutes", "servings", "calories", "protein", "fat", "carbs"]


def transform_recipes(data: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Clean a recipe DataFrame and report row counts and cleaning actions.

    Missing optional nutrition values are retained as NaN, not replaced by zero,
    because zero would incorrectly imply a measured zero-nutrient value.
    Rows without a usable title are removed. Duplicate recipes are identified
    by Spoonacular ID (or normalized title when the ID is unavailable).
    """
    before_count = len(data)
    cleaned = data.copy()
    cleaned.columns = [str(column).strip() for column in cleaned.columns]

    for column in NUMERIC_COLUMNS:
        if column in cleaned.columns:
            cleaned[column] = pd.to_numeric(cleaned[column], errors="coerce")

    if "title" in cleaned.columns:
        cleaned["title"] = cleaned["title"].astype("string").str.strip()
        cleaned = cleaned[cleaned["title"].notna() & cleaned["title"].ne("")]

    duplicate_subset = ["spoonacular_id"] if "spoonacular_id" in cleaned.columns and cleaned["spoonacular_id"].notna().any() else ["title"]
    duplicate_subset = [column for column in duplicate_subset if column in cleaned.columns]
    duplicates_removed = 0
    if duplicate_subset:
        duplicate_mask = cleaned.duplicated(subset=duplicate_subset, keep="last")
        duplicates_removed = int(duplicate_mask.sum())
        cleaned = cleaned.loc[~duplicate_mask].copy()

    for column in ["cuisines", "ingredients", "instructions", "image_url"]:
        if column in cleaned.columns:
            cleaned[column] = cleaned[column].fillna("").astype(str)

    report = {
        "rows_before": before_count,
        "rows_after": len(cleaned),
        "rows_removed": before_count - len(cleaned),
        "duplicates_removed": duplicates_removed,
        "missing_optional_values_preserved": True,
        "numeric_columns_converted": [c for c in NUMERIC_COLUMNS if c in cleaned.columns],
    }
    return cleaned.reset_index(drop=True), report

def sync_csv_from_database():
    """Synchronize all saved SQLite recipes into the ETL CSV."""
    all_recipes = load_recipes()

    cleaned_recipes, transform_report = transform_recipes(all_recipes)

    if cleaned_recipes.empty:
        return {
            "rows_before_deduplication": 0,
            "rows_saved": 0,
            "duplicates_prevented": 0
        }, transform_report

    csv_report = upsert_csv(cleaned_recipes, CSV_FILE)

    return csv_report, transform_report


def run_etl(dish_name: str, api_key: str | None = None) -> dict[str, Any]:
    """Extract one recipe, transform with pandas, validate, then load to SQLite + CSV."""
    load_dotenv()
    settings = get_settings()
    active_api_key = api_key or settings.spoonacular_api_key or os.getenv("SPOONACULAR_API_KEY")
    if not active_api_key:
        raise ValueError("SPOONACULAR_API_KEY is missing. Add it to .env, Streamlit secrets, or enter your key.")

    start_time = time.time()
    initialize_database()
    raw_data = fetch_spoonacular_recipe(dish_name, active_api_key)
    if raw_data is None:
        return {"status": "not_found", "message": "No matching recipe was found."}

    # Flatten the nested API response, then perform the pandas transformation
    # before Pydantic validation so the stages are genuinely ordered ETL.
    candidate_frame = pd.DataFrame([recipe_to_record(raw_data)])
    transformed, transform_report = transform_recipes(candidate_frame)
    if transformed.empty:
        raise ValueError("The recipe was removed during transformation because its title was missing.")

    recipe = RecipeModel.model_validate(transformed.iloc[0].where(pd.notna(transformed.iloc[0]), None).to_dict())
    database_id, inserted = save_recipe(recipe)
    csv_report, csv_transform_report = sync_csv_from_database()
    elapsed_time = round(time.time() - start_time, 2)

    return {
        "status": "success",
        "recipe": recipe,
        "database_id": database_id,
        "inserted": inserted,
        "elapsed_seconds": elapsed_time,
        "transform_report": transform_report,
        "csv_report": csv_report,
        "csv_file": CSV_FILE,
    }
