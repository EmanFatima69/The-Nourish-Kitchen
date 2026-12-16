"""Extract recipe data from the Spoonacular API with explicit HTTP handling."""
import re
import time
from difflib import SequenceMatcher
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


def is_valid_dish_name(dish_name: str) -> bool:
    """Allow letters, numbers, spaces, hyphens and apostrophes, with at least 3 letters."""
    name = (dish_name or "").strip()
    allowed = all(char.isalnum() or char in " -'\u2019" for char in name)
    return allowed and sum(char.isalpha() for char in name) >= 3


# Words that describe a dish but do not name it.
DESCRIPTIVE_WORDS = {
    "spicy", "easy", "quick", "simple", "homemade", "best", "healthy", "delicious",
    "tasty", "fresh", "recipe", "style", "with", "and", "the", "of",
}


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.lower().replace("'", "").replace("\u2019", ""))


def _main_words(dish_name: str) -> list[str]:
    words = _words(dish_name)
    return [word for word in words if word not in DESCRIPTIVE_WORDS] or words


def match_score(dish_name: str, title: str) -> tuple[int, int, int]:
    """Score how close a title is to the search (small typos allowed).

    Returns (main words found, dish name found, all words found). The first
    number must be at least 1 for the recipe to be accepted.
    """
    found = _words(title or "")

    def present(word: str) -> bool:
        return any(SequenceMatcher(None, word, other).ratio() >= 0.8 for other in found)

    main = _main_words(dish_name)
    if not main:
        return (0, 0, 0)
    main_found = sum(present(word) for word in main)
    if "".join(main) in "".join(found):
        main_found = len(main)
    return (main_found, int(present(main[-1])), sum(present(w) for w in _words(dish_name)))


def best_match(dish_name: str, results: list[dict[str, Any]]) -> Optional[dict[str, Any]]:
    """Return the closest result, or None if no main word matches any title."""
    scored = [(match_score(dish_name, item.get("title", "")), item)
              for item in results if item.get("id")]
    scored = [pair for pair in scored if pair[0][0] > 0]
    return max(scored, key=lambda pair: pair[0])[1] if scored else None


def _request_json(url: str, params: dict[str, Any], retries: int,
                  timeout: int) -> tuple[dict[str, Any], int]:
    """Send a GET request. Return the JSON body and the HTTP status code."""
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
            return response.json(), response.status_code
        except SpoonacularAPIError:
            raise
        except requests.exceptions.Timeout as error:
            if attempt == retries - 1:
                raise SpoonacularAPIError(0, url, "Request timed out after repeated attempts.") from error
            time.sleep(attempt + 1)
        except ValueError as error:
            raise SpoonacularAPIError(0, url, "The API returned invalid JSON.") from error
        except requests.exceptions.RequestException as error:
            if attempt == retries - 1:
                raise SpoonacularAPIError(0, url, str(error)) from error
            time.sleep(attempt + 1)
    raise SpoonacularAPIError(0, url, "Request could not be completed.")


@st.cache_data(ttl=3600, show_spinner=False)
def _cached_fetch(dish_name: str, api_key: str, retries: int, timeout: int) -> dict[str, Any]:
    """Call both endpoints. The result is cached for 1 hour to save API quota."""
    search_url = "https://api.spoonacular.com/recipes/complexSearch"
    result = {"data": None, "search_status": None, "details_status": None, "fetched_at": time.time()}

    # Try the full name first. If nothing matches, try its main words one by one.
    queries = [dish_name]
    main = _main_words(dish_name)
    if len(main) > 1:
        queries += [main[-1], main[0]]

    match = None
    for query in queries:
        search_params = {"query": query, "number": 10, "apiKey": api_key}
        search_data, result["search_status"] = _request_json(search_url, search_params, retries, timeout)
        match = best_match(dish_name, search_data.get("results", []))
        if match:
            break
    if match is None:
        return result

    details_url = f"https://api.spoonacular.com/recipes/{match['id']}/information"
    details_params = {"includeNutrition": "true", "apiKey": api_key}
    result["data"], result["details_status"] = _request_json(details_url, details_params, retries, timeout)
    return result


def fetch_spoonacular_recipe(dish_name: str, api_key: str,
                             retries: int | None = None) -> dict[str, Any]:
    """Search for a recipe and report status codes and whether the cache was used.

    Search endpoint parameters: query, number, and apiKey.
    Information endpoint parameters: includeNutrition and apiKey.
    """
    if not dish_name or not dish_name.strip():
        raise ValueError("Please enter a recipe name.")
    if not is_valid_dish_name(dish_name):
        raise ValueError("Recipe name can only contain letters, numbers, spaces, - and '.")
    if not api_key:
        raise ValueError("SPOONACULAR_API_KEY is missing. Add it to .env or Streamlit secrets.")

    settings = get_settings()
    started_at = time.time()
    result = _cached_fetch(dish_name.strip().lower(), api_key,
                           retries or settings.api_retries, settings.request_timeout)
    # A result fetched before this request started must have come from the cache.
    result["from_cache"] = result["fetched_at"] < started_at
    return result