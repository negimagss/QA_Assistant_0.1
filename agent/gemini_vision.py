"""
Gemini Vision — one job only: verify that an action succeeded.

verify(screenshot, expected) → {ok, observation}

The LLM is no longer asked "where is the element?" — Playwright's AX tree handles that.
Gemini only looks at a screenshot and says "yes the action worked" or "no, here's what I see".
"""
from __future__ import annotations
import os
import json
import re
import time
from pathlib import Path

from google import genai
from PIL import Image
from dotenv import load_dotenv

load_dotenv()


def _client():
    return genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def _call(prompt: str, image: Image.Image | None = None, retries: int = 3) -> str:
    client = _client()
    contents = [prompt, image] if image else [prompt]
    for attempt in range(retries):
        try:
            resp = client.models.generate_content(
                model="gemini-2.0-flash",
                contents=contents,
            )
            return resp.text.strip()
        except Exception as e:
            if "429" in str(e) and attempt < retries - 1:
                wait = 15 * (attempt + 1)
                print(f"  ⏳ Rate limited — waiting {wait}s")
                time.sleep(wait)
            else:
                raise


def _parse_json(text: str) -> dict:
    text = re.sub(r"```json\s*", "", text)
    text = re.sub(r"```\s*", "", text).strip()
    start, end = text.find("{"), text.rfind("}") + 1
    if start == -1:
        return {}
    try:
        return json.loads(text[start:end])
    except json.JSONDecodeError:
        return {}


def verify(screenshot_path: str, expected: str, fail_looks_like: str = "") -> dict:
    """
    Look at a screenshot and confirm whether the expected state is visible.

    expected        — e.g. "page shows inventory products grid"
    fail_looks_like — e.g. "error message or login form still visible"

    Returns: {"ok": bool, "observation": str, "page_type": str}
    """
    image = Image.open(screenshot_path)
    prompt = f"""Look at this browser screenshot.

I expected to see: {expected}
{f"If it failed it would look like: {fail_looks_like}" if fail_looks_like else ""}

Describe what you actually see and whether the expectation was met.

Return ONLY valid JSON:
{{
  "ok": true,
  "observation": "brief description of what is visible",
  "page_type": "login | inventory | cart | checkout | other"
}}"""

    raw = _call(prompt, image)
    result = _parse_json(raw)
    result.setdefault("ok", False)
    result.setdefault("observation", "could not verify")
    result.setdefault("page_type", "unknown")
    return result
