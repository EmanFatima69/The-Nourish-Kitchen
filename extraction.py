"""Extract recipe data from the Spoonacular API with explicit HTTP handling."""
import re
import time
from typing import Any, Optional

import requests
import streamlit as st

from settings import get_settings


class SpoonacularAPIError(Exception):
    """An API error that retains the HTTP status code and endpoint."""

    def __init__(self, status_code: int, endpoint: str, message: str):
        self.status_code = status_code
        self.endpoint = endpoint
        super().__init__(f"HTTP {status_code} from {endpoint}: {message}")


def clean_html_text(raw_text: Optional[str]) -> str:
    """Remove HTML tags and normalize whitespace in recipe instructions."""
    if not raw_text:
        return ""
    text = re.sub(r"<[^>]*>", " ", str(raw_text))
    return re.sub(r"\s+", " ", text).strip()


def _request_json(url: str, params: dict[str, Any], retries: int,
                  timeout: int) -> dict[str, Any]:
    """Send a GET request and handle common API/network status codes."""
    for attempt in range(retries):
        try:
            response = requests.get(url, params=params, timeout=timeout)
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                if attempt < retries - 1:
                    try:
                        wait_seconds = min(float(retry_after), 30) if retry_after else attempt + 2
                    except ValueError:
                        wait_seconds = attempt + 2
                    time.sleep(wait_seconds)
                    continue
                raise SpoonacularAPIError(429, url, "Rate limit exceeded. Please wait before trying again.")
            if response.status_code == 500:
                if attempt < retries - 1:
                    time.sleep(attempt + 1)
                    continue
                raise SpoonacularAPIError(500, url, "The Spoonacular server encountered an error. Try again later.")
            if response.status_code in (401, 402):
                message = "Invalid API key." if response.status_code == 401 else "API quota or plan limit reached."
                raise SpoonacularAPIError(response.status_code, url, message)
            if response.status_code == 404:
                raise SpoonacularAPIError(404, url, "The requested resource was not found.")
            if response.status_code >= 400:
                raise SpoonacularAPIError(response.status_code, url, response.text[:250] or "Request failed.")
            return response.json()
        except SpoonacularAPIError:
            raise
        except requests.exceptions.Timeout as error:
            if attempt == retries - 1:
                raise SpoonacularAPIError(0, url, "Request timed out after repeated attempts.") from error
            time.sleep(attempt + 1)
        except requests.exceptions.RequestException as error:
            if attempt == retries - 1:
                raise SpoonacularAPIError(0, url, str(error)) from error
            time.sleep(attempt + 1)
        except ValueError as error:
            raise SpoonacularAPIError(0, url, "The API returned invalid JSON.") from error
    raise SpoonacularAPIError(0, url, "Request could not be completed.")


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_spoonacular_recipe(dish_name: str, api_key: str,
                             retries: int | None = None) -> Optional[dict[str, Any]]:
    """Search for a recipe, then fetch its details and nutrition.

    Search endpoint parameters: query, number, and apiKey.
    Information endpoint parameters: includeNutrition and apiKey.
    """
    if not dish_name or not dish_name.strip():
        raise ValueError("Please enter a recipe name.")
    if not api_key:
        raise ValueError("SPOONACULAR_API_KEY is missing. Add it to .env or Streamlit secrets.")

    settings = get_settings()
    retry_count = retries or settings.api_retries
    search_url = "https://api.spoonacular.com/recipes/complexSearch"
    search_params = {"query": dish_name.strip(), "number": 1, "apiKey": api_key}
    search_data = _request_json(search_url, search_params, retry_count, settings.request_timeout)
    results = search_data.get("results", [])
    if not results:
        return None

    recipe_id = results[0].get("id")
    if not recipe_id:
        return None

    details_url = f"https://api.spoonacular.com/recipes/{recipe_id}/information"
    details_params = {"includeNutrition": "true", "apiKey": api_key}
    return _request_json(details_url, details_params, retry_count, settings.request_timeout)
