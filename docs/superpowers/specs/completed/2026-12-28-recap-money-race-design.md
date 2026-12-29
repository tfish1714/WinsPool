# Race for 1st and top 2: Playoff Race page and weekly recap (approved design)

**Intent:** 1st is the goal; 2nd also pays. Everyone still alive should see what has to happen. The recap should follow both races.

**Page**
- One table: rank, player (games left, max), wins, **1st** status, **Top 2** status. A line under 2nd place.
- Status: `Clinched`, `Win X/Y` (win that many and no help is needed), `Needs help`, `Tiebreaker` (nothing left that can change it, tied), `Out`.
- Tapping or clicking a status opens a popup for that player: the 1st-place grid, then the top-2 grid, then "Week N: who to root for".
- Grid: rows are how many more games you win (with total), columns are rivals, cells are the wins that rival needs to reach your total. 1st: you're in if no rival gets theirs. Top 2: if no more than one does. Head-to-head games are accounted for.
- Magic #, Podium # and the per-player "Catch" pills are removed.
- Must work at 390px in light and dark.

**Recap** (week >= `PLAYOFF_RACE_MIN_WEEK` = 10)
- Data lists each player's status for 1st and for top 2, marking who was newly eliminated that week. Lead with the race for 1st, then 2nd. Elimination from the money is called out harder than elimination from 1st.
- A recap for week N counts only results through week N. Weeks 1-9 and the draft recap are unchanged.

**Elimination** keeps the existing page rule: out of 1st when one player's current wins exceed your max; out of top 2 when two do. `PODIUM_SIZE = 2`.

**Anti-goals:** a false "in" or "out"; Gemini deciding either itself.

**Approaches considered:** cards with less clutter; range bars; a table with status (picked, plus a popup grid). Grids inline or below the table were tried as mockups and rejected.

**Builder's calls**
- Statuses and popups appear from week 10, like the old magic numbers. Before that the table shows wins, left, max and `Out`.
- "In" means strictly ahead. Reaching your total counts against you, since ties go to tiebreakers.
- The elimination rule ignores head-to-head, so a player can show `Needs help` slightly before being provably out.
