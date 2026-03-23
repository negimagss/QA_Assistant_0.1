# # QA_Assistant_0.1

An autonomous QA agent that operates a browser the way a human engineer would.
No hardcoded selectors. No XPath scripts. No guardrails in prompts.
The AI reads the page, decides what to do, and Playwright executes it.

---

## Mental Model

```
┌─────────────────────────────────────────────────────────────────┐
│                        YOU (the tester)                         │
│                                                                 │
│   "Step 1: Login as standard_user / secret_sauce               │
│    Step 2: Add any 2 items to cart                             │
│    Step 3: Go to the cart page"                                │
└──────────────────────────────┬──────────────────────────────────┘
                               │  natural language task
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                        Chat UI  (port 8080)                     │
│                        FastAPI + SSE stream                     │
└──────────────────────────────┬──────────────────────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────────┐
│                         runner.py                               │
│                       MAIN LOOP (≤30 steps)                     │
│                                                                 │
│   ┌──────────┐    ┌──────────┐    ┌──────────┐    ┌─────────┐  │
│   │  SCRAPE  │───▶│  DECIDE  │───▶│ VALIDATE │───▶│ EXECUTE │  │
│   │          │    │          │    │          │    │         │  │
│   │scraper.py│    │selector.p│    │ xpath     │    │Playwright│ │
│   │          │    │(Gemini)  │    │ count=1? │    │  CDP    │  │
│   └──────────┘    └──────────┘    └──────────┘    └────┬────┘  │
│        ▲                                               │        │
│        │              ┌─────────────────────────────── ┘        │
│        │              ▼                                         │
│        │        ┌──────────┐                                    │
│        │        │  VERIFY  │                                    │
│        │        │          │                                    │
│        └────────│ Gemini   │◀── screenshot                     │
│     next step   │ Vision   │                                    │
│                 └──────────┘                                    │
└─────────────────────────────────────────────────────────────────┘
```

---

## How Each Component Thinks

```
┌─────────────────────────────────────────────────────────────────┐
│  scraper.py  —  "What can I interact with on this page?"        │
│                                                                 │
│  Runs JS in the browser → reads the live DOM                   │
│                                                                 │
│  [ 1]  textfield    "Username"   xpath=//*[@id="user-name"]    │
│  [ 2]  textfield    "Password"   xpath=//*[@id="password"]     │
│  [ 3]  button       "Login"      xpath=//*[@id="login-button"] │
│  [ 4]  button       "Add to cart [add-to-cart-backpack]"  ...  │
│  ...                                                            │
│                                                                 │
│  XPaths come from the DOM — never guessed, always correct      │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│  selector.py  —  "What should I do next?"   (Gemini)           │
│                                                                 │
│  Sees:  task + history + current URL + cart count + elements   │
│                                                                 │
│  TASK: Step 1: Login...  Step 2: Add 2 items...                │
│  DONE: Step 1 FILL username → OK                               │
│        Step 2 FILL password → OK                               │
│  URL:  https://www.saucedemo.com/                              │
│  CART: 0 items                                                  │
│  ELEMENTS: [1] textfield "Username" xpath=...                  │
│            [2] textfield "Password" xpath=...                  │
│            [3] button    "Login"    xpath=...                  │
│                                                                 │
│  Returns ONE action:                                           │
│  { "action": "click",                                          │
│    "xpath":  "//*[@id='login-button']",   ← copied exactly    │
│    "reasoning": "credentials filled, now click login" }       │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│  runner.py  —  XPath uniqueness guard before every action      │
│                                                                 │
│  count = page.locator("xpath=...").count()                     │
│                                                                 │
│  count == 0  →  element not found, retry (AI picks again)      │
│  count  > 1  →  ambiguous selector, retry (AI picks again)     │
│  count == 1  →  ✅ safe to act                                  │
│                                                                 │
│  Max 2 retries per step, then move on                          │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│  gemini_vision.py  —  "Did that work?"                         │
│                                                                 │
│  After every click → screenshot → Gemini looks at it          │
│  After every fill  → trust Playwright (no vision check)        │
│                      passwords show dots, not text             │
│                                                                 │
│  Returns: { ok: true, observation: "inventory page visible" }  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Full Step-by-Step Flow

```
User sends task
      │
      ▼
      ┌─────────────────────────────────────────┐
      │  Step 1                                  │
      │  URL: about:blank  │  Elements: 0        │
      │  Cart: 0                                 │
      │                                          │
      │  AI → NAVIGATE https://saucedemo.com    │
      │  Playwright → page.goto(url)            │
      │  Gemini → "login page visible" ✅        │
      └──────────────────┬──────────────────────┘
                         │
      ┌──────────────────▼──────────────────────┐
      │  Step 2                                  │
      │  URL: saucedemo.com  │  Elements: 3      │
      │  Cart: 0                                 │
      │                                          │
      │  AI → FILL //*[@id="user-name"]         │
      │         value="standard_user"           │
      │  Playwright → locator.fill()  ✅        │
      └──────────────────┬──────────────────────┘
                         │
      ┌──────────────────▼──────────────────────┐
      │  Step 3                                  │
      │  AI → FILL //*[@id="password"]          │
      │         value="secret_sauce"            │
      │  Playwright → locator.fill()  ✅        │
      └──────────────────┬──────────────────────┘
                         │
      ┌──────────────────▼──────────────────────┐
      │  Step 4                                  │
      │  AI → CLICK //*[@id="login-button"]     │
      │  Playwright → locator.click()           │
      │  Gemini → "inventory page visible" ✅   │
      └──────────────────┬──────────────────────┘
                         │
      ┌──────────────────▼──────────────────────┐
      │  Step 5                                  │
      │  URL: /inventory.html  │  Elements: 18  │
      │  Cart: 0                                 │
      │                                          │
      │  AI → CLICK add-to-cart-bike-light      │
      │  Playwright → locator.click()           │
      │  Gemini → "1 item in cart" ✅           │
      └──────────────────┬──────────────────────┘
                         │
      ┌──────────────────▼──────────────────────┐
      │  Step 6                                  │
      │  Cart: 1                                 │
      │                                          │
      │  AI → CLICK add-to-cart-backpack        │
      │  Playwright → locator.click()           │
      │  Gemini → "2 items in cart" ✅          │
      └──────────────────┬──────────────────────┘
                         │
      ┌──────────────────▼──────────────────────┐
      │  Step 7                                  │
      │  Cart: 2  ← AI sees this                │
      │                                          │
      │  AI → CLICK shopping_cart_container     │
      │  Playwright → locator.click()           │
      │  Gemini → "cart page with 2 items" ✅   │
      └──────────────────┬──────────────────────┘
                         │
      ┌──────────────────▼──────────────────────┐
      │  Step 8                                  │
      │  URL: /cart.html                         │
      │  AI → DONE  "All 3 steps complete" ✅   │
      └─────────────────────────────────────────┘
```

---

## Why This Architecture Works

| Old approach | This approach |
|---|---|
| Gemini guesses pixel coordinates | DOM scraper extracts exact XPaths |
| Coordinate (640, 310) → wrong field | `//*[@id="password"]` → always correct |
| 30s timeout per failed locator | 5s per attempt, 2 retries max, move on |
| Guardrails in prompts ("don't do X") | Cart count in context, AI self-regulates |
| Vision to find elements | Vision only to verify outcomes |
| Pre-planned steps (breaks if order changes) | Dynamic: AI decides each step from current state |
| xdotool OS-level events (fragile) | Playwright CDP (reliable, no coordinate math) |

---

## Project Structure

```
playwright_pixel_test/
│
├── Dockerfile              # Ubuntu + Xvfb + noVNC + Playwright Chromium
├── docker-compose.yml      # ports 8080 (UI) + 6080 (VNC), mounts ./runs
├── start.sh                # starts Xvfb → VNC → noVNC → FastAPI
├── requirements.txt
├── .env                    # GEMINI_API_KEY
│
├── agent/
│   ├── scraper.py          # JS → extracts all elements + XPaths from DOM
│   ├── selector.py         # Gemini reads element list → picks next action
│   ├── runner.py           # main loop: scrape→decide→validate→execute→verify
│   └── gemini_vision.py    # verify(screenshot, expected) → {ok, observation}
│
├── ui/
│   ├── server.py           # FastAPI: POST /run, GET /stream (SSE)
│   └── index.html          # dark theme chat panel
│
└── runs/                   # persisted on Mac via Docker volume
    └── YYYYMMDD_HHMMSS/
        ├── report.json     # all steps, pass/fail, observations
        ├── step_01_attempt1.png
        ├── step_02_attempt1.png
        └── ...
```

---

## Running It

```bash
# Start
cd playwright_pixel_test
export PATH="/Applications/Docker.app/Contents/Resources/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
docker compose build && docker compose up -d

# Open UI
open http://localhost:8080

# Watch live
open http://localhost:6080/vnc_lite.html

# Stop
docker compose down
```

### Example task prompt
```
Step 1: Go to https://www.saucedemo.com and login with username standard_user and password secret_sauce.
Step 2: Add any 2 items to cart.
Step 3: Go to the cart page.
```

### Check results
```bash
open /path/to/playwright_pixel_test/runs
```





## Future Steps 

┌─────────────────────────────────────────────────────┐
│                  KNOWLEDGE LAYER                     │
│                                                      │
│  Confluence ──→ "What does this product do?"        │
│                  flows, features, edge cases         │
│                  fed as context before any run       │
└─────────────────────┬───────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────┐
│                  TRIGGER LAYER                       │
│                                                      │
│  Jira ticket assigned to bot                        │
│    → read ticket description                        │
│    → extract what needs testing                     │
│    → kick off runner.py                             │
└─────────────────────┬───────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────┐
│                  MEMORY LAYER  (RAG)                 │
│                                                      │
│  "Have we tested this flow before?"                 │
│                                                      │
│  Vector DB of past successful runs:                 │
│  - what steps worked                                │
│  - which xpaths were stable                         │
│  - how long it took                                 │
│  - what failed and how it recovered                 │
│                                                      │
│  → retrieved as context before each run             │
└─────────────────────┬───────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────┐
│                EXECUTION LAYER                       │
│                                                      │
│         our agent (what we built today)             │
│         scraper → selector → runner → verify        │
└─────────────────────┬───────────────────────────────┘
                      │
┌─────────────────────▼───────────────────────────────┐
│                  OUTPUT LAYER                        │
│                                                      │
│  report.json + screenshots → back to Jira ticket   │
│  pass/fail → comment on ticket + close/reopen       │
│  new run → added back to RAG for next time          │
└─────────────────────────────────────────────────────┘

---

## Popup / Multi-Window Mental Model

Some pages open new tabs or windows on click (OAuth login, payment gateway,
PDF preview, chat widget). Native JS dialogs (alert/confirm/prompt) also block.

```
Main Page                         Popup (new tab / window.open)
─────────────────────────────     ──────────────────────────────
runner scrapes main page          context.on("page") fires
AI clicks "Pay with Stripe" ───►  Playwright captures new page
                                  pushed onto popup_stack

                                  runner.active = popup_stack[-1]
                                  scraper runs on popup
                                  AI fills card form inside popup
                                  AI clicks "Confirm"
                                  popup.is_closed() → True

runner.active falls back ◄─────── popup closed / redirect back
to main page                      main page continues
```

**Dialog (alert/confirm/prompt)**
```
JS fires alert("Are you sure?")
      │
      ▼
page.on("dialog") → d.accept()   ← auto-accepted, never blocks agent
      │
      ▼
execution continues normally
```

**XPath resolution priority**
```
Preferred xpath  (//*[@id="btn"])     ← shorter, shown to AI
      │
      ▼ count == 1?  ──── YES ──► execute
      │
      NO (duplicate ids in DOM)
      │
      ▼
Fallback xpath_abs (/html/body/div[1]/button[2])   ← always explicit [n]
      │
      ▼ count == 1?  ──── YES ──► execute  (logged: "resolved via absolute xpath")
      │
      NO
      │
      ▼ FAILED — retry, AI picks different element
```


eg. 
Step 1: Go to https://www.saucedemo.com and login with username standard_user and password secret_sauce. Step 2: Add any 2 items to cart. Step 3: Go to the cart page.