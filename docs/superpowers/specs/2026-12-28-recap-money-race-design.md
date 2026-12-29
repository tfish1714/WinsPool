# Recap money race + top-2 Playoff Race (approved design)

**Intent:** only 1st and 2nd are paid, so weekly recaps should follow that race and call out players once they are officially eliminated.

**Goals**
- Recaps for week >= `PLAYOFF_RACE_MIN_WEEK` (10) carry a money-race section: each player's wins, max possible wins, status, and who is newly eliminated that week.
- Elimination uses the Playoff Race page logic (`calculate_playoff_race` / `_compute_magic_numbers`), with no second implementation.
- The Playoff Race page shows top 2, not top 3 (`PODIUM_SIZE = 2`, labels and copy updated).

**Non-goals / anti-goals**
- No change to weeks 1-9 or the draft recap (which shares `SYSTEM_INSTRUCTION`).
- Gemini never decides eliminations itself; a false elimination is a failure.
- No change to the elimination rule: two or more players' current wins strictly exceed your max. A tie for 2nd stays alive (tiebreakers).

**Constraints**
- A recap for week N counts only results through week N, including when generated later.
- Recap stays 4-5 paragraphs. Prompt says only 1st/2nd get paid, features new eliminations, mentions old ones briefly.

**Approaches**
1. Compute in Python with the existing race function and pass facts to the prompt. Picked.
2. Let Gemini infer from standings. Rejected: risks wrong eliminations.

**Builder's calls**
- The page's header "Eliminated" tag switches to the top-2 flag so the page has one definition of "eliminated from the money". The 1st-place Magic # stays.
