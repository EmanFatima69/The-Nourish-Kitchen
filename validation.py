"""Validate and transform raw Spoonacular recipe data with Pydantic."""
import re
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from extraction import clean_html_text


class RecipeModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    spoonacular_id: Optional[int] = Field(default=None, gt=0)
    title: str = Field(min_length=1, max_length=300)
    ready_in_minutes: Optional[int] = Field(default=None, ge=0)
    servings: Optional[int] = Field(default=None, ge=1)
    calories: Optional[float] = Field(default=None, ge=0)
    protein: Optional[float] = Field(default=None, ge=0)
    fat: Optional[float] = Field(default=None, ge=0)
    carbs: Optional[float] = Field(default=None, ge=0)
    cuisines: str = ""
    ingredients: str = ""
    instructions: str = ""
    image_url: str = ""

    @field_validator("calories", "protein", "fat", "carbs", mode="before")
    @classmethod
    def convert_nutrients(cls, value: Any) -> Optional[float]:
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)):
            return float(value)
        match = re.search(r"-?\d+(?:\.\d+)?", str(value))
        return float(match.group()) if match else None


def recipe_to_record(data: dict[str, Any]) -> dict[str, Any]:
    """Flatten the nested API response into a plain record before validation."""
    nutrient_values = {
        item.get("name"): item.get("amount")
        for item in data.get("nutrition", {}).get("nutrients", [])
        if item.get("name")
    }
    ingredient_names = [
        item.get("original") or item.get("name", "")
        for item in data.get("extendedIngredients", [])
    ]
    return {
        "spoonacular_id": data.get("id"),
        "title": data.get("title"),
        "ready_in_minutes": data.get("readyInMinutes"),
        "servings": data.get("servings"),
        "calories": nutrient_values.get("Calories"),
        "protein": nutrient_values.get("Protein"),
        "fat": nutrient_values.get("Fat"),
        "carbs": nutrient_values.get("Carbohydrates"),
        "cuisines": ", ".join(data.get("cuisines") or []) or "not specified",
        "ingredients": "\n".join(name for name in ingredient_names if name),
        "instructions": clean_html_text(data.get("instructions")),
        "image_url": data.get("image") or "",
    }


def recipe_to_model(data: dict[str, Any]) -> RecipeModel:
    """Flatten and validate the nested API response."""
    return RecipeModel.model_validate(recipe_to_record(data))


def demonstrate_invalid_record() -> tuple[bool, str]:
    """Return a deliberate validation failure for the viva demonstration."""
    invalid_data = {
        "spoonacular_id": 123456,
        "title": "",             # Violates min_length=1
        "servings": 0,            # Violates ge=1
        "calories": -25,          # Violates ge=0
    }
    try:
        RecipeModel.model_validate(invalid_data)
        return False, "The sample record unexpectedly passed validation."
    except ValidationError as error:
        return True, str(error)
