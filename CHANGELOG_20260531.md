# Changelog — v1.2 → v1.3-dev

**Compared against**: `2d4123b` — 平台选择器重构 + 智联抓取器全面重构 + ChipGroup动态切换  
**Date**: 2026-05-31  
**Files**: 8 modified, 3 added (+1792 / −385 lines)

---

## New Features

### AI Agent with Tool Calling (`ai_analyzer.py`, `gui.py`)
- **`search_jobs` tool definition** with JSON Schema `enum` constraints:
  - `region`: 374 cities (dynamically loaded from BOSS `api/site.json.txt` ∪ Zhaopin CITY_CODES)
  - `experience`: 7 valid values with aliases (`"3年以上"→"3-5年"`)
  - `education`: 5 valid values with aliases (`"本科及以上"→"本科"`)
- **`_normalize_search_args()`**: parameter normalization with 369 alias mappings + structured logging
- **Agentic Loop**: AI calls `search_jobs` → backend scrapes BOSS+Zhaopin → results injected as tool message → AI analyzes real data
- **AI Chat panel**: new Tab 4 with bubble-style chat UI, auto-suggests questions based on current data
- Auto-detects user search intent (e.g., "帮我搜Python", "查一下薪资") and triggers `search_jobs`
- **Prompt v2** (`build_prompt_v2`): Few-shot enhanced with 2 expert examples (互联网/深圳/Python + 制造业/武汉/机械)

### Search History Persistence (`history.py`, `gui.py`)
- **New `history.py` module**: SQLite `data/search_history.db`
  - `save_search()` — stores full config + jobs + summary + chat messages
  - `get_history(limit, offset, keyword)` — paginated list with keyword search
  - `get_search(id)` — load full data for replay
  - `delete_search(id)` / `delete_all()`
- **History Tab** (Tab 6): scrollable list with time · keywords · city · source badge · stats
  - Click to reload past search (offline, no re-scraping)
  - × delete per entry, "清空全部" button
  - Filter by keyword
  - Current session highlighted with blue bg + `[当前]` badge
- Auto-save after every search (manual + chat-triggered)
- Auto-save current session before loading a different history entry (prevents data loss)
- Chat messages preserved and restored per history entry

### Platform Auto-Adaptation (`scraper.py`, `gui.py`)
- **`get_available_platforms(city, desired)`**: checks city code availability per platform
  - BOSS: checks `_CITY_CODES_FROM_FILE` + hardcoded `CITY_CODES` (400+ cities)
  - Zhaopin: checks `SeleniumZhaopinScraper.CITY_CODES` (38 cities)
  - Auto-filters: city in BOSS only → runs BOSS only, with log: `"平台自动适配: 城市'茂名' → ['boss']"`
- Applied in both `_do_search` and `_do_chat_search`

---

## Bug Fixes

### BOSS Cookie Reliability (`boss_scraper.py`)
- **`load_cookies()` aggressive deletion fixed**: previously deleted cookie file on ANY API failure (network error / rate-limit / code≠0). Now:
  - `code=1` → confirmed expired, delete cookie file
  - `code=3` / network error / other codes → keep cookies (optimistic)
  - `code=37` → open browser for human verification, then retry
- **`_handle_verify()`**: new method for code=37 recovery
  - Opens browser → waits up to 60s for human to complete captcha/slide
  - Polls every 5s for page recovery → auto-syncs cookies → saves → restarts heartbeat
  - Integrated into both `load_cookies()` and `search()` API loop with retry logic
- **Browser profile persistence**: changed from `tempfile.gettempdir()` (fresh empty profile every time) to `data/boss_edge_profile/` (persistent, retains BOSS login state)
- **"Refresh" button now intelligent** (`gui.py`):
  - Clicks "刷新" → silently validates cookies via API → valid → done (no browser)
  - Expired → asks user before opening browser
  - `boss_login()` returns `"already_logged_in"` / `"need_login"` / `"error"`
  - Auto-detects existing browser session → syncs cookies without showing dialog

### History Load Crash (`gui.py`)
- Fixed `'dict' object has no attribute 'count'`: JSON-deserialized `SalaryStats` dicts now reconstructed as dataclass instances in `_load_history()`

### Zhaopin City Code (`scraper.py`)
- Fixed: `"广州": "738"` → `"广州": "763"` (wrong city code caused 0 results)

---

## Removed

- **Mock data generator** (`MockDataGenerator` in `scraper.py`): removed calibration data fallback (~130 lines). All data now comes from real scraping.
- **Mock data checkbox** (`gui.py`): removed UI toggle. No more simulated data.

---

## New Files

| File | Purpose |
|------|---------|
| `history.py` | SQLite-based search history persistence |
| `test_ai_enhancement.py` | A/B evaluation harness for Few-shot prompt comparison |
| `generate_report.py` | DOCX report generator for enhancement comparison report |

## Modified Files

| File | Δlines | Key Changes |
|------|--------|-------------|
| `ai_analyzer.py` | +475/-24 | Tool calling (SEARCH_TOOL, chat, Agentic Loop), Few-shot v2, parameter normalization |
| `gui.py` | +910/-81 | AI Chat panel, History Tab, platform adaptation, save hooks, intelligent refresh |
| `boss_scraper.py` | +269/-38 | Cookie validation, code=37 recovery, profile persistence, smart login |
| `scraper.py` | +152/-206 | Platform adaptation, remove mock data, city code fix |
| `analyzer.py` | +14/-2 | Minor cleanup |
| `config.py` | +2/-1 | Minor cleanup |
| `models.py` | +3/-1 | Minor cleanup |
| `reporter.py` | +352/-32 | Chart generation improvements |

## Data Files Added

| File | Purpose |
|------|---------|
| `data/search_history.db` | SQLite database for search history |
| `data/boss_edge_profile/` | Persistent Edge browser profile for BOSS |
| `data/eval_results.json` | Few-shot A/B evaluation raw results |
| `data/AI_enhancement_report_week3.docx` | Week 3 optimization comparison report |
