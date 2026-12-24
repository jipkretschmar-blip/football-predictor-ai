import json
import ast
import tempfile
import unittest
from pathlib import Path

from src.football_ai.ingestion import (import_clubs, import_lineups, import_match_page,
    import_match_player_stats, import_match_stats, import_player_season_stats,
    import_players, import_season_squad, import_timeline, import_goals_assists,
    import_substitutions, import_season_squad_memberships, record_match_data_error)
from src.football_ai.models.legacy_bundesliga import poisson_kans, voorspel
from src.football_ai.providers.thestatsapi import ProviderError, TheStatsAPI
from src.football_ai.providers.openligadb import OpenLigaDB, OpenLigaDBError
from src.football_ai.repositories.database import backup_database, connect, initialize_database
from src.football_ai.repositories.analytics import (analytics_overview, club_detail, club_list,
    club_roster, dashboard_summary, data_center, match_detail, match_list, player_detail, player_list, seasons)
from src.football_ai.validation import validate_match
from src.football_ai.services.openligadb_import import import_openligadb_season

ROOT = Path(__file__).resolve().parents[1]


class CoreTests(unittest.TestCase):
    def test_openligadb_uses_backoff_for_transient_http_errors(self):
        responses=[(429,b"{}"),(503,b"{}"),(200,b"[]")]
        sleeps=[]
        def transport(*args): return responses.pop(0)
        client=OpenLigaDB(transport=transport,sleep=sleeps.append)
        self.assertEqual(client.leagues_for_year(2025),[])
        self.assertEqual(sleeps,[1,2])
        with self.assertRaises(OpenLigaDBError):
            OpenLigaDB(transport=lambda *args:(404,b"{}"),sleep=lambda _:None).matches(2025)

    def test_openligadb_import_is_idempotent_and_preserves_missing_fields(self):
        class FakeOpenLiga:
            calls = 0
            def matches(self, year):
                self.calls += 1
                return [
                    {"matchID": 9001, "leagueName": "1. Fußball-Bundesliga 2025/2026", "matchDateTimeUTC": "2025-08-22T18:30:00Z",
                     "matchIsFinished": True, "team1": {"teamId": 10, "teamName": "Club A"}, "team2": {"teamId": 20, "teamName": "Club B"},
                     "matchResults": [{"resultTypeKind": "After90Minutes", "pointsTeam1": 0, "pointsTeam2": 0}],
                     "goals": [{"goalID": 71, "goalGetterID": 100, "goalGetterName": "Player A", "scoringTeamId": 10, "matchMinute": 40}]},
                    {"matchID": 9002, "leagueName": "1. Fußball-Bundesliga 2025/2026", "matchDateTimeUTC": "2025-08-23T18:30:00Z",
                     "matchIsFinished": False, "team1": {"teamId": 20, "teamName": "Club B"}, "team2": {"teamId": 30, "teamName": "Club C"},
                     "matchResults": [], "goals": []},
                ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "openliga.sqlite3"
            initialize_database(path)
            client = FakeOpenLiga()
            with connect(path) as con:
                first = import_openligadb_season(con, 2025, client)
                second = import_openligadb_season(con, 2025, client, force=True)
                third = import_openligadb_season(con, 2025, client)
                self.assertEqual((first["fetched"], first["inserted"], first["goal_events"]), (2, 2, 1))
                self.assertEqual((second["inserted"], second["updated"]), (0, 2))
                self.assertTrue(third["skipped"])
                self.assertEqual(client.calls,2)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM matches").fetchone()[0], 2)
                self.assertEqual(con.execute("SELECT home_score,away_score,result FROM matches WHERE provider_match_id='9001'").fetchone()[:], (0, 0, "D"))
                self.assertEqual(con.execute("SELECT home_score,away_score FROM matches WHERE provider_match_id='9002'").fetchone()[:], (None, None))
                self.assertEqual(con.execute("SELECT COUNT(*) FROM goals_assists").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT club_id FROM goals_assists").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM players").fetchone()[0], 1)
                coverage = con.execute("SELECT status FROM data_coverage WHERE data_type='lineups' AND scope_type='season'").fetchone()[0]
                self.assertEqual(coverage, "not_available")
                self.assertEqual(con.execute("SELECT COUNT(*) FROM import_runs WHERE status='completed'").fetchone()[0], 2)
                self.assertEqual(dashboard_summary(con)["matches"], 2)
                self.assertEqual(len(match_list(con)), 2)
                self.assertEqual(player_list(con).iloc[0]["name"], "Player A")

    def test_openligadb_failure_is_recorded_and_invalid_year_is_rejected(self):
        class FailedSource:
            def matches(self, year): raise RuntimeError("network unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"failed.sqlite3"; initialize_database(path)
            with connect(path) as con:
                with self.assertRaises(RuntimeError): import_openligadb_season(con, 2025, FailedSource())
                self.assertEqual(con.execute("SELECT status FROM import_runs").fetchone()[0],"failed")
                with self.assertRaises(ValueError): import_openligadb_season(con, 1900, FailedSource())

    def test_analytics_queries_filters_and_database_center(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"analytics.sqlite3"; initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('stats','TheStatsAPI')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'co','Synthetic Competition')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name,start_year,status) VALUES(1,'se','Synthetic Season',2025,'active')")
                fixture=json.loads((ROOT/"tests/fixtures/match_page.json").read_text())
                from src.football_ai.ingestion import upsert_match
                mid,_=upsert_match(con,1,1,1,fixture["data"][0])
                import_lineups(con,1,mid,{"data":{"home":{"starting_xi":[{"player_id":"p-ana","name":"Synthetic Ana","position":"FW"}],"substitutes":[]},"away":{"starting_xi":[],"substitutes":[]}}})
                import_match_player_stats(con,1,mid,{"meta":{"detailed_stats":"available"},"data":[{"player_id":"p-ana","player_name":"Synthetic Ana","team_id":"tm_synthetic_home","minutes_played":90,"goals":None,"passing":{"assists":1},"shooting":{"goals":2}}]})
                self.assertEqual(dashboard_summary(con)["matches"],1)
                self.assertEqual(len(seasons(con)),1)
                self.assertEqual(len(match_list(con,season_id=1,club_id=1,status="finished",search="Voorbeeld",date_from="2025-08-15",date_to="2025-08-15")),1)
                self.assertEqual(len(match_list(con,search="does-not-exist")),0)
                self.assertEqual(club_list(con,"Voorbeeld").shape[0],2)
                self.assertEqual(player_list(con,"Ana").iloc[0].goals,2)
                self.assertIn("shirt_number", player_list(con,"Ana").columns)
                self.assertEqual(player_list(con,"Ana",club_id=1).shape[0],1)
                self.assertEqual(player_list(con,season_id=1).iloc[0].appearances,1)
                history,squad=club_detail(con,1,1)
                self.assertEqual(len(history),1); self.assertEqual(len(squad),1)
                profile,per_match,per_season=player_detail(con,1,1)
                self.assertEqual(profile.iloc[0]["name"],"Synthetic Ana"); self.assertEqual(per_match.iloc[0].minutes_played,90)
                self.assertTrue(per_season.empty)
                detail=match_detail(con,mid)
                self.assertEqual(len(detail[0]),1); self.assertEqual(len(detail[1]),1); self.assertEqual(len(detail[2]),1)
                goals,byseason,outcomes,scorers=analytics_overview(con,1,1)
                self.assertEqual(len(goals),1); self.assertEqual(len(byseason),1); self.assertEqual(scorers.iloc[0].goals,2)
                center=data_center(con)
                self.assertEqual(center[0].iloc[0].matches,1)

    def test_all_navigation_pages_render_with_empty_database(self):
        from streamlit.testing.v1 import AppTest
        from src.football_ai import config
        with tempfile.TemporaryDirectory() as tmp:
            config.DATABASE_PATH=Path(tmp)/"routes.sqlite3"
            app=AppTest.from_file(str(ROOT/"bundesliga_app.py")).run(timeout=30)
            self.assertEqual(app.radio[0].options,["Home","Clubs & Spelers"])
            for page in ["Home","Clubs & Spelers"]:
                app.radio[0].set_value(page).run(timeout=30)
                self.assertEqual(len(app.exception),0,f"Pagina {page} gaf een exception")
            app.radio[1].set_value("Spelers").run(timeout=30)
            self.assertEqual(len(app.exception),0,"Spelersdirectory gaf een exception")
            app.query_params["admin"]="1"
            app.run(timeout=30)
            self.assertIn("Datacentrum",app.radio[0].options)
            app.radio[0].set_value("Datacentrum").run(timeout=30)
            self.assertEqual(len(app.exception),0,"Verborgen beheerpagina gaf een exception")

    def test_global_search_opens_matching_club(self):
        from streamlit.testing.v1 import AppTest
        from src.football_ai import config
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"search.sqlite3"; initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('t','Test')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'co','League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name) VALUES(1,'se','Season')")
                fixture=json.loads((ROOT/"tests/fixtures/match_page.json").read_text())
                from src.football_ai.ingestion import upsert_match
                upsert_match(con,1,1,1,fixture["data"][0])
            config.DATABASE_PATH=path
            app=AppTest.from_file(str(ROOT/"bundesliga_app.py")).run(timeout=30)
            next(item for item in app.text_input if item.key=="global_search").set_value("Voorbeeld Thuis").run(timeout=30)
            next(item for item in app.button if item.label=="Open resultaat").click().run(timeout=30)
            self.assertEqual(len(app.exception),0)
            self.assertEqual(app.radio[0].value,"Clubs & Spelers")
            self.assertEqual(app.radio[1].value,"Clubs")
            opened=next(item for item in app.selectbox if item.key=="club_select")
            self.assertEqual(opened.value[1],"Voorbeeld Thuis (synthetisch)")

    def test_club_page_opens_selected_player(self):
        from streamlit.testing.v1 import AppTest
        from src.football_ai import config
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"club-player.sqlite3"; initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('t','Test')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'co','League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name) VALUES(1,'se','Season')")
                fixture=json.loads((ROOT/"tests/fixtures/match_page.json").read_text())
                from src.football_ai.ingestion import upsert_match
                mid,_=upsert_match(con,1,1,1,fixture["data"][0])
                import_lineups(con,1,mid,{"data":{"home":{"starting_xi":[{"player_id":"p1","name":"Synthetic Player One"}],"substitutes":[]},"away":{"starting_xi":[],"substitutes":[]}}})
            config.DATABASE_PATH=path
            app=AppTest.from_file(str(ROOT/"bundesliga_app.py")).run(timeout=30)
            app.radio[0].set_value("Clubs & Spelers").run(timeout=30)
            next(item for item in app.button if item.key=="open_observed_player").click().run(timeout=30)
            self.assertEqual(len(app.exception),0)
            self.assertEqual(app.radio[0].value,"Clubs & Spelers")
            self.assertEqual(app.radio[1].value,"Spelers")
            self.assertEqual(next(item for item in app.selectbox if item.key=="player_select").value[1],"Synthetic Player One")

    def test_complete_documented_import_chain_and_database_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "full.sqlite3"
            initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('stats','TheStatsAPI')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'co_synthetic','Synthetic League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name) VALUES(1,'se_synthetic','Synthetic Season')")
                con.execute("INSERT INTO clubs(provider_id,provider_team_id,name) VALUES(1,'tm_synthetic_home','Voorbeeld Thuis (synthetisch)')")
                con.execute("INSERT INTO clubs(provider_id,provider_team_id,name) VALUES(1,'tm_synthetic_away','Voorbeeld Uit (synthetisch)')")
                match_response = json.loads((ROOT / "tests/fixtures/match_page.json").read_text())
                self.assertEqual(import_clubs(con, 1, {"data":[{"id":"tm_synthetic_home","name":"Voorbeeld Thuis (synthetisch)"},{"id":"tm_synthetic_away","name":"Voorbeeld Uit (synthetisch)"} ]})["stored"], 2)
                match_id, _ = __import__("src.football_ai.ingestion", fromlist=["upsert_match"]).upsert_match(con, 1, 1, 1, match_response["data"][0])
                lineup = {"data":{"home":{"formation":"4-3-3","starting_xi":[{"player_id":"pl_s1","name":"Speler Een (synthetisch)","position":"FW","number":9},{"player_id":"pl_s2","name":"Speler Twee (synthetisch)","position":"MF","number":8}],"substitutes":[{"player_id":"pl_s3","name":"Speler Drie (synthetisch)","position":"DF","number":12}]},"away":{"formation":"4-4-2","starting_xi":[{"player_id":"pl_s4","name":"Speler Vier (synthetisch)","position":"GK","number":1}],"substitutes":[{"player_id":"pl_s5","name":"Speler Vijf (synthetisch)","position":"FW","number":19}]}}}
                self.assertEqual(import_lineups(con, 1, match_id, lineup)["stored"], 5)
                self.assertEqual(import_lineups(con, 1, match_id, lineup)["stored"], 5)
                players = {"data":[{"id":"pl_s1","name":"Speler Een (synthetisch)","position":"FW","current_team":{"id":"tm_synthetic_home","name":"Voorbeeld Thuis (synthetisch)"}}]}
                self.assertEqual(import_players(con, 1, players)["stored"], 1)
                player_stats = {"meta":{"detailed_stats":"available"},"data":[
                    {"player_id":"pl_s1","player_name":"Speler Een (synthetisch)","team_id":"tm_synthetic_home","position":"FW","minutes_played":90,"rating":8.2,"started":True,"played":True,"passing":{"assists":1},"shooting":{"goals":1}},
                    {"player_id":"pl_s3","player_name":"Speler Drie (synthetisch)","team_id":"tm_synthetic_home","position":"DF","minutes_played":12,"rating":6.1,"started":False,"played":True,"passing":{"assists":0},"shooting":{"goals":0}},
                    {"player_id":"pl_s4","player_name":"Speler Vier (synthetisch)","team_id":"tm_synthetic_away","position":"GK","minutes_played":None,"rating":None,"started":None,"played":None,"passing":{"assists":None},"shooting":{"goals":None}}]}
                self.assertEqual(import_match_player_stats(con, 1, match_id, player_stats)["stored"], 3)
                self.assertEqual(import_season_squad(con, 1, 1, 1, {"data":[{"id":"pl_s1","name":"Speler Een (synthetisch)"}]})["complete_roster"], False)
                season_stats = {"data":{"player_id":"pl_s1","player_name":"Speler Een (synthetisch)","team_id":"tm_synthetic_home","appearances":10,"starts":7,"minutes_played":612,"scoring":{"goals":3,"assists":2}}}
                self.assertEqual(import_player_season_stats(con, 1, 1, season_stats, "pl_s1")["stored"], 1)
                match_stats = {"meta":{"detailed_stats":"available"},"data":{"overview":{"all":{"home":8,"away":4},"first_half":{"home":4,"away":2},"second_half":{"home":4,"away":2}},"passing":{"all":{"home":None,"away":None}}}}
                self.assertEqual(import_match_stats(con, 1, match_id, match_stats)["stored"], 8)
                timeline = {"meta":{"coverage":"full"},"data":{"events":[
                    {"sequence":1,"minute":22,"extra_time":None,"period":"first_half","type":"goal","team":{"id":"tm_synthetic_home","name":"Voorbeeld Thuis (synthetisch)"},"player":{"id":"pl_s1","name":"Speler Een (synthetisch)"}},
                    {"sequence":2,"minute":55,"extra_time":None,"period":"second_half","type":"substitution","team":{"id":"tm_synthetic_home","name":"Voorbeeld Thuis (synthetisch)"},"player":{"id":"pl_s3","name":"Speler Drie (synthetisch)"}}]}}
                self.assertEqual(import_timeline(con, 1, match_id, timeline)["stored"], 2)
                self.assertEqual(import_goals_assists(con, 1, match_id, timeline)["stored"], 1)
                self.assertEqual(import_substitutions(con, 1, match_id, timeline)["stored"], 1)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM timeline_events WHERE match_id=?",(match_id,)).fetchone()[0],2)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM goals_assists WHERE match_id=?",(match_id,)).fetchone()[0],1)
                goal = con.execute("SELECT assist_id,assist_status FROM goals_assists WHERE match_id=?",(match_id,)).fetchone()
                self.assertEqual(tuple(goal),(None,"not_provided"))
                self.assertEqual(tuple(con.execute("SELECT minutes_played,goals,assists FROM player_match_stats WHERE player_id=(SELECT id FROM players WHERE provider_player_id='pl_s1')").fetchone()),(90,1,1))
                self.assertEqual(con.execute("SELECT value FROM match_stats WHERE stat_type='passing.all' AND club_id=1").fetchone()[0],None)
                self.assertEqual(tuple(con.execute("SELECT appearances,goals,assists FROM player_season_stats").fetchone()),(10,3,2))
                self.assertEqual(con.execute("SELECT COUNT(*) FROM season_squad_observations").fetchone()[0],5)

    def test_missing_lineup_stats_and_api_errors_are_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"coverage.sqlite3"; initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('stats','TheStatsAPI')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'co','League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name) VALUES(1,'se','Season')")
                fixture=json.loads((ROOT/"tests/fixtures/match_page.json").read_text())
                match_id,_=__import__("src.football_ai.ingestion",fromlist=["upsert_match"]).upsert_match(con,1,1,1,fixture["data"][0])
                self.assertEqual(import_lineups(con,1,match_id,{"data":{"home":None,"away":None}})["stored"],0)
                record_match_data_error(con,"match",match_id,"lineups","not_available","synthetic 404")
                missing={"meta":{"detailed_stats":"unavailable"},"data":[]}
                self.assertEqual(import_match_player_stats(con,1,match_id,missing)["provider_status"],"unavailable")
                self.assertEqual(import_match_stats(con,1,match_id,{"meta":{"detailed_stats":"unavailable"},"data":{}})["provider_status"],"unavailable")
                self.assertEqual(import_timeline(con,1,match_id,{"meta":{"coverage":"none"},"data":{"events":[]}})["coverage"],"none")
                self.assertEqual(con.execute("SELECT status FROM data_coverage WHERE data_type='lineups'").fetchone()[0],"not_available")
                self.assertEqual(con.execute("SELECT status FROM data_coverage WHERE data_type='player_match_stats'").fetchone()[0],"not_available")
                with self.assertRaises(ValueError): import_player_season_stats(con,1,1,{"data":{"player_id":"pl_wrong","scoring":{}}},"pl_expected")

    def test_squad_membership_and_card_stats_upsert_without_duplicate_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"squad.sqlite3"; initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('stats','TheStatsAPI')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'co','League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name,start_year) VALUES(1,'se','Season 2025/26',2025)")
                con.execute("INSERT INTO clubs(provider_id,provider_team_id,name) VALUES(1,'tm','Synthetic Club')")
                squad={"data":[{"id":"pl-one","name":"Synthetic Player","position":"MF","date_of_birth":"2001-02-03",
                    "nationality":"Testland","height_cm":181,"current_team":{"id":"tm","jersey_number":8}}]}
                first=import_season_squad_memberships(con,1,1,1,squad)
                second=import_season_squad_memberships(con,1,1,1,squad)
                self.assertEqual((first["stored"],second["stored"]),(1,1))
                self.assertEqual(con.execute("SELECT COUNT(*) FROM season_squad_memberships").fetchone()[0],1)
                self.assertEqual(tuple(con.execute("SELECT height_cm,nationality FROM players").fetchone()),(181.0,"Testland"))
                stats={"data":{"player_id":"pl-one","player_name":"Synthetic Player","team_id":"tm","appearances":20,
                    "starts":15,"minutes_played":1200,"scoring":{"goals":4,"assists":3},"discipline":{"yellow_cards":2,"red_cards":1}}}
                import_player_season_stats(con,1,1,stats,"pl-one")
                row=con.execute("SELECT appearances,starts,minutes_played,goals,assists,yellow_cards,red_cards FROM player_season_stats").fetchone()
                self.assertEqual(tuple(row),(20,15,1200,4,3,2,1))
                roster=club_roster(con,1,1)
                self.assertEqual((len(roster),roster.iloc[0].shirt_number,roster.iloc[0].goals),(1,8,4))

    def test_database_migration_and_reimport_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite3"
            initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('test','Test')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'comp_x','Test League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name) VALUES(1,'sn_x','Test Season')")
                fixture = json.loads((ROOT / "tests/fixtures/match_page.json").read_text())
                first = import_match_page(con, 1, 1, 1, fixture)
                again = import_match_page(con, 1, 1, 1, fixture)
                self.assertEqual(first["fetched"], 1)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM matches").fetchone()[0], 1)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM clubs").fetchone()[0], 2)
                self.assertEqual(again["fetched"], 1)
                self.assertEqual((first["inserted"], first["updated"]), (1, 0))
                self.assertEqual((again["inserted"], again["updated"]), (0, 1))
                self.assertEqual(tuple(con.execute("SELECT home_score,away_score,result FROM matches").fetchone()), (2,1,"H"))
                self.assertEqual(con.execute("SELECT COUNT(*) FROM data_coverage WHERE status='available'").fetchone()[0], 1)
            backup = backup_database(path, Path(tmp) / "copy.sqlite3")
            with connect(backup) as copied:
                self.assertEqual(copied.execute("SELECT COUNT(*) FROM matches").fetchone()[0], 1)

    def test_validation_rejects_same_club_and_keeps_null_scores(self):
        base = {"id":"mt_x","status":"scheduled","utc_date":"2025-08-01T10:00:00Z","home_team":{"id":"tm_a"},"away_team":{"id":"tm_b"},"score":{}}
        self.assertIsNone(validate_match(base)["home_score"])
        base["away_team"]["id"] = "tm_a"
        with self.assertRaises(ValueError):
            validate_match(base)

    def test_invalid_fixture_is_saved_to_quarantine(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.sqlite3"
            initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('test','Test')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'comp_x','Test League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name) VALUES(1,'sn_x','Test Season')")
                bad = {"id":"mt_bad","status":"finished","home_team":{"id":"tm_x"},"away_team":{"id":"tm_x"},"score":{"home":1,"away":0}}
                result = import_match_page(con, 1, 1, 1, {"data":[bad]})
                self.assertEqual(len(result["invalid"]), 1)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM invalid_records").fetchone()[0], 1)

    def test_disabled_api_does_not_send_request(self):
        def should_not_run(*args): raise AssertionError("Transport was unexpectedly called")
        client = TheStatsAPI(api_key="placeholder", enabled=False, transport=should_not_run)
        with self.assertRaises(ProviderError) as caught: client.competitions()
        self.assertEqual(caught.exception.category, "not_available")

    def test_api_mock_and_auth_error(self):
        calls = []
        def ok(url, headers, timeout):
            calls.append((url, headers))
            return 200, {}, b'{"data": []}'
        self.assertEqual(TheStatsAPI("fake-test-token", True, ok).competitions()["data"], [])
        self.assertEqual(calls[0][0], "https://api.thestatsapi.com/api/football/competitions")
        self.assertEqual(calls[0][1]["Authorization"], "Bearer fake-test-token")
        def unauthorized(url, headers, timeout):
            return 401, {}, b'{"error":{"code":"unauthorized","message":"bad key"}}'
        with self.assertRaises(ProviderError) as caught:
            TheStatsAPI("fake", True, unauthorized).competitions()
        self.assertEqual(caught.exception.category, "auth_error")
        def exhausted(url, headers, timeout):
            return 429, {"Retry-After":"3600"}, b'{"error":{"code":"USAGE_LIMIT_EXCEEDED","message":"quota"}}'
        with self.assertRaises(ProviderError) as caught:
            TheStatsAPI("fake", True, exhausted).competitions()
        self.assertEqual(caught.exception.category, "quota_exceeded")

    def test_api_rate_limit_retries_only_temporary_rate_limit(self):
        responses = [(429, {"Retry-After":"1"}, b'{"error":{"code":"RATE_LIMITED","message":"wait"}}'), (200, {}, b'{"data":[]}')]
        sleeps, calls = [], []
        def transport(*args):
            calls.append(1)
            return responses.pop(0)
        client = TheStatsAPI("fake", True, transport, sleep=sleeps.append)
        self.assertEqual(client.competitions()["data"], [])
        self.assertEqual(len(calls), 2)
        self.assertEqual(sleeps, [1])

    def test_legacy_prediction_regression_values(self):
        self.assertAlmostEqual(poisson_kans(1.0, 2), 0.18393972058572117, places=14)
        stats = {"A":{"aanval":1.0,"verdediging":1.0},"B":{"aanval":1.0,"verdediging":1.0}}
        output = voorspel("A", "B", 1.0, 1.0, stats, max_goals=2)
        self.assertAlmostEqual(output[0], 1.0)
        self.assertAlmostEqual(output[1], 1.0)
        self.assertEqual(output[5][:2], (0, 0))

    def test_legacy_functions_are_ast_identical_to_backup(self):
        backup = ROOT / "tests/fixtures/legacy_prediction_source.py"
        old_tree = ast.parse(backup.read_text(encoding="utf-8"))
        new_tree = ast.parse((ROOT / "src/football_ai/models/legacy_bundesliga.py").read_text(encoding="utf-8"))
        names = {"bouw_model", "poisson_kans", "voorspel"}
        old = {node.name: ast.dump(node, include_attributes=False) for node in old_tree.body if isinstance(node, ast.FunctionDef) and node.name in names}
        new = {node.name: ast.dump(node, include_attributes=False) for node in new_tree.body if isinstance(node, ast.FunctionDef) and node.name in names}
        self.assertEqual(old, new)

    def test_readme_and_devcontainer_keep_official_entrypoint(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        devcontainer = (ROOT / ".devcontainer/devcontainer.json").read_text(encoding="utf-8")
        self.assertIn("streamlit run bundesliga_app.py", readme)
        self.assertIn('"server": "streamlit run bundesliga_app.py"', devcontainer)

    def test_streamlit_app_renders_empty_state_without_exception(self):
        from streamlit.testing.v1 import AppTest
        from src.football_ai import config
        with tempfile.TemporaryDirectory() as tmp:
            config.DATABASE_PATH = Path(tmp) / "empty.sqlite3"
            app = AppTest.from_file(str(ROOT / "bundesliga_app.py")).run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            self.assertEqual(app.radio[0].options,["Home","Clubs & Spelers"])
            self.assertNotIn("Datacentrum", app.radio[0].options)

    def test_streamlit_rejects_same_home_and_away_team(self):
        from streamlit.testing.v1 import AppTest
        from src.football_ai import config
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ui.sqlite3"
            initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('test','Test')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'comp_x','Test League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name) VALUES(1,'sn_x','Test Season')")
                fixture = json.loads((ROOT / "tests/fixtures/match_page.json").read_text())
                import_match_page(con, 1, 1, 1, fixture)
            config.DATABASE_PATH = path
            app = AppTest.from_file(str(ROOT / "bundesliga_app.py")).run(timeout=30)
            self.assertEqual(len(app.exception), 0)
            app.query_params["admin"]="1"; app.run()
            app.radio[0].set_value("Voorspelling").run()
            home=next(item for item in app.selectbox if item.key=="prediction_home")
            away=next(item for item in app.selectbox if item.key=="prediction_away")
            away.select(home.value).run()
            self.assertTrue(any("Kies twee verschillende clubs." in item.value for item in app.warning))
            button=next(item for item in app.button if item.label=="Voorspel wedstrijd")
            self.assertTrue(button.disabled)

    def test_streamlit_renders_populated_imported_detail_pages(self):
        from streamlit.testing.v1 import AppTest
        from src.football_ai import config
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"populated.sqlite3"; initialize_database(path)
            with connect(path) as con:
                con.execute("INSERT INTO providers(code,name) VALUES('stats','TheStatsAPI')")
                con.execute("INSERT INTO competitions(provider_id,provider_competition_id,name) VALUES(1,'co','Synthetic League')")
                con.execute("INSERT INTO seasons(competition_id,provider_season_id,name,status) VALUES(1,'se','Synthetic Season','active')")
                fixture=json.loads((ROOT/"tests/fixtures/match_page.json").read_text())
                from src.football_ai.ingestion import upsert_match
                mid,_=upsert_match(con,1,1,1,fixture["data"][0])
                import_lineups(con,1,mid,{"data":{"home":{"starting_xi":[{"player_id":"p1","name":"Synthetic Player One"}],"substitutes":[]},"away":{"starting_xi":[],"substitutes":[]}}})
                import_match_player_stats(con,1,mid,{"meta":{"detailed_stats":"available"},"data":[{"player_id":"p1","player_name":"Synthetic Player One","team_id":"tm_synthetic_home","minutes_played":45,"rating":7.0,"passing":{"assists":1},"shooting":{"goals":0}}]})
                import_timeline(con,1,mid,{"meta":{"coverage":"full"},"data":{"events":[{"sequence":1,"minute":20,"period":"first_half","type":"substitution","team":{"id":"tm_synthetic_home"},"player":{"id":"p1","name":"Synthetic Player One"}}]}})
            config.DATABASE_PATH=path
            app=AppTest.from_file(str(ROOT/"bundesliga_app.py")).run(timeout=30)
            self.assertEqual(len(app.exception),0)
            self.assertEqual(app.radio[0].options,["Home","Clubs & Spelers"])
            app.radio[0].set_value("Home").run()
            self.assertEqual(len(app.exception),0)
            for page in ["Clubs & Spelers","Home"]:
                app.radio[0].set_value(page).run(timeout=30)
                self.assertEqual(len(app.exception),0,f"Gevulde pagina {page} gaf een exception")
            app.query_params["admin"]="1"; app.run(timeout=30)
            app.radio[0].set_value("Datacentrum").run(timeout=30)
            self.assertEqual(len(app.exception),0,"Gevulde beheerpagina gaf een exception")
            app.radio[0].set_value("Clubs & Spelers").run(timeout=30)
            app.radio[1].set_value("Spelers").run(timeout=30)
            search=next(item for item in app.text_input if item.key=="player_search")
            search.set_value("Synthetic Player One").run(timeout=30)
            self.assertEqual(len(app.exception),0,"Speler zoeken gaf een exception")
            self.assertTrue(any("Synthetic Player One" in item.value for item in app.markdown))


if __name__ == "__main__":
    unittest.main()
