"""
Scraper — extract every actionable element from the current page with its XPath.

One call per page. Returns a clean numbered list the AI can pick from.
XPaths come directly from the DOM — they are always correct, never guessed.

Only captures things a human can interact with:
  inputs, buttons, links, selects, textareas
"""
from __future__ import annotations

_JS = """
() => {
    // Always-explicit absolute path: every segment includes [n], even [1].
    // /html/body/div[1]/ul[1]/li[2]/a[1]  — never ambiguous regardless of id duplication.
    function getAbsXPath(el) {
        const parts = [];
        let node = el;
        while (node && node.nodeType === 1 && node.tagName !== 'HTML') {
            let idx = 1;
            let sib = node.previousSibling;
            while (sib) {
                if (sib.nodeType === 1 && sib.tagName === node.tagName) idx++;
                sib = sib.previousSibling;
            }
            parts.unshift(`${node.tagName.toLowerCase()}[${idx}]`);
            node = node.parentNode;
        }
        return '/html[1]/' + parts.join('/');
    }

    // Preferred XPath shown to the AI — id-based when available (shorter, readable).
    // If the id is duplicated in the DOM, runner falls back to xpath_abs automatically.
    function getXPath(el) {
        if (el.id) return `//*[@id="${el.id}"]`;
        return getAbsXPath(el);
    }

    const seen = new Set();
    const results = [];

    document.querySelectorAll(
        'input:not([type=hidden]), button, a[href], select, textarea, [role="button"]'
    ).forEach(el => {
        // Skip invisible
        const rect = el.getBoundingClientRect();
        if (rect.width === 0 || rect.height === 0) return;
        if (el.disabled) return;

        const tag       = el.tagName.toLowerCase();
        const inputType = (el.getAttribute('type') || 'text').toLowerCase();

        // Classify type
        let kind = tag;
        if (tag === 'input') {
            if (['text','email','password','search','tel','url'].includes(inputType)) kind = 'textfield';
            else if (inputType === 'submit' || inputType === 'button') kind = 'button';
            else if (inputType === 'checkbox') kind = 'checkbox';
            else if (inputType === 'radio') kind = 'radio';
            else return; // skip file, hidden, etc.
        } else if (tag === 'button' || el.getAttribute('role') === 'button') {
            kind = 'button';
        } else if (tag === 'a') {
            kind = 'link';
        } else if (tag === 'select') {
            kind = 'dropdown';
        } else if (tag === 'textarea') {
            kind = 'textfield';
        }

        // Best label for the element
        const label =
            el.getAttribute('aria-label') ||
            el.getAttribute('placeholder') ||
            (inputType === 'submit' ? el.getAttribute('value') : '') ||
            el.textContent.trim().substring(0, 60) ||
            el.getAttribute('name') ||
            el.getAttribute('id') ||
            '';

        if (!label) return;

        const xpath     = getXPath(el);
        const xpath_abs = getAbsXPath(el);

        // Dedup by absolute path — unique even when ids are duplicated
        if (seen.has(xpath_abs)) return;
        seen.add(xpath_abs);

        // For buttons with short generic text (e.g. "Remove"), include id for clarity
        const idAttr = el.getAttribute('id') || '';
        const displayLabel = (idAttr && label.length <= 8) ? `${label} [${idAttr}]` : label;

        results.push({ kind, label: displayLabel, xpath, xpath_abs });
    });

    return results;
}
"""


async def _scrape_frame(frame, frame_idx: int) -> list[dict]:
    """Run JS scraper on a single frame and tag elements with their frame index."""
    try:
        elements: list[dict] = await frame.evaluate(_JS)
    except Exception:
        return []
    for el in elements:
        el["frame_idx"] = frame_idx
    return elements


async def get_elements(page) -> tuple[str, list[dict]]:
    """
    Returns (formatted_string, raw_list).

    formatted_string  — numbered element list for the AI prompt.
    raw_list          — list of {kind, label, xpath, frame_idx} dicts.

    Iterates all frames (main + iframes) so the AI can act inside embedded content.
    """
    all_elements: list[dict] = []
    for idx, frame in enumerate(page.frames):
        all_elements.extend(await _scrape_frame(frame, idx))

    if not all_elements:
        return "(no actionable elements found on this page)", []

    lines = []
    for i, el in enumerate(all_elements):
        frame_tag = f" [frame={el['frame_idx']}]" if el["frame_idx"] > 0 else ""
        lines.append(f"[{i+1:>2}]  {el['kind']:<12} \"{el['label']}\"  xpath={el['xpath']}{frame_tag}")

    return "\n".join(lines), all_elements
