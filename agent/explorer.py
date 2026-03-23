"""
Explorer — "explore this page" mode.

Triggered when the user task contains the phrase "explore this page".

Visits every clickable element on the current page exactly once.
Skips textfields and dropdowns (exploration = clicking, not filling).

Per element click:
  - Popup / new tab opened  → close it, record URL, continue
  - Navigation happened     → go back to origin URL, continue
  - In-page effect          → press Escape to dismiss, continue
  - Click failed            → record error, continue

Stops when no unvisited clickable elements remain (or 100-element hard cap).
"""
from __future__ import annotations
import asyncio
from pathlib import Path

from agent import scraper

_SKIP_KINDS = {"textfield", "dropdown"}
_MAX_ELEMENTS = 100


async def explore(
    page,
    out_dir: Path,
    run_id: str,
    popup_stack: list,
    emit_fn=print,
) -> dict:
    origin_url = page.url
    emit_fn(f"\n🔍 EXPLORE MODE — {origin_url}")
    emit_fn("   Clicking every button, link, checkbox, and radio.")
    emit_fn("   Popups will be closed. Navigation will backtrack.\n")

    seen: set[str] = set()     # xpath_abs of already-visited elements
    results: list[dict] = []
    step = 0

    while True:
        # Re-scrape every iteration — DOM may change after each click
        _, elements = await scraper.get_elements(page)

        # Next unvisited clickable element
        next_el = None
        for el in elements:
            key = el.get("xpath_abs", el["xpath"])
            if key not in seen and el["kind"] not in _SKIP_KINDS:
                next_el = el
                break

        if next_el is None:
            emit_fn("  🏁 All clickable elements explored.")
            break

        if step >= _MAX_ELEMENTS:
            emit_fn(f"  ⚠️  Hit {_MAX_ELEMENTS}-element cap, stopping.")
            break

        step += 1
        key   = next_el.get("xpath_abs", next_el["xpath"])
        xpath = next_el["xpath"]
        label = next_el["label"]
        kind  = next_el["kind"]
        fi    = next_el.get("frame_idx", 0)
        frame = page.frames[fi] if 0 < fi < len(page.frames) else page

        seen.add(key)
        emit_fn(f"  [{step:>3}] {kind:<10} \"{label}\"")

        # ── Click ────────────────────────────────────────────────────────────
        try:
            await frame.locator(f"xpath={xpath}").click(timeout=3000)
        except Exception as e:
            emit_fn(f"         ⚠️  click failed: {e}")
            results.append({
                "step": step, "label": label, "kind": kind,
                "result": "click_failed", "detail": str(e),
            })
            continue

        await asyncio.sleep(0.8)
        try:
            await page.wait_for_load_state("networkidle", timeout=3000)
        except Exception:
            pass

        # ── Classify what happened ────────────────────────────────────────────
        open_popup = next((p for p in reversed(popup_stack) if not p.is_closed()), None)

        if open_popup:
            popup_url = open_popup.url
            await open_popup.close()
            result = "popup"
            detail = f"popup → {popup_url} (closed)"

        elif page.url != origin_url:
            result = "navigation"
            detail = f"navigated → {page.url}"
            await page.goto(origin_url, wait_until="domcontentloaded")
            await asyncio.sleep(0.5)

        else:
            # Press Escape to dismiss any modal/overlay that may have opened
            await page.keyboard.press("Escape")
            await asyncio.sleep(0.3)
            result = "in_page"
            detail = "in-page effect (tooltip / modal / state change)"

        emit_fn(f"         ✅ {detail}")

        # Screenshot per step
        shot = str(out_dir / f"explore_{step:02d}.png")
        await page.screenshot(path=shot, full_page=False)

        results.append({
            "step": step, "label": label, "kind": kind,
            "result": result, "detail": detail,
        })

    # ── Summary ───────────────────────────────────────────────────────────────
    nav_count    = sum(1 for r in results if r["result"] == "navigation")
    popup_count  = sum(1 for r in results if r["result"] == "popup")
    inpage_count = sum(1 for r in results if r["result"] == "in_page")
    fail_count   = sum(1 for r in results if r["result"] == "click_failed")

    emit_fn(f"\n{'─'*52}")
    emit_fn(f"  Elements explored : {len(results)}")
    emit_fn(f"  Navigations found : {nav_count}")
    emit_fn(f"  Popups found      : {popup_count}")
    emit_fn(f"  In-page effects   : {inpage_count}")
    emit_fn(f"  Click failures    : {fail_count}")
    emit_fn(f"{'─'*52}\n")

    return {
        "run_id":            run_id,
        "mode":              "explore",
        "origin_url":        origin_url,
        "elements_explored": len(results),
        "results":           results,
    }
