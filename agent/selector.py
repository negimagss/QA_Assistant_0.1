"""
Selector — AI reads the element map + task context → picks one action.

One job: given what's on the page right now and what step we're on,
return the exact xpath to act on and what to do.

No guardrails. No coordinate guessing. Just pick from the list.
"""
from __future__ import annotations
import os, json, re, time
from google import genai
from dotenv import load_dotenv

load_dotenv()

_PROMPT = """\
You are a browser automation agent. Your job is to decide the NEXT SINGLE ACTION.

OVERALL TASK:
{task}

WHAT HAS BEEN DONE SO FAR:
{history}

CURRENT URL: {url}
CURRENT CART COUNT: {cart_count} items

ACTIONABLE ELEMENTS ON THIS PAGE (each line has label and its xpath):
{elements}

---
CRITICAL RULES:
- You MUST copy the xpath EXACTLY as shown in the list above. Do NOT invent or modify xpaths.
- If the element you need is not in the list, use action="error" and explain.

Choose ONE action:
  navigate  — go to a URL (no element needed)
  fill      — type text into a textfield
  click     — click a button, link, checkbox
  done      — the overall task is fully complete
  error     — element not found or cannot proceed

Return ONLY valid JSON:
{{
  "action": "navigate | fill | click | done | error",
  "xpath": "<copy xpath exactly from the list — omit for navigate/done/error>",
  "value": "<text to type for fill, or full URL for navigate>",
  "reasoning": "<one sentence>"
}}
"""


def _client():
    return genai.Client(api_key=os.getenv("GEMINI_API_KEY"))


def _parse(text: str) -> dict:
    text = re.sub(r"```json\s*", "", text)
    text = re.sub(r"```\s*", "", text).strip()
    s, e = text.find("{"), text.rfind("}") + 1
    if s == -1:
        return {}
    try:
        return json.loads(text[s:e])
    except Exception:
        return {}


def pick(task: str, url: str, elements: str, history: list[str], cart_count: str = "0") -> dict:
    """
    Ask AI which element to act on and what to do.

    Returns:
      {"action": "fill|click|navigate|done|error", "xpath": "...", "value": "...", "reasoning": "..."}
    """
    history_text = "\n".join(history) if history else "  (nothing yet)"
    prompt = _PROMPT.format(
        task=task, url=url, elements=elements,
        history=history_text, cart_count=cart_count
    )

    client = _client()
    for attempt in range(3):
        try:
            resp = client.models.generate_content(
                model="gemini-2.0-flash", contents=[prompt]
            )
            result = _parse(resp.text.strip())
            result.setdefault("action", "error")
            result.setdefault("xpath", "")
            result.setdefault("value", "")
            result.setdefault("reasoning", "")
            return result
        except Exception as e:
            if "429" in str(e) and attempt < 2:
                time.sleep(15 * (attempt + 1))
            else:
                raise
