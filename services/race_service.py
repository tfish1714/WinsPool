"""What each pool member needs, from the games left to play.

`goal` is how many rivals reaching your total knocks you out: 1 asks "am I
first?", 2 asks "am I paid?". "In" means fewer than `goal` rivals can reach
your total. Head-to-head games are accounted for exactly: a game between two
rivals gives only one of them a win.
"""
from typing import NamedTuple, Optional

import pandas as pd

from services.constants import UNDRAFTED_SENTINEL


class Game(NamedTuple):
    week: int
    away: str
    home: str
    away_owner: Optional[str]
    home_owner: Optional[str]


class Need(NamedTuple):
    need: int      # wins the rival needs to reach your total (0 == already there)
    left: int      # their games that don't involve you
    varies: bool   # depends on which of your games you win


class Row(NamedTuple):
    extra: int     # more games you win
    total: int
    safe: bool     # in, whatever else happens
    needs: dict    # rival -> Need, only rivals who can still reach total


def _owner(value) -> Optional[str]:
    return value if isinstance(value, str) and value.strip() else None


def remaining_games(schedule: pd.DataFrame) -> list[Game]:
    """Unplayed games of an enriched schedule that involve a drafted team."""
    games = []
    for r in schedule.to_dict("records"):
        if not (pd.isna(r["result"]) or r["result"] == UNDRAFTED_SENTINEL):
            continue
        away_owner, home_owner = _owner(r["fullName_away"]), _owner(r["fullName_home"])
        if away_owner or home_owner:
            games.append(Game(int(r["week"]), r["away_team"], r["home_team"], away_owner, home_owner))
    return games


def scenarios(player: str, wins: dict[str, int], games: list[Game], goal: int) -> list[Row]:
    """One Row per number of further wins, most first.

    Stops after the first row where `goal` rivals are already at the total.
    """
    forced = 0              # player owns both teams: exactly one win
    against: dict = {}      # opponent (None = undrafted) -> player's games against them
    others = []
    for g in games:
        owners = (g.away_owner, g.home_owner)
        if player not in owners:
            others.append(owners)
        elif g.away_owner == g.home_owner:
            forced += 1
        else:
            opponent = g.home_owner if g.away_owner == player else g.away_owner
            against[opponent] = against.get(opponent, 0) + 1

    rivals = [q for q in wins if q != player]
    free = {q: {i for i, owners in enumerate(others) if q in owners} for q in rivals}
    contested = sum(against.values())

    rows = []
    for extra in range(forced + contested, forced - 1, -1):
        total = wins[player] + extra
        losses = contested - (extra - forced)

        def need(rival, lost_to_them):
            return max(0, total - wins[rival] - lost_to_them)

        # How many of the player's losses can have gone to each rival.
        span = {q: (max(0, losses - (contested - against.get(q, 0))), min(against.get(q, 0), losses))
                for q in rivals}
        needs = {}
        for q in rivals:
            lo, hi = span[q]
            if need(q, hi) <= len(free[q]):
                needs[q] = Need(need(q, hi), len(free[q]), need(q, lo) != need(q, hi))

        if goal == 1:
            safe = not needs
        else:
            safe = not _two_can_reach(list(needs), span, against, losses, contested, need, free)

        rows.append(Row(extra, total, safe, needs))
        if not safe and sum(n.need == 0 for n in needs.values()) >= goal:
            break
    return rows


def _two_can_reach(candidates, span, against, losses, contested, need, free) -> bool:
    for i, a in enumerate(candidates):
        for b in candidates[i + 1:]:
            rest = contested - against.get(a, 0) - against.get(b, 0)
            shared = len(free[a] | free[b])
            for la in range(span[a][0], span[a][1] + 1):
                for lb in range(span[b][0], span[b][1] + 1):
                    if not 0 <= losses - la - lb <= rest:
                        continue
                    na, nb = need(a, la), need(b, lb)
                    if na <= len(free[a]) and nb <= len(free[b]) and na + nb <= shared:
                        return True
    return False


def status(rows: list[Row]) -> str:
    """"Clinched" | "Win X/Y" | "Needs help" | "Tiebreaker" for rows from scenarios()."""
    if rows[-1].safe:
        return "Clinched"
    safe = [r.extra for r in rows if r.safe]
    if safe:
        return f"Win {min(safe)}/{rows[0].extra}"
    if rows[0].extra == 0 and all(n.left == 0 for n in rows[0].needs.values()):
        return "Tiebreaker"
    return "Needs help"


def grid_view(rows: list[Row], wins: dict[str, int], games_left: dict[str, int]) -> dict:
    """Template shape for one grid. A cell is the further wins (any game) a rival
    needs to reach your total on that row."""
    safe = [r.extra for r in rows if r.safe]
    unsafe = [r for r in rows if not r.safe]
    rivals = sorted({q for r in unsafe for q in r.needs}, key=lambda q: (-wins[q], q))

    def cell(row, rival):
        if rival not in row.needs:
            return "-"
        need = row.total - wins[rival]
        return "there" if need <= 0 else f"{need}+"

    safe_band = None
    if safe:
        low, high = min(safe), max(safe)
        safe_band = {"label": str(low) if low == high else f"{low}-{high}",
                     "total": wins_total(rows, low)}
    return {
        "rivals": [{"name": q, "short": _short(q), "left": games_left[q]} for q in rivals],
        "safe": safe_band,
        "rows": [{"extra": r.extra, "total": r.total, "cells": [cell(r, q) for q in rivals]}
                 for r in unsafe],
    }


def wins_total(rows: list[Row], extra: int) -> int:
    return next(r.total for r in rows if r.extra == extra)


def _short(name: str) -> str:
    first, *rest = name.split()
    return f"{first} {rest[0][0]}" if rest else first


def build_race_views(race: list[dict], games: list[Game]) -> None:
    """Attach statuses, and for players still paid-eligible a popup view, to each record."""
    wins = {r["player"]: r["current_wins"] for r in race}
    games_left = {r["player"]: r["remaining_games"] for r in race}
    alive = {r["player"] for r in race if not r["podium_eliminated"]}
    for rec in race:
        player, grids = rec["player"], {}
        for key, goal, out in (("first", 1, rec["eliminated"]), ("top2", 2, rec["podium_eliminated"])):
            if out:
                rec[f"status_{key}"] = "Out"
                continue
            rows = scenarios(player, wins, games, goal)
            rec[f"status_{key}"] = status(rows)
            grids[key] = grid_view(rows, wins, games_left)
        rec["popup"] = None
        if not rec["podium_eliminated"]:
            rec["popup"] = {"first": grids.get("first"), "top2": grids["top2"],
                            "week": week_guide(player, games, alive)}


def week_guide(player: str, games: list[Game], alive: set[str]) -> Optional[dict]:
    """Who to root for in the earliest week with unplayed games."""
    if not games:
        return None
    week = min(g.week for g in games)
    guide = {"week": week, "yours": [], "root_for": [], "rivals_meet": []}
    for g in games:
        if g.week != week:
            continue
        label = f"{g.away} at {g.home}"
        if player in (g.away_owner, g.home_owner):
            if g.away_owner == g.home_owner:
                team = f"{g.away} or {g.home}"
            else:
                team = g.away if g.away_owner == player else g.home
            guide["yours"].append((team, label))
        elif g.away_owner in alive and g.home_owner in alive:
            if g.away_owner != g.home_owner:
                guide["rivals_meet"].append((label, g.away_owner, g.home_owner))
        elif g.away_owner in alive:
            guide["root_for"].append((g.home, label, g.away_owner))
        elif g.home_owner in alive:
            guide["root_for"].append((g.away, label, g.home_owner))
    return guide
