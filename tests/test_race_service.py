import itertools
import random
import time

import pandas as pd

from services.constants import UNDRAFTED_SENTINEL as U
from services.race_service import Game, Need, Row, remaining_games, scenarios, status, week_guide, grid_view


def _g(away_owner, home_owner, week=1, away="AAA", home="HHH"):
    return Game(week, away, home, away_owner, home_owner)


def _outcomes(games):
    """Every result of the remaining games as {owner: wins gained}."""
    for winners in itertools.product((0, 1), repeat=len(games)):
        gained = {}
        for game, side in zip(games, winners):
            owner = (game.away_owner, game.home_owner)[side]
            if owner:
                gained[owner] = gained.get(owner, 0) + 1
        yield gained


def test_matches_brute_force():
    owners = ["A", "B", "C", "D"]
    for seed in range(200):
        rng = random.Random(seed)
        games = []
        for _ in range(rng.randint(1, 10)):
            a, h = rng.choice(owners + [None]), rng.choice(owners + [None])
            if a or h:
                games.append(_g(a, h))
        wins = {o: rng.randint(0, 5) for o in owners}
        outcomes = list(_outcomes(games))
        for goal in (1, 2):
            rows = scenarios("A", wins, games, goal)
            assert rows, f"seed {seed}"
            for row in rows:
                matching = [o for o in outcomes if o.get("A", 0) == row.extra]
                assert matching and row.total == wins["A"] + row.extra
                expected = all(
                    sum(wins[r] + o.get(r, 0) >= row.total for r in "BCD") < goal for o in matching)
                assert row.safe is expected, f"seed {seed} goal {goal} extra {row.extra}"


def test_self_game_is_one_forced_win():
    rows = scenarios("A", {"A": 1, "B": 0}, [_g("A", "A")], 1)
    assert [r.extra for r in rows] == [1]


def test_status_labels():
    safe = lambda e: Row(e, e, True, {})
    unsafe = lambda e, left=3: Row(e, e, False, {"B": Need(1, left, False)})
    assert status([safe(2), safe(1), safe(0)]) == "Clinched"
    assert status([safe(5), safe(4), unsafe(3)]) == "Win 4/5"
    assert status([unsafe(5), unsafe(4)]) == "Needs help"
    assert status([unsafe(0, left=0)]) == "Tiebreaker"


def test_finished_season_tie_and_leader():
    assert status(scenarios("A", {"A": 3, "B": 3}, [], 1)) == "Tiebreaker"
    assert status(scenarios("A", {"A": 4, "B": 3}, [], 1)) == "Clinched"


def test_week_guide_buckets():
    games = [
        _g("A", None, week=2, away="BUF", home="NYJ"),
        _g("B", None, week=2, away="KC", home="LV"),
        _g("B", "C", week=2, away="DAL", home="PHI"),
        _g("B", None, week=3, away="SF", home="SEA"),
    ]
    guide = week_guide("A", games, {"A", "B", "C"})
    assert guide == {
        "week": 2,
        "yours": [("BUF", "BUF at NYJ")],
        "root_for": [("LV", "KC at LV", "B")],
        "rivals_meet": [("DAL at PHI", "B", "C")],
    }
    assert week_guide("A", [], {"A"}) is None


def test_remaining_games_skips_played_and_undrafted():
    schedule = pd.DataFrame([
        {"week": 1, "away_team": "A1", "home_team": "H1", "fullName_away": "A", "fullName_home": "B", "result": 3},
        {"week": 2, "away_team": "A2", "home_team": "H2", "fullName_away": "A", "fullName_home": U, "result": U},
        {"week": 2, "away_team": "A3", "home_team": "H3", "fullName_away": U, "fullName_home": U, "result": U},
    ])
    assert remaining_games(schedule) == [Game(2, "A2", "H2", "A", None)]


def test_week_10_is_fast():
    teams = list(range(32))
    owner = {t: f"P{t % 10}" if t < 30 else None for t in teams}
    rng = random.Random(1)
    games = []
    for week in range(10, 18):
        rng.shuffle(teams)
        for a, h in zip(teams[::2], teams[1::2]):
            if owner[a] or owner[h]:
                games.append(_g(owner[a], owner[h], week=week))
    wins = {f"P{i}": 10 + i for i in range(10)}
    start = time.perf_counter()
    for player in wins:
        for goal in (1, 2):
            scenarios(player, wins, games, goal)
    assert time.perf_counter() - start < 5


def test_grid_view_cells_count_every_further_rival_win():
    # A and B play each other once; A wins 0 or 1 of that game.
    wins = {"A Smith": 2, "Bo Jones": 3}
    rows = scenarios("A Smith", wins, [_g("A Smith", "Bo Jones"), _g("Bo Jones", None)], 1)
    view = grid_view(rows, wins, {"A Smith": 1, "Bo Jones": 2})
    assert view["rivals"] == [{"name": "Bo Jones", "short": "Bo J", "left": 2}]
    assert view["safe"] is None
    assert view["rows"] == [
        {"extra": 1, "total": 3, "cells": ["there"]},   # lower rows are not repeated
    ]


def test_no_winnable_row_is_left_out_of_the_grid():
    games = [_g("A", "B")] * 2 + [_g("A", None)] * 5
    wins = {"A": 0, "B": 3}
    shown = {r.extra for r in scenarios("A", wins, games, 1)}
    winnable = {o.get("A", 0) for o in _outcomes(games)
                if wins["B"] + o.get("B", 0) < o.get("A", 0)}
    assert winnable <= shown, f"missing rows {sorted(winnable - shown)}"
