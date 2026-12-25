"""Run Extract, Pandas Transform, Pydantic Validate, and Load stages."""
import os
import time
from typing import Any, Optional

import pandas as pd
from dotenv import load_dotenv
from pydantic import ValidationError

from database import (
    CSV_FILE,
    initialize_database,
    load_raw_records,
    load_recipes,
    log_raw_record,
    save_recipe,
    save_rejected,
    write_csv,
)
from extraction import fetch_spoonacular_recipe
from settings import get_settings
from validation import RecipeModel, recipe_to_record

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

        # Remove duplicates using Spoonacular IDs where available.
    duplicates_removed = 0
    
    if "spoonacular_id" in cleaned.columns:
        has_id = cleaned["spoonacular_id"].notna()
    
        # Keep the last occurrence of each valid Spoonacular ID.
        with_id = cleaned[has_id].drop_duplicates(
            subset=["spoonacular_id"], keep="last"
        )
    
        # For recipes without an ID, use the title to identify duplicates.
        without_id = cleaned[~has_id].drop_duplicates(
            subset=["title"], keep="last"
        )
    
        duplicates_removed = (
            len(cleaned) - len(with_id) - len(without_id)
        )
    
        # Combine both groups and reset the index.
        cleaned = pd.concat(
            [with_id, without_id], ignore_index=True
        )
    else:
        # If the ID column is unavailable, use recipe titles.
        duplicates_removed = cleaned.duplicated(
            subset=["title"], keep="last"
        ).sum()
    
        cleaned = cleaned.drop_duplicates(
            subset=["title"], keep="last"
        )

    for column in ["cuisines", "ingredients", "instructions", "image_url"]:
        if column in cleaned.columns:
            cleaned[column] = cleaned[column].fillna("").astype(str)

    if "cuisines" in cleaned.columns:
        cleaned["cuisines"] = cleaned["cuisines"].replace(
            {"": "Not specified", "not specified": "Not specified"}
        )

    report = {
        "rows_before": before_count,
        "rows_after": len(cleaned),
        "rows_removed": before_count - len(cleaned),
        "duplicates_removed": duplicates_removed,
        "missing_optional_values_preserved": True,
        "numeric_columns_converted": [c for c in NUMERIC_COLUMNS if c in cleaned.columns],
    }
    return cleaned.reset_index(drop=True), report


def _is_blank(value: Any) -> bool:
    return value is None or value == "" or (isinstance(value, float) and pd.isna(value))


def check_record(record: dict[str, Any]) -> tuple[Optional[RecipeModel], str]:
    """Transform one record with pandas, then validate it with Pydantic.

    Returns (model, "") for a good record, or (None, reason) for a bad one.
    """
    # pandas would silently turn text such as "abc" into NaN, so report it first.
    problems = [
        f"{column}: '{record.get(column)}' is not a number"
        for column in NUMERIC_COLUMNS
        if not _is_blank(record.get(column))
        and pd.isna(pd.to_numeric(record.get(column), errors="coerce"))
    ]
    if _is_blank(record.get("title")) or not str(record.get("title")).strip():
        problems.append("title: must not be empty")

    try:
        if not problems:
            transformed, _ = transform_recipes(pd.DataFrame([record]))
            row = transformed.iloc[0].to_dict()
        else:
            # Still check the other fields, so every broken constraint is listed.
            row = {**record, "title": record.get("title") or "missing"}
            for column in NUMERIC_COLUMNS:
                if pd.isna(pd.to_numeric(row.get(column), errors="coerce")):
                    row[column] = None
        clean_row = {key: None if _is_blank(value) and key in NUMERIC_COLUMNS else value
                     for key, value in row.items()}
        model = RecipeModel.model_validate(clean_row)
    except ValidationError as error:
        problems += [f"{item['loc'][0]}: {item['msg']}" for item in error.errors()]
        return None, "; ".join(problems)

    if problems:
        return None, "; ".join(problems)
    return model, ""


def build_cleaning_report() -> Optional[dict[str, Any]]:
    """Clean the whole raw search log and report what changed."""
    raw = load_raw_records()
    if raw.empty:
        return None

    checks = [check_record(record) for record in raw.to_dict("records")]
    valid_mask = [model is not None for model, _ in checks]
    cleaned, transform_report = transform_recipes(raw[valid_mask])

    missing = pd.DataFrame({
        "column": raw.columns,
        "missing_before": [int((raw[c].isna() | raw[c].eq("")).sum()) for c in raw.columns],
        "missing_after": [
            int((cleaned[c].isna() | cleaned[c].eq("")).fillna(True).sum()) for c in raw.columns
        ],
        "type_before": [str(raw[c].dtype) for c in raw.columns],
        "type_after": [str(cleaned[c].dtype) for c in raw.columns],
    })
    return {
        "rows_before": len(raw),
        "rejected": valid_mask.count(False),
        "duplicates_removed": transform_report["duplicates_removed"],
        "rows_after": len(cleaned),
        "columns": missing,
        "raw": raw,
        "cleaned": cleaned,
    }


def sync_csv_from_database() -> dict[str, int]:
    """Make the ETL CSV match the recipes saved in SQLite."""
    cleaned_recipes, _ = transform_recipes(load_recipes())
    return {"rows_saved": write_csv(cleaned_recipes, CSV_FILE)}


def run_etl(dish_name: str, api_key: str | None = None) -> dict[str, Any]:
    """Extract one recipe, transform with pandas, validate, then load to SQLite + CSV."""
    load_dotenv()
    settings = get_settings()
    active_api_key = api_key or settings.spoonacular_api_key or os.getenv("SPOONACULAR_API_KEY")
    if not active_api_key:
        raise ValueError("SPOONACULAR_API_KEY is missing. Add it to .env, Streamlit secrets, or enter your key.")

    start_time = time.time()
    initialize_database()
    response = fetch_spoonacular_recipe(dish_name, active_api_key)
    result = {
        "search_status": response["search_status"],
        "details_status": response["details_status"],
        "from_cache": response["from_cache"],
    }
    raw_data = response["data"]
    if raw_data is None:
        return {**result, "status": "not_found"}

    try:
        record = recipe_to_record(raw_data)
    except (AttributeError, TypeError, KeyError) as error:
        record = {"spoonacular_id": raw_data.get("id"), "title": raw_data.get("title")}
        reason = f"Unexpected API data structure: {error}"
        log_raw_record(record)
        save_rejected(record, reason)
        return {**result, "status": "rejected", "record": record, "reason": reason}

    log_raw_record(record)
    recipe, reason = check_record(record)
    if recipe is None:
        save_rejected(record, reason)
        return {**result, "status": "rejected", "record": record, "reason": reason}

    database_id, inserted = save_recipe(recipe)
    csv_report = sync_csv_from_database()

    return {
        **result,
        "status": "success" if inserted else "duplicate",
        "recipe": recipe,
        "database_id": database_id,
        "elapsed_seconds": round(time.time() - start_time, 2),
        "csv_report": csv_report,
    }
