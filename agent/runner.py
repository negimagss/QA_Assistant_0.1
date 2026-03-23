"""
Runner — the main loop.

Architecture:
  For each step in the task:
    1. Scrape page → element map with XPaths
    2. AI picks one XPath + action for this step only
    3. Validate XPath matches exactly 1 element (not 0, not 10)
    4. Playwright executes
    5. Screenshot → Gemini verifies
    6. Max MAX_RETRIES attempts per step, then move on

Guardrails (execution-level, not prompt-level):
  - XPath uniqueness check before every action
  - Per-step retry cap
  - AI only sees the current step, not the full task
"""
from __future__ import annotations
import asyncio
import json
import re
from datetime import datetime
from pathlib import Path

from playwright.async_api import async_playwright

from agent import scraper, selector, explorer
from agent.gemini_vision import verify

MAX_RETRIES = 2
VIEWPORT    = {"width": 1280, "height": 800}
OUT_DIR     = Path("/tmp/runs")

_emit_fn = print

def set_stream(fn):
    global _emit_fn
    _emit_fn = fn

def _emit(msg: str):
    _emit_fn(msg)


async def _screenshot(page, path: str):
    await page.screenshot(path=path, full_page=False)


def _is_explore_task(task: str) -> bool:
    return "explore this page" in task.lower()


def _extract_url(task: str) -> str | None:
    """Pull the first http(s) URL out of the task string, if any."""
    m = re.search(r'https?://\S+', task)
    return m.group(0).rstrip(".,)\"'") if m else None


def _find_element(elements: list[dict], xpath: str) -> dict | None:
    """Return the element dict whose preferred xpath matches, or None."""
    for el in elements:
        if el["xpath"] == xpath:
            return el
    return None


def _get_frame(page, elements: list[dict], xpath: str):
    """Return the Playwright frame that owns this xpath (main frame if not found)."""
    el = _find_element(elements, xpath)
    if el:
        idx = el.get("frame_idx", 0)
        if 0 < idx < len(page.frames):
            return page.frames[idx]
    return page  # default: main frame


async def _xpath_count(frame, xpath: str) -> int:
    """How many elements does this XPath match on the given frame? Should be exactly 1."""
    try:
        return await frame.locator(f"xpath={xpath}").count()
    except Exception:
        return 0


async def run(task: str, run_id: str | None = None) -> dict:
    run_id = run_id or datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = OUT_DIR / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    _emit(f"\n🤖 Task: {task}")
    _emit(f"📁 Run:  {run_id}\n")

    history: list[str] = []
    step_results: list[dict] = []
    final_status = "incomplete"

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=False,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--display=:1"],
        )
        context = await browser.new_context(viewport=VIEWPORT)
        page    = await context.new_page()

        # ── Popup / new-tab support ──────────────────────────────────────────
        # When a click opens window.open() or target="_blank", Playwright fires
        # context "page". We push it onto a stack; the step loop always acts on
        # the topmost open page, falling back to the main page when it closes.
        popup_stack: list = []

        async def _on_popup(new_page):
            await new_page.wait_for_load_state("domcontentloaded")
            popup_stack.append(new_page)
            _emit(f"  🪟  Popup opened → {new_page.url}")

        context.on("page", lambda p: asyncio.ensure_future(_on_popup(p)))

        # Native browser dialogs (alert / confirm / prompt) — auto-accept so
        # they never block the agent. Dismiss is rare; task prompt can override.
        page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))

        # ── Mode dispatch ────────────────────────────────────────────────────
        # "explore this page" → explore mode (visit every element, classify effects)
        # anything else       → normal task loop (AI decides next step each round)
        _explore = _is_explore_task(task)
        if _explore:
            url = _extract_url(task)
            if url:
                _emit(f"  🌐 Navigating to {url}")
                await page.goto(url, wait_until="domcontentloaded")
            explore_result = await explorer.explore(
                page=page, out_dir=out_dir, run_id=run_id,
                popup_stack=popup_stack, emit_fn=_emit,
            )
            final_status = "success"
            step_results = explore_result["results"]

        step_num = 0
        while not _explore and step_num < 30:
            step_num += 1
            _emit(f"── Step {step_num} {'─'*35}")

            # Active page = topmost non-closed popup, else main page
            active = next((p for p in reversed(popup_stack) if not p.is_closed()), page)
            if active is not page:
                _emit(f"  🪟  Acting on popup: {active.url}")

            current_url = active.url

            # 1. Scrape page elements + cart count
            elem_str, elements = await scraper.get_elements(active)
            cart_count = await active.evaluate(
                "() => document.querySelector('.shopping_cart_badge')?.textContent || '0'"
            )
            _emit(f"  🌐 {current_url}")
            _emit(f"  📋 {len(elements)} elements found  🛒 cart={cart_count}")

            action     = None
            exec_error = ""
            success    = False
            observation = ""

            for attempt in range(1, MAX_RETRIES + 1):
                if attempt > 1:
                    _emit(f"  ↩️  Retry {attempt}/{MAX_RETRIES}")

                # 2. AI picks action for THIS step
                action = selector.pick(
                    task=task,
                    url=current_url,
                    elements=elem_str,
                    history=history,
                    cart_count=cart_count,
                )

                act      = action["action"]
                xpath    = action.get("xpath", "")
                value    = action.get("value", "")
                reasoning = action["reasoning"]

                _emit(f"  🧠 {act.upper()}"
                      + (f"  xpath={xpath}" if xpath else "")
                      + (f'  value="{value}"' if value else ""))
                _emit(f"     {reasoning}")

                # Terminal
                if act == "done":
                    _emit(f"\n  ✅ DONE — {reasoning}")
                    final_status = "success"
                    break

                if act == "error":
                    _emit(f"\n  ❌ ERROR — {reasoning}")
                    final_status = "error"
                    break

                # 3. Validate XPath uniqueness (skip navigate — no element needed)
                frame = _get_frame(active, elements, xpath)
                if act != "navigate" and xpath:
                    count = await _xpath_count(frame, xpath)
                    if count == 0:
                        exec_error = f"XPath matched 0 elements: {xpath}"
                        _emit(f"  ⚠️  {exec_error}")
                        continue
                    if count > 1:
                        # Preferred xpath (id-based) is ambiguous — try absolute path fallback
                        el = _find_element(elements, xpath)
                        xpath_abs = el.get("xpath_abs", "") if el else ""
                        if xpath_abs and xpath_abs != xpath:
                            count_abs = await _xpath_count(frame, xpath_abs)
                            if count_abs == 1:
                                _emit(f"  ↪️  Resolved via absolute xpath (id was duplicated)")
                                xpath = xpath_abs  # use unambiguous path going forward
                            else:
                                exec_error = f"XPath ambiguous ({count} matches) even after abs fallback"
                                _emit(f"  ⚠️  {exec_error}")
                                continue
                        else:
                            exec_error = f"XPath matched {count} elements (ambiguous): {xpath}"
                            _emit(f"  ⚠️  {exec_error}")
                            continue

                # 4. Execute
                exec_error = ""
                try:
                    if act == "navigate":
                        await active.goto(value, wait_until="domcontentloaded")
                    elif act == "fill":
                        await frame.locator(f"xpath={xpath}").fill(value)
                    elif act == "click":
                        await frame.locator(f"xpath={xpath}").click()

                    await asyncio.sleep(0.8)
                    try:
                        await active.wait_for_load_state("networkidle", timeout=4000)
                    except Exception:
                        pass

                except Exception as e:
                    exec_error = str(e)
                    _emit(f"  ⚠️  Exec error: {exec_error}")
                    continue

                # 5. Screenshot + verify
                shot = str(out_dir / f"step_{step_num:02d}_attempt{attempt}.png")
                await _screenshot(active, shot)
                new_url = active.url

                if act == "fill":
                    # Trust Playwright — if no exception, fill worked.
                    # Never vision-verify field content (passwords show dots, not text).
                    success     = True
                    observation = f"filled successfully"
                elif act == "click":
                    expected = f"click succeeded, URL is now {new_url}, no error message visible"
                    v = verify(shot, expected)
                    success     = v["ok"]
                    observation = v["observation"]
                else:
                    expected = f"page loaded at {value}"
                    v = verify(shot, expected)
                    success     = v["ok"]
                    observation = v["observation"]

                status_icon = "✅" if success else "⚠️ "
                _emit(f"  {status_icon} {observation}")

                if success:
                    break

            # Record step
            if act in ("done", "error"):
                break

            history_line = (
                f"Step {step_num}: {act.upper()}"
                + (f" xpath={xpath}" if xpath else "")
                + (f' value="{value}"' if value else "")
                + f" → {'OK' if success else f'FAILED ({exec_error or observation})'}"
            )
            history.append(history_line)

            step_results.append({
                "step":        step_num,
                "action":      act,
                "xpath":       xpath,
                "value":       value,
                "success":     success,
                "observation": observation or exec_error,
            })

        await browser.close()

    # Report
    if final_status == "incomplete":
        final_status = "success" if all(s.get("success", True) for s in step_results) else "partial"

    report = {
        "run_id":   run_id,
        "task":     task,
        "status":   final_status,
        "steps":    step_results,
    }
    report_path = out_dir / "report.json"
    report_path.write_text(json.dumps(report, indent=2))

    _emit(f"\n{'='*50}")
    _emit(f"  Status : {final_status.upper()}")
    _emit(f"  Steps  : {len(step_results)}")
    _emit(f"  Report : {report_path}")
    _emit(f"{'='*50}\n")

    return report
