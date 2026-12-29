import pytest
import pandas as pd
from unittest.mock import patch
from services.constants import UNDRAFTED_SENTINEL
from services.recap_service import extract_weekly_data, _detect_comeback_win

@patch("services.recap_service.load_data")
def test_extract_weekly_data(mock_load_data, sample_games_df):
    """
    Verify that the context extraction logic accurately parses games to find
    "Notable Wins" and "Bad Beats" returning the string payload.
    """
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "BUF", "playerId": 1},
        {"season": 2024, "team": "MIA", "playerId": 2}
    ])
    players = pd.DataFrame([
        {"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
        {"playerId": 2, "nickName": "Bob", "fullName": "Bob", "email": "bob@mock.com"}
    ])
    
    standings = pd.DataFrame()
    teams = pd.DataFrame([{"team": "BUF", "name": "Bills"}, {"team": "MIA", "name": "Dolphins"}])
    draft_order = pd.DataFrame()
    draft_rules = pd.DataFrame()
    
    mock_load_data.return_value = (standings, teams, games, players, draft_order, draft_results, draft_rules)
    
    with patch("services.recap_service.get_enriched_schedule") as mock_enriched:
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA", 
                "home_score": 35, "away_score": 30, "result": 5,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Bob",
                "spread_line": -10.0
            }
        ])
        
        data_summary, emails = extract_weekly_data(2024, 1)
        
        assert "TFish" in data_summary
        assert "Bob" in data_summary
        assert "Scored 30 and still lost" in data_summary

@patch("services.recap_service.load_data")
def test_extract_weekly_data_includes_drafted_teams_and_their_records(mock_load_data, sample_games_df):
    """The AI recap prompt needs each player's full roster and those teams'
    real overall W-L records (not just the pool win/loss above) so it can
    comment on roster context, not just this week's result."""
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "BUF", "playerId": 1},
        {"season": 2024, "team": "KC", "playerId": 1},
        {"season": 2024, "team": "MIA", "playerId": 2},
    ])
    players = pd.DataFrame([
        {"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
        {"playerId": 2, "nickName": "Bob", "fullName": "Bob", "email": "bob@mock.com"},
    ])
    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), games, players, pd.DataFrame(), draft_results, pd.DataFrame())

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched:
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 35, "away_score": 30, "result": 5,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Bob",
            },
        ])

        data_summary, emails = extract_weekly_data(2024, 1)

        # BUF/KC/DAL each played once in the fixture's week 1 games (sample_games_df):
        # KC beat BUF 27-24, PHI beat DAL 22-16 -- so BUF is 0-1 and KC is 1-0.
        # No draftPick column in this test's draft_results -> pick/round omitted.
        assert "TEAMS: BUF (0-1), KC (1-0)" in data_summary


@patch("services.recap_service.load_data")
def test_extract_weekly_data_round_ignores_extra_registered_accounts(mock_load_data, sample_games_df):
    """Regression test: `players` can contain far more rows than this
    season's actual drafters (e.g. seeded e2e test accounts) -- the round
    math must come from the draft itself (picks / 3), not len(players), or
    every round number silently shifts wrong."""
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "KC", "playerId": 1, "draftPick": 1},
        {"season": 2024, "team": "DAL", "playerId": 2, "draftPick": 3},
        {"season": 2024, "team": "BUF", "playerId": 1, "draftPick": 4},
        {"season": 2024, "team": "PHI", "playerId": 2, "draftPick": 6},
        {"season": 2024, "team": "SF", "playerId": 1, "draftPick": 7},
        {"season": 2024, "team": "MIA", "playerId": 2, "draftPick": 2},
    ])
    # 20 extra non-drafting accounts in `players` -- must not affect rounds.
    players = pd.DataFrame(
        [{"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
         {"playerId": 2, "nickName": "Bob", "fullName": "Bob", "email": "bob@mock.com"}]
        + [{"playerId": 100 + i, "nickName": f"E2E Test Player {i:02d}",
            "fullName": f"E2E Test Player {i:02d}", "email": f"e2e{i}@mock.com"} for i in range(20)]
    )
    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), games, players, pd.DataFrame(), draft_results, pd.DataFrame())

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched:
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 35, "away_score": 30, "result": 5,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Bob",
            },
        ])

        data_summary, emails = extract_weekly_data(2024, 1)

        # If total_players wrongly came from len(players)=22, pick 7 would
        # round to Rd 1 instead of the correct Rd 4 (6 real picks / 3 = 2 players).
        assert "SF (Pick #7, Rd 4, 0-0)" in data_summary


@patch("services.recap_service.load_data")
def test_extract_weekly_data_includes_draft_pick_and_round(mock_load_data, sample_games_df):
    """With draftPick present, the roster line should also show the pick
    number and round -- so the AI can comment on reaches/steals, not just
    the current record. Pool size must be derived from the draft itself
    (picks / 3 teams-per-player), not len(players) -- a realistic 2-player
    draft has exactly 6 picks (3 each), matching this fixture."""
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "KC", "playerId": 1, "draftPick": 1},
        {"season": 2024, "team": "DAL", "playerId": 2, "draftPick": 3},
        {"season": 2024, "team": "BUF", "playerId": 1, "draftPick": 4},
        {"season": 2024, "team": "PHI", "playerId": 2, "draftPick": 6},
        {"season": 2024, "team": "SF", "playerId": 1, "draftPick": 7},
        {"season": 2024, "team": "MIA", "playerId": 2, "draftPick": 2},
    ])
    players = pd.DataFrame([
        {"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
        {"playerId": 2, "nickName": "Bob", "fullName": "Bob", "email": "bob@mock.com"},
    ])
    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), games, players, pd.DataFrame(), draft_results, pd.DataFrame())

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched:
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 35, "away_score": 30, "result": 5,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Bob",
            },
        ])

        data_summary, emails = extract_weekly_data(2024, 1)

        # 6 picks / 3 teams-per-player = 2 players in this draft's pool ->
        # pick 1 = round 1, pick 4 = round 2, pick 7 = round 4 (ceil(7/2)).
        assert "TEAMS: KC (Pick #1, Rd 1, 1-0), BUF (Pick #4, Rd 2, 0-1), SF (Pick #7, Rd 4, 0-0)" in data_summary


@patch("services.recap_service.load_data")
def test_extract_weekly_data_includes_ranked_standings(mock_load_data, sample_games_df):
    """The recap is sent standalone (no separate standings page in context),
    so the ranked standings list must be explicit rather than left for
    Gemini to infer from each player's cumulative-wins line."""
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "KC", "playerId": 1},
        {"season": 2024, "team": "MIA", "playerId": 2},
    ])
    players = pd.DataFrame([
        {"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
        {"playerId": 2, "nickName": "Bob", "fullName": "Bob", "email": "bob@mock.com"},
    ])
    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), games, players, pd.DataFrame(), draft_results, pd.DataFrame())

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched:
        # TFish's KC beat Bob's MIA -- TFish should rank #1.
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "KC", "away_team": "MIA",
                "home_score": 27, "away_score": 10, "result": 17,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Bob",
            },
        ])

        data_summary, emails = extract_weekly_data(2024, 1)

        standings_section = data_summary.split("PLAYER:")[0]
        assert "SEASON STANDINGS (THROUGH WEEK 1):" in standings_section
        assert " 1. TFish - 1 wins" in standings_section
        assert " 2. Bob - 0 wins" in standings_section


@patch("services.recap_service.load_data")
def test_extract_weekly_data_credits_drafted_side_vs_undrafted_opponent(mock_load_data, sample_games_df):
    """
    A drafted team playing an undrafted team (this pool doesn't draft all 32
    teams) must still count for the drafted side's weekly record -- not be
    dropped entirely because the opponent has no owner. Regression test for
    a bug where e.g. a 3-team roster with one game against an undrafted team
    showed a 1-1 weekly record instead of the real 2-0.
    """
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "BUF", "playerId": 1},
        {"season": 2024, "team": "KC", "playerId": 1},
        {"season": 2024, "team": "MIA", "playerId": 2},
    ])
    players = pd.DataFrame([
        {"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
        {"playerId": 2, "nickName": "Bob", "fullName": "Bob", "email": "bob@mock.com"},
    ])

    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), games, players, pd.DataFrame(), draft_results, pd.DataFrame())

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched:
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 35, "away_score": 30, "result": 5,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Bob",
            },
            {
                "week": 1,
                "home_team": "KC", "away_team": "ARI",
                "home_score": 20, "away_score": 10, "result": 10,
                "playerId": UNDRAFTED_SENTINEL, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Undrafted",
            },
        ])

        data_summary, emails = extract_weekly_data(2024, 1)

        assert "WEEKLY RESULT: 2-0" in data_summary


@patch("services.recap_service.load_data")
def test_extract_weekly_data_calls_out_loss_to_undrafted_team(mock_load_data, sample_games_df):
    """
    Losing outright to an undrafted team should always get a bad-beat callout,
    even when the margin is too large/small to trip the existing margin-based
    bad-beat checks (which only fire on a <=3pt loss or a 30+pt scoring loss).
    """
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "BUF", "playerId": 1},
    ])
    players = pd.DataFrame([
        {"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
    ])

    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), games, players, pd.DataFrame(), draft_results, pd.DataFrame())

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched:
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "ARI",
                "home_score": 10, "away_score": 20, "result": -10,
                "playerId": UNDRAFTED_SENTINEL, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Undrafted",
            },
        ])

        data_summary, emails = extract_weekly_data(2024, 1)

        assert "Lost outright to a team nobody even drafted" in data_summary
        assert "WEEKLY RESULT: 0-1" in data_summary


class TestDetectComebackWin:
    """Table-driven tests for the comeback predicate. See Design §5 of
    docs/superpowers/specs/2026-09-15-comeback-win-recap-design.md."""

    def test_trailing_entering_q4_is_a_comeback(self):
        qrow = {"home_q1": 0, "home_q2": 0, "home_q3": 3, "away_q1": 0, "away_q2": 0, "away_q3": 10}
        result = _detect_comeback_win(qrow, winner_is_home=True)
        assert result is not None
        assert "entering the 4th quarter" in result

    def test_early_14plus_deficit_then_comfortable_win_is_a_comeback(self):
        qrow = {"home_q1": 0, "home_q2": 20, "home_q3": 10,
                 "away_q1": 14, "away_q2": 0, "away_q3": 0}
        result = _detect_comeback_win(qrow, winner_is_home=True)
        assert result is not None
        assert "after the 1st quarter" in result
        assert "Down 14" in result

    def test_exactly_14_at_halftime_is_a_comeback(self):
        qrow = {"home_q1": 0, "home_q2": 0, "home_q3": 20,
                 "away_q1": 7, "away_q2": 7, "away_q3": 0}
        result = _detect_comeback_win(qrow, winner_is_home=True)
        assert result is not None
        assert "at halftime" in result
        assert "Down 14" in result

    def test_never_behind_by_14_and_not_behind_after_q3_is_not_a_comeback(self):
        qrow = {"home_q1": 5, "home_q2": 5, "home_q3": 5,
                 "away_q1": 10, "away_q2": 5, "away_q3": 0}
        assert _detect_comeback_win(qrow, winner_is_home=True) is None

    def test_away_winner_uses_away_perspective(self):
        qrow = {"home_q1": 0, "home_q2": 0, "home_q3": 10, "away_q1": 0, "away_q2": 0, "away_q3": 3}
        result = _detect_comeback_win(qrow, winner_is_home=False)
        assert result is not None
        assert "entering the 4th quarter" in result


@patch("services.recap_service.load_data")
def test_extract_weekly_data_includes_comeback_win_line(mock_load_data, sample_games_df):
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "BUF", "playerId": 1},
        {"season": 2024, "team": "MIA", "playerId": 2},
    ])
    players = pd.DataFrame([
        {"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
        {"playerId": 2, "nickName": "Bob", "fullName": "Bob", "email": "bob@mock.com"},
    ])
    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), games, players, pd.DataFrame(), draft_results, pd.DataFrame())

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched, \
         patch("services.recap_service.get_quarter_scores_season") as mock_qs:
        # Home (BUF) wins 24-20 -- margin of 4 avoids every other notable-win/
        # bad-beat bucket, isolating the comeback callout.
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 24, "away_score": 20, "result": 4,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Bob",
            },
        ])
        # BUF trailed 14-20 entering the 4th (cumulative through Q3), then
        # outscored MIA 10-0 in the 4th to win 24-20.
        mock_qs.return_value = [{
            "week": 1, "home_team": "BUF", "away_team": "MIA",
            "home_q1": 0, "home_q2": 10, "home_q3": 4, "home_q4": 10,
            "away_q1": 0, "away_q2": 10, "away_q3": 10, "away_q4": 0,
        }]

        data_summary, emails = extract_weekly_data(2024, 1)

        assert "still found a way to win" in data_summary
        assert "entering the 4th quarter" in data_summary
        # Only the winner (TFish/BUF) gets the callout, not the loser (Bob/MIA).
        tfish_block, bob_block = data_summary.split("PLAYER: Bob")
        assert "still found a way to win" in tfish_block
        assert "still found a way to win" not in bob_block


@patch("services.recap_service.load_data")
def test_extract_weekly_data_skips_comeback_check_when_no_quarter_data(mock_load_data, sample_games_df):
    """No matching quarter-score row (scrape hasn't run yet, or predates the
    pipeline) must be a silent no-op, not an error."""
    games = sample_games_df
    draft_results = pd.DataFrame([
        {"season": 2024, "team": "BUF", "playerId": 1},
        {"season": 2024, "team": "MIA", "playerId": 2},
    ])
    players = pd.DataFrame([
        {"playerId": 1, "nickName": "TFish", "fullName": "TFish", "email": "tfish@mock.com"},
        {"playerId": 2, "nickName": "Bob", "fullName": "Bob", "email": "bob@mock.com"},
    ])
    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), games, players, pd.DataFrame(), draft_results, pd.DataFrame())

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched, \
         patch("services.recap_service.get_quarter_scores_season") as mock_qs:
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 24, "away_score": 20, "result": 4,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "TFish", "fullName_away": "Bob",
            },
        ])
        mock_qs.return_value = []

        data_summary, emails = extract_weekly_data(2024, 1)

        assert data_summary is not None
        assert "still found a way to win" not in data_summary


def test_extract_weekly_data_handles_future_weeks():
    """
    Verify that generating a recap for a week with 0 completed games safely
    returns an empty structure rather than crashing pandas.
    """
    with patch("services.recap_service.load_data") as mock_load:
        # Pass empty frames
        mock_load.return_value = (pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), 
                                  pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame())
        
        with patch("services.recap_service.get_enriched_schedule") as mock_enriched:
            mock_enriched.return_value = pd.DataFrame()
            
            data_summary, emails = extract_weekly_data(2024, 18)
            assert data_summary is None
            assert len(emails) == 0


def test_fetch_weekly_espn_data_parses_leaders_and_headlines():
    from services.recap_service import fetch_weekly_espn_data
    fake_espn_json = {
        "events": [
            {
                "competitions": [
                    {
                        "competitors": [
                            {"id": "2", "homeAway": "home", "team": {"id": "2", "abbreviation": "BUF"}, "score": "31"},
                            {"id": "14", "homeAway": "away", "team": {"id": "14", "abbreviation": "LAR"}, "score": "10"},
                        ],
                        "leaders": [
                            {
                                "displayName": "Passing Leader",
                                "leaders": [
                                    {"team": {"id": "2"}, "athlete": {"displayName": "Josh Allen"}, "displayValue": "240 YDS, 2 TD"}
                                ]
                            },
                            {
                                "displayName": "Rushing Leader",
                                "leaders": [
                                    {"team": {"id": "2"}, "athlete": {"displayName": "James Cook"}, "displayValue": "15 CAR, 110 YDS"}
                                ]
                            }
                        ],
                        "headlines": [
                            {"description": "Bills dominate Rams in home opener with balanced attack."}
                        ]
                    }
                ]
            }
        ]
    }

    with patch("requests.get") as mock_get:
        mock_get.return_value.ok = True
        mock_get.return_value.json.return_value = fake_espn_json

        res = fetch_weekly_espn_data(2024, 1)

        # LAR normalized to LA, home team BUF
        assert ("BUF", "LA") in res
        entry = res[("BUF", "LA")]
        assert len(entry["leaders"]) == 2
        assert "Josh Allen (BUF): 240 YDS, 2 TD" in entry["leaders"][0]
        assert "Bills dominate Rams" in entry["headline"]


def test_fetch_weekly_espn_data_handles_error():
    from services.recap_service import fetch_weekly_espn_data
    with patch("requests.get", side_effect=Exception("ESPN API down")):
        res = fetch_weekly_espn_data(2024, 1)
        assert res == {}


@patch("services.recap_service.load_data")
def test_extract_weekly_data_includes_game_highlights_and_context(mock_load_data, sample_games_df):
    mock_load_data.return_value = (
        pd.DataFrame(), pd.DataFrame(), sample_games_df,
        pd.DataFrame([{"playerId": 1, "fullName": "Alice", "nickName": "Alice", "email": "a@x.com"}]),
        pd.DataFrame(),
        pd.DataFrame([{"season": 2024, "team": "BUF", "playerId": 1}]),
        pd.DataFrame()
    )

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched, \
         patch("services.recap_service.fetch_weekly_espn_data") as mock_espn, \
         patch("services.recap_service.get_quarter_scores_season", return_value=[]):

        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 24, "away_score": 21, "result": 3,
                "playerId": None, "playerId_home_draft": 1,
                "fullName_home": "Alice", "fullName_away": None,
                "div_game": 1,
                "spread_line": -3.5, # MIA favored by 3.5, but BUF won -> UPSET
                "overtime": 1,
            }
        ])

        mock_espn.return_value = {
            ("BUF", "MIA"): {
                "leaders": ["Josh Allen: 280 YDS, 2 TD", "Tua Tagovailoa: 240 YDS, 1 TD, 2 INT"],
                "headline": "Bills top Dolphins in overtime thriller."
            }
        }

        data_summary, emails = extract_weekly_data(2024, 1)

        assert "GAME HIGHLIGHTS & KEY CONTEXT:" in data_summary
        assert "BUF 24, MIA 21" in data_summary
        assert "Division Rivalry" in data_summary
        assert "Overtime" in data_summary
        assert "UPSET" in data_summary
        assert "Josh Allen: 280 YDS, 2 TD" in data_summary
        assert "Bills top Dolphins in overtime thriller." in data_summary


@patch("services.recap_service.load_data")
def test_extract_weekly_data_highlights_non_upset_and_no_espn(mock_load_data, sample_games_df):
    mock_load_data.return_value = (
        pd.DataFrame(), pd.DataFrame(), sample_games_df,
        pd.DataFrame([{"playerId": 1, "fullName": "Alice", "nickName": "Alice", "email": "a@x.com"}]),
        pd.DataFrame(),
        pd.DataFrame([{"season": 2024, "team": "BUF", "playerId": 1}]),
        pd.DataFrame()
    )

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched, \
         patch("services.recap_service.fetch_weekly_espn_data", return_value={}), \
         patch("services.recap_service.get_quarter_scores_season", return_value=[]):

        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "NYJ",
                "home_score": 30, "away_score": 10, "result": 20,
                "playerId": None, "playerId_home_draft": 1,
                "fullName_home": "Alice", "fullName_away": None,
                "div_game": 0,
                "spread_line": 6.5,
                "overtime": 0,
            }
        ])

        data_summary, emails = extract_weekly_data(2024, 1)

        assert "GAME HIGHLIGHTS & KEY CONTEXT:" in data_summary
        assert "BUF 30, NYJ 10" in data_summary
        assert "Spread: BUF -6.5" in data_summary
        assert "UPSET" not in data_summary
        assert "Division Rivalry" not in data_summary
        assert "Overtime" not in data_summary


def test_fetch_weekly_espn_data_parses_summaries_and_stats():
    from services.recap_service import fetch_weekly_espn_data
    fake_scoreboard = {
        "events": [
            {
                "id": "12345",
                "competitions": [
                    {
                        "competitors": [
                            {"id": "2", "homeAway": "home", "team": {"id": "2", "abbreviation": "BUF"}},
                            {"id": "12", "homeAway": "away", "team": {"id": "12", "abbreviation": "KC"}},
                        ],
                        "leaders": [],
                        "headlines": [{"description": "Bills outlast Chiefs in thriller."}],
                    }
                ]
            }
        ]
    }

    fake_summary = {
        "leaders": [
            {
                "team": {"abbreviation": "BUF"},
                "leaders": [
                    {"name": "passingYards", "leaders": [{"athlete": {"displayName": "Josh Allen"}, "displayValue": "260 YDS, 2 TD"}]},
                    {"name": "rushingYards", "leaders": [{"athlete": {"displayName": "James Cook"}, "displayValue": "18 CAR, 85 YDS"}]},
                ]
            },
            {
                "team": {"abbreviation": "KC"},
                "leaders": [
                    {"name": "passingYards", "leaders": [{"athlete": {"displayName": "Patrick Mahomes"}, "displayValue": "275 YDS, 1 TD"}]},
                    {"name": "receivingYards", "leaders": [{"athlete": {"displayName": "Travis Kelce"}, "displayValue": "8 REC, 90 YDS"}]},
                ]
            }
        ],
        "boxscore": {
            "teams": [
                {
                    "team": {"abbreviation": "BUF"},
                    "statistics": [
                        {"name": "turnovers", "displayValue": "0"},
                        {"name": "totalYards", "displayValue": "385"},
                        {"name": "redZoneAttempts", "displayValue": "3-4"},
                    ]
                },
                {
                    "team": {"abbreviation": "KC"},
                    "statistics": [
                        {"name": "turnovers", "displayValue": "2"},
                        {"name": "totalYards", "displayValue": "340"},
                        {"name": "redZoneAttempts", "displayValue": "1-3"},
                    ]
                }
            ]
        },
        "scoringPlays": [
            {
                "text": "Tyler Bass 32 Yd Field Goal",
                "period": {"number": 4},
                "clock": {"displayValue": "0:02"}
            }
        ]
    }

    def mock_get(url, timeout=5):
        class MockResp:
            ok = True
            def json(self):
                if "summary?event=" in url:
                    return fake_summary
                return fake_scoreboard
        return MockResp()

    with patch("requests.get", side_effect=mock_get):
        res = fetch_weekly_espn_data(2024, 1)

        assert ("BUF", "KC") in res
        game = res[("BUF", "KC")]
        assert game["headline"] == "Bills outlast Chiefs in thriller."
        assert "BUF" in game["leaders_by_team"]
        assert "KC" in game["leaders_by_team"]
        assert "Josh Allen: 260 YDS, 2 TD" in game["leaders_by_team"]["BUF"]
        assert "Travis Kelce: 8 REC, 90 YDS" in game["leaders_by_team"]["KC"]
        assert game["team_stats"]["BUF"]["turnovers"] == "0"
        assert game["team_stats"]["KC"]["turnovers"] == "2"
        assert game["team_stats"]["BUF"]["totalYards"] == "385"
        assert game["team_stats"]["KC"]["redZoneAttempts"] == "1-3"
        assert game["decisive_play"] == "Tyler Bass 32 Yd Field Goal (Q4 0:02)"


@patch("services.recap_service.load_data")
def test_extract_weekly_data_head_to_head_clash_and_enriched_stats(mock_load_data, sample_games_df):
    mock_load_data.return_value = (
        pd.DataFrame(), pd.DataFrame(), sample_games_df,
        pd.DataFrame([
            {"playerId": 1, "fullName": "Alice", "nickName": "Alice", "email": "a@x.com"},
            {"playerId": 2, "fullName": "Bob", "nickName": "Bob", "email": "b@x.com"},
        ]),
        pd.DataFrame(),
        pd.DataFrame([
            {"season": 2024, "team": "BUF", "playerId": 1},
            {"season": 2024, "team": "MIA", "playerId": 2},
        ]),
        pd.DataFrame()
    )

    fake_espn = {
        ("BUF", "MIA"): {
            "headline": "Bills edge Dolphins in fourth-quarter shootout.",
            "leaders": [],
            "leaders_by_team": {
                "BUF": ["Josh Allen: 250 YDS, 2 TD", "James Cook: 18 CAR, 80 YDS"],
                "MIA": ["Tua Tagovailoa: 230 YDS, 1 TD", "Tyreek Hill: 7 REC, 95 YDS"],
            },
            "team_stats": {
                "BUF": {"turnovers": 1, "totalYards": "370", "redZoneAttempts": "3-4"},
                "MIA": {"turnovers": 2, "totalYards": "320", "redZoneAttempts": "2-3"},
            },
            "decisive_play": "Josh Allen 5 Yd run (Q4 1:15)"
        }
    }

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched, \
         patch("services.recap_service.fetch_weekly_espn_data", return_value=fake_espn), \
         patch("services.recap_service.get_quarter_scores_season", return_value=[]):

        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 28, "away_score": 24, "result": 4,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "Alice", "fullName_away": "Bob",
                "div_game": 1,
                "spread_line": -2.5,
                "overtime": 0,
            }
        ])

        data_summary, emails = extract_weekly_data(2024, 1)

        # Check Head-to-Head framing with pool members
        assert "* HEAD-TO-HEAD: Alice (BUF) def. Bob (MIA) -- BUF 28, MIA 24" in data_summary
        # Check Storyline
        assert "Bills edge Dolphins in fourth-quarter shootout." in data_summary
        # Check Key Stats line
        assert "Turnovers: BUF 1, MIA 2" in data_summary
        assert "Total Yards: BUF 370, MIA 320" in data_summary
        assert "Red Zone: BUF 3-4, MIA 2-3" in data_summary
        # Check Decisive Play
        assert "Decisive Play: Josh Allen 5 Yd run (Q4 1:15)" in data_summary
        # Check Team-by-team Leaders
        assert "BUF Leaders: Josh Allen: 250 YDS, 2 TD, James Cook: 18 CAR, 80 YDS" in data_summary
        assert "MIA Leaders: Tua Tagovailoa: 230 YDS, 1 TD, Tyreek Hill: 7 REC, 95 YDS" in data_summary


@patch("services.recap_service.load_data")
def test_extract_weekly_data_standings_movement_in_week_two(mock_load_data, sample_games_df):
    # Season win totals now come from the raw games (same math as the standings
    # page), so this frame must agree with the mocked enriched schedule below.
    games = pd.DataFrame([
        {"season": 2024, "week": 1, "game_type": "REG", "home_team": "MIA", "away_team": "JAX",
         "home_score": 20, "away_score": 17, "result": 3.0},
        {"season": 2024, "week": 1, "game_type": "REG", "home_team": "BUF", "away_team": "ARI",
         "home_score": 17, "away_score": 24, "result": -7.0},
        {"season": 2024, "week": 2, "game_type": "REG", "home_team": "BUF", "away_team": "MIA",
         "home_score": 31, "away_score": 10, "result": 21.0},
        {"season": 2024, "week": 2, "game_type": "REG", "home_team": "BUF", "away_team": "TEN",
         "home_score": 24, "away_score": 13, "result": 11.0},
    ])
    mock_load_data.return_value = (
        pd.DataFrame(), pd.DataFrame(), games,
        pd.DataFrame([
            {"playerId": 1, "fullName": "Alice", "nickName": "Alice", "email": "a@x.com"},
            {"playerId": 2, "fullName": "Bob", "nickName": "Bob", "email": "b@x.com"},
        ]),
        pd.DataFrame(),
        pd.DataFrame([
            {"season": 2024, "team": "BUF", "playerId": 1},
            {"season": 2024, "team": "MIA", "playerId": 2},
        ]),
        pd.DataFrame()
    )

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched, \
         patch("services.recap_service.fetch_weekly_espn_data", return_value={}), \
         patch("services.recap_service.get_quarter_scores_season", return_value=[]):

        # Week 1: Bob won (MIA), Alice lost (BUF) -> Bob was #1 (1 win), Alice #2 (0 wins)
        # Week 2: Alice wins (BUF) twice, Bob loses (MIA) -> Alice has 2 wins, Bob has 1 win
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "MIA", "away_team": "JAX",
                "home_score": 20, "away_score": 17, "result": 3,
                "playerId": None, "playerId_home_draft": 2,
                "fullName_home": "Bob", "fullName_away": None,
            },
            {
                "week": 1,
                "home_team": "BUF", "away_team": "ARI",
                "home_score": 17, "away_score": 24, "result": -7,
                "playerId": None, "playerId_home_draft": 1,
                "fullName_home": "Alice", "fullName_away": None,
            },
            {
                "week": 2,
                "home_team": "BUF", "away_team": "MIA",
                "home_score": 31, "away_score": 10, "result": 21,
                "playerId": 2, "playerId_home_draft": 1,
                "fullName_home": "Alice", "fullName_away": "Bob",
            },
            {
                "week": 2,
                "home_team": "BUF", "away_team": "TEN",
                "home_score": 24, "away_score": 13, "result": 11,
                "playerId": None, "playerId_home_draft": 1,
                "fullName_home": "Alice", "fullName_away": None,
            },
        ])

        data_summary, emails = extract_weekly_data(2024, 2)

        # Alice climbed from #2 to #1 (+2 this week)
        assert "1. Alice - 2 wins (+2 this week, climbed from #2)" in data_summary
        # Bob slipped from #1 to #2 (+0 this week)
        assert "2. Bob - 1 wins (+0 this week, slipped from #1)" in data_summary


@patch("services.recap_service.load_data")
def test_extract_weekly_data_tie_is_not_credited_as_a_win(mock_load_data):
    """Regression: a tie (result == 0) used to fall into the 'away win' branch,
    handing the away team's owner a win in the season total and weekly record."""
    games = pd.DataFrame([
        {"season": 2024, "week": 1, "game_type": "REG", "home_team": "MIA", "away_team": "BUF",
         "home_score": 27, "away_score": 27, "result": 0.0},
    ])
    mock_load_data.return_value = (
        pd.DataFrame(), pd.DataFrame(), games,
        pd.DataFrame([
            {"playerId": 1, "fullName": "Alice", "nickName": "Alice", "email": "a@x.com"},
            {"playerId": 2, "fullName": "Bob", "nickName": "Bob", "email": "b@x.com"},
        ]),
        pd.DataFrame(),
        pd.DataFrame([
            {"season": 2024, "team": "BUF", "playerId": 1},
            {"season": 2024, "team": "MIA", "playerId": 2},
        ]),
        pd.DataFrame(),
    )

    with patch("services.recap_service.get_enriched_schedule") as mock_enriched, \
         patch("services.recap_service.fetch_weekly_espn_data", return_value={}), \
         patch("services.recap_service.get_quarter_scores_season", return_value=[]):
        # Alice (BUF) is the AWAY side, which is where the old code sent ties.
        mock_enriched.return_value = pd.DataFrame([
            {
                "week": 1,
                "home_team": "MIA", "away_team": "BUF",
                "home_score": 27, "away_score": 27, "result": 0,
                "playerId": 1, "playerId_home_draft": 2,
                "fullName_home": "Bob", "fullName_away": "Alice",
            },
        ])

        data_summary, _ = extract_weekly_data(2024, 1)

    assert "Alice - 0 wins" in data_summary
    assert "Bob - 0 wins" in data_summary
    assert "WEEKLY RESULT: 1-0" not in data_summary
    assert "CUMULATIVE SEASON WINS (UP TO WEEK 1): 1" not in data_summary




# --- Race for 1st and top 2 --------------------------------------------------

from services.recap_service import _money_race_section


def _money_schedule():
    """Owner X loses to P1 and P2; result > 0 means the home owner won."""
    rows = [(8, "P1", 5), (8, "P2", 5), (9, "P1", 5), (10, "P2", 5),
            (11, "P1", UNDRAFTED_SENTINEL)]
    return pd.DataFrame([
        {"week": w, "fullName_away": "X", "fullName_home": h, "result": r,
         "away_team": "XXX", "home_team": h}
        for w, h, r in rows
    ])


def _line(text, player):
    return next(l for l in text.splitlines() if l.startswith(f" {player}:"))


def test_money_race_absent_before_week_10():
    assert _money_race_section(_money_schedule(), 9) == ""


def test_money_race_marks_newly_eliminated():
    text = _money_race_section(_money_schedule(), 10)
    assert "PLAYOFF RACE (THROUGH WEEK 10)" in text
    assert _line(text, "X") == (
        " X: 0 wins, max possible 1 -- 1st: NEWLY ELIMINATED this week | top 2: NEWLY ELIMINATED this week")
    assert _line(text, "P1") == " P1: 2 wins, max possible 3 -- 1st: ALIVE | top 2: CLINCHED earlier"


def test_money_race_marks_earlier_elimination():
    line = _line(_money_race_section(_money_schedule(), 11), "X")
    assert line.endswith("top 2: ELIMINATED earlier")
    assert "NEWLY" not in line


def test_money_race_ignores_results_after_recap_week():
    later = _money_schedule()
    later.loc[later["week"] == 11, "result"] = 5
    assert _money_race_section(later, 10) == _money_race_section(_money_schedule(), 10)


def test_money_race_empty_without_drafted_players():
    schedule = pd.DataFrame([{"week": 10, "away_team": "AAA", "home_team": "HHH",
                              "fullName_away": UNDRAFTED_SENTINEL,
                              "fullName_home": UNDRAFTED_SENTINEL, "result": 3}])
    assert _money_race_section(schedule, 10) == ""


@patch("services.recap_service.load_data")
def test_extract_weekly_data_includes_race_from_week_10(mock_load_data, sample_games_df):
    players = pd.DataFrame([
        {"playerId": 1, "fullName": "TFish", "email": "tfish@mock.com"},
        {"playerId": 2, "fullName": "Bob", "email": "bob@mock.com"},
    ])
    draft_results = pd.DataFrame([{"season": 2024, "team": "BUF", "playerId": 1},
                                  {"season": 2024, "team": "MIA", "playerId": 2}])
    mock_load_data.return_value = (pd.DataFrame(), pd.DataFrame(), sample_games_df, players,
                                   pd.DataFrame(), draft_results, pd.DataFrame())
    with patch("services.recap_service.get_enriched_schedule") as mock_enriched, \
            patch("services.recap_service.fetch_weekly_espn_data", return_value={}):
        mock_enriched.return_value = pd.DataFrame([{
            "week": 10, "home_team": "BUF", "away_team": "MIA",
            "home_score": 20, "away_score": 17, "result": 3,
            "playerId": 2, "playerId_home_draft": 1,
            "fullName_home": "TFish", "fullName_away": "Bob",
        }])
        data_summary, _ = extract_weekly_data(2024, 10)
    assert "PLAYOFF RACE (THROUGH WEEK 10)" in data_summary


def _results(rows):
    """rows: (week, away_owner, home_owner, result); result > 0 means home won."""
    return pd.DataFrame([
        {"week": w, "fullName_away": a, "fullName_home": h, "result": r,
         "away_team": a, "home_team": h} for w, a, h, r in rows])


def test_money_race_reports_clinch_once_as_new_then_as_earlier():
    schedule = _results([(9, "B", "A", 1), (10, "B", "A", 1), (11, "B", "A", UNDRAFTED_SENTINEL)])
    schedule = pd.concat([schedule, _results([(11, "B", "C", UNDRAFTED_SENTINEL)])], ignore_index=True)
    assert "1st: NEWLY CLINCHED this week" not in _money_race_section(schedule, 10)
    done = schedule.copy()
    done.loc[done["week"] == 11, "result"] = 1
    assert "1st: NEWLY CLINCHED" not in _line(_money_race_section(done, 10), "B")
    lead = _results([(10, "B", "A", 1), (10, "B", "A", 1), (11, "B", "C", UNDRAFTED_SENTINEL)])
    assert "1st: NEWLY CLINCHED this week" in _line(_money_race_section(lead, 10), "A")
    assert "1st: CLINCHED earlier" in _line(_money_race_section(lead, 11), "A")


def test_money_race_reports_tiebreaker_when_nothing_is_left():
    tied = _results([(10, "B", "A", 1), (10, "C", "B", 1), (10, "A", "C", 1)])
    assert "1st: TIEBREAKER" in _line(_money_race_section(tied, 10), "A")
