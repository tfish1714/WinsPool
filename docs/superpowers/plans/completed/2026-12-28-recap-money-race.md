# Race for 1st and Top 2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** The Playoff Race page shows what each live player needs for 1st and for top 2, and weekly recaps cover both races from week 10.

**Architecture:** A new pure module, `services/race_service.py`, computes the scenarios exactly. The route shapes them for a template that uses native `popover` elements (no JS). The recap only needs the elimination flags from `calculate_playoff_race`.

**Tech Stack:** Python, pandas, Jinja, CSS, pytest.

**Spec:** `docs/superpowers/specs/2026-12-28-recap-money-race-design.md`

## Global Constraints

- Elimination: out of 1st when 1 other player's current wins exceed your max (`eliminated`); out of top 2 when 2 do (`podium_eliminated`). `PODIUM_SIZE = 2`.
- "In" means fewer than `goal` rivals can reach (>=) your total; `goal` is 1 for 1st, 2 for top 2.
- Statuses, popups and recap race content only from week `PLAYOFF_RACE_MIN_WEEK` (10).
- Read `templates/CLAUDE.md` before the template/CSS work; use theme variables, no hard-coded colors.
- Branch `feat/recap-money-race`. Stage only the files each task names (the tree has unrelated changes). `docs/` needs `git add -f`.
- `graphify query` before reading source; `graphify update .` after code changes.

## Review Focus

- Week 10, about 24 games left per player: the page must still load quickly (timing test, Task 1).
- Finished season with a tie: `Tiebreaker`, never `Needs help` (test, Task 1).
- A player owning both teams in a game gets exactly one win from it (test, Task 1).
- A recap regenerated for a past week must not leak later results (test, Task 3).
- Nine rival columns at 390px: the grid scrolls inside the popup, the page does not (browser check, Task 2).

---

### Task 1: Scenario math

**Files:**
- Create: `services/race_service.py`, `tests/test_race_service.py`

**Interfaces (Produces):**

```python
class Game(NamedTuple): week: int; away: str; home: str; away_owner: str | None; home_owner: str | None
class Need(NamedTuple): need: int; left: int; varies: bool   # need 0 = already there
class Row(NamedTuple): extra: int; total: int; safe: bool; needs: dict[str, Need]

def remaining_games(schedule: pd.DataFrame) -> list[Game]     # result NaN or UNDRAFTED_SENTINEL; skips games with no drafted owner
def scenarios(player: str, wins: dict[str, int], games: list[Game], goal: int) -> list[Row]   # extra descending
def status(rows: list[Row]) -> str      # "Clinched" | "Win X/Y" | "Needs help" | "Tiebreaker"
def week_guide(player: str, games: list[Game], alive: set[str]) -> dict | None
    # {"week": int, "yours": [(team, label)], "root_for": [(team, label, rival)], "rivals_meet": [(label, a, b)]}
```

Algorithm for `scenarios` (do not enumerate subsets of games; that is millions of cases at week 10):
- Split games into the player's and the others. A game the player owns on both sides is a forced win.
- Only the number of losses to each opposing owner matters. For each total `extra`, enumerate loss-count vectors per opponent (undrafted is one bucket).
- A rival's `need = max(0, total - wins - losses_to_them)`, reachable if `need <= |free|`, where `free` is the games without the player that involve them.
- goal 1 is unsafe if any rival is reachable. goal 2 is unsafe if some pair satisfies `need_a <= |free_a|`, `need_b <= |free_b|` and `need_a + need_b <= |free_a ∪ free_b|`.
- `Row.needs` holds the minimum need over all vectors; `varies` if vectors disagree. `safe` only if every vector is safe.
- Stop after the first row where `goal` rivals have need 0.

- [ ] **Step 1: Write failing tests**
  - `test_matches_brute_force`: 200 seeded random schedules (4 owners, <=10 remaining games, some undrafted and self games). Enumerate all 2^n outcomes; for each `goal` and `extra`, `row.safe` equals "every outcome where the player wins `extra` has fewer than `goal` rivals reaching the total".
  - `test_self_game_is_one_forced_win`: one self game gives rows with `extra` only `1`.
  - `test_status_labels`: rows built by hand give each of the four strings; no remaining games and tied gives `"Tiebreaker"`, no remaining games and strictly first gives `"Clinched"`.
  - `test_week_guide_buckets`: earliest unplayed week only; a rival-vs-rival game lands in `rivals_meet`.
  - `test_week_10_is_fast`: 10 owners, 3 teams each, 8 weeks left; all players and both goals in under 5 seconds.
- [ ] **Step 2:** `pytest tests/test_race_service.py -v`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement the module to the interfaces above. `status`: `Clinched` if a safe row has `extra == 0`; `Win X/Y` for the smallest safe `extra` (Y = largest `extra`); else `Tiebreaker` if no rival has any game left and the player has none; else `Needs help`.
- [ ] **Step 4:** Same command. Expected: PASS.
- [ ] **Step 5:** Commit the two files: `feat: exact race scenarios with head-to-head`.

### Task 2: Playoff Race page

**Files:**
- Modify: `services/constants.py`, `services/analysis_service.py` (`calculate_playoff_race`, `_compute_magic_numbers`), `routes/standings_routes.py`, `templates/playoff_race.html`, `static/style.css` (race rules near line 2559)
- Test: `tests/test_analysis_service.py`, `tests/test_standings_routes.py`, `tests_e2e/test_playoff_and_weekly.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `calculate_playoff_race` records are `player, current_wins, remaining_games, max_wins, rank, eliminated, podium_eliminated`. `magic_number`, `podium_magic_number` and `race` are removed (only this page used them).

- [ ] **Step 1: Update tests.** `PODIUM_SIZE == 2`; delete magic-number assertions; add:
  - two players strictly above X's max -> `podium_eliminated`; one player only equal -> not.
  - route at week 10: response has `data-status="first"`, `data-status="top2"` and `popover`, not `Magic #` or `Catch #`.
  - route at week 9: no `popover`, still shows the table.
- [ ] **Step 2:** `pytest tests/test_analysis_service.py tests/test_standings_routes.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Route builds, per player, the two statuses (`Out` from the flags), two grids (columns = rivals appearing in any unsafe row, most wins first) and the week guide. Template: columns `#, Player, W, 1st, Top 2`, money line under rank 2, one `popover` per non-eliminated player with "To win it (1st)", "To get paid (top 2)", "Week N: who to root for". Cell text `7+`, `there`, `-`, `*` for `varies`, with the note "* depends on which of your games you win. Ties go to tiebreakers." Sticky first grid column; wrapper scrolls horizontally. Delete unused `.race-card`/`.target-badge` CSS.
- [ ] **Step 4:** Same command, then `pytest tests_e2e/test_playoff_and_weekly.py -v` (report if it skips). Expected: PASS.
- [ ] **Step 5: Browser check** at desktop and 390px, light and dark, on a week 10 replay and a late-season one.
- [ ] **Step 6:** Commit the named files: `feat: playoff race page shows what each player needs`.

### Task 3: Weekly recap

**Files:**
- Modify: `services/recap_service.py`, `services/ai_service.py`
- Test: `tests/test_recap_service.py`, `tests/test_ai_service.py`

**Interfaces:**
- Consumes: `calculate_playoff_race` flags (Task 2).
- Produces: `_money_race_section(schedule: pd.DataFrame, week: int) -> str`; `MONEY_RACE_INSTRUCTION: str`.

- [ ] **Step 1: Write failing tests** on a schedule where X loses to P1 (weeks 8, 9) and P2 (weeks 8, 10), with one unplayed X game in week 11:
  - week 9 -> `""`.
  - week 10 -> header `PLAYOFF RACE (THROUGH WEEK 10)` and `X: 0 wins, max possible 1 -- 1st: ELIMINATED earlier | top 2: NEWLY ELIMINATED this week`.
  - week 11 -> X `top 2: ELIMINATED earlier`; no `NEWLY` on that line.
  - a week 11 result filled in does not change the week 10 text.
  - no drafted players -> `""`.
  - `extract_weekly_data` at week 10 contains `PLAYOFF RACE`.
  - `get_recap_prompt` includes the instruction only when the data has `PLAYOFF RACE`; the draft prompt never does.
- [ ] **Step 2:** `pytest tests/test_recap_service.py tests/test_ai_service.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement.** Set `result = UNDRAFTED_SENTINEL` for `week > N` on a copy, run `calculate_playoff_race` for N and N-1, emit one line per player (`ALIVE`, `NEWLY ELIMINATED this week`, `ELIMINATED earlier`) after the season standings. Instruction, exact:

```
PLAYOFF RACE: 1st place is the goal and 2nd place also wins money. Without adding paragraphs, lead with the race for 1st, then the fight for 2nd. Call out anyone NEWLY ELIMINATED from the top 2 prominently, and anyone NEWLY ELIMINATED from 1st more briefly. Mention earlier eliminations only in passing. Never say or imply a player is eliminated or has clinched unless the data says so.
```

- [ ] **Step 4:** Same command, then `pytest tests/ -n auto`. Report failures with output.
- [ ] **Step 5:** Print `extract_weekly_data(2025, 15)[0]` (read-only) and compare with the page.
- [ ] **Step 6:** Commit the named files: `feat: weekly recap covers the races for 1st and top 2`; run `graphify update .`
