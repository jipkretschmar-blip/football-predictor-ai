"""TheStatsAPI read-only client. Disabled by default; never logs the bearer key."""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from src.football_ai.config import API_BASE_URL, LIVE_API_ENABLED, REQUEST_TIMEOUT


class ProviderError(Exception):
    def __init__(self, category, message, status=None):
        super().__init__(message)
        self.category, self.status = category, status


class TheStatsAPI:
    def __init__(self, api_key=None, enabled=None, transport=None, base_url=None, timeout=None, sleep=time.sleep):
        self.api_key = api_key if api_key is not None else os.getenv("THESTATSAPI_API_KEY")
        self.enabled = LIVE_API_ENABLED if enabled is None else bool(enabled)
        self.transport = transport or self._urlopen
        self.base_url = (base_url or API_BASE_URL).rstrip("/")
        self.timeout = REQUEST_TIMEOUT if timeout is None else timeout
        self.sleep = sleep

    @staticmethod
    def _urlopen(url, headers, timeout):
        req = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return response.status, response.headers, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers, exc.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderError("temporary_error", "Provider niet bereikbaar") from exc

    def get(self, path, params=None, retries=2):
        if not self.enabled:
            raise ProviderError("not_available", "Live API staat uit; er is geen verzoek verstuurd")
        if not self.api_key:
            raise ProviderError("auth_error", "THESTATSAPI_API_KEY ontbreekt")
        query = urllib.parse.urlencode(params or {}, doseq=True)
        url = self.base_url + "/" + path.lstrip("/") + ("?" + query if query else "")
        headers = {"Authorization": "Bearer " + self.api_key, "Accept": "application/json"}
        attempt = 0
        while True:
            status, response_headers, payload = self.transport(url, headers, self.timeout)
            try:
                body = json.loads(payload.decode("utf-8")) if payload else {}
            except (UnicodeDecodeError, ValueError) as exc:
                raise ProviderError("invalid", "Provider gaf geen geldige JSON-respons", status) from exc
            if 200 <= status < 300:
                if not isinstance(body, dict):
                    raise ProviderError("invalid", "JSON-respons heeft onverwacht hoofdtype", status)
                return body
            error = body.get("error", {}) if isinstance(body, dict) else {}
            code = error.get("code", "http_error")
            message = error.get("message", "Providerfout")
            if status == 429 and code == "RATE_LIMITED" and attempt < retries:
                delay = int(response_headers.get("Retry-After", "1"))
                self.sleep(max(1, min(delay, 60)))
                attempt += 1
                continue
            category = "auth_error" if status in (401, 403) else "not_available" if status == 404 else "quota_exceeded" if status == 429 and code == "USAGE_LIMIT_EXCEEDED" else "temporary_error" if status >= 500 or status == 429 else "invalid"
            raise ProviderError(category, f"{status} {code}: {message}", status)

    def competitions(self, **params): return self.get("football/competitions", params)
    def seasons(self, competition_id): return self.get(f"football/competitions/{competition_id}/seasons")
    def matches(self, competition_id, season_id, **params): return self.get("football/matches", dict(competition_id=competition_id, season_id=season_id, **params))
    def match(self, match_id): return self.get(f"football/matches/{match_id}")
    def team(self, team_id): return self.get(f"football/teams/{team_id}")
    def teams(self, **params): return self.get("football/teams", params)
    def team_players(self, team_id): return self.get(f"football/teams/{team_id}/players")
    def team_season_stats(self, team_id, season_id): return self.get(f"football/teams/{team_id}/stats", {"season_id": season_id})
    def players(self, **params): return self.get("football/players", params)
    def player(self, player_id): return self.get(f"football/players/{player_id}")
    def lineups(self, match_id): return self.get(f"football/matches/{match_id}/lineups")
    def timeline(self, match_id): return self.get(f"football/matches/{match_id}/timeline")
    def match_stats(self, match_id): return self.get(f"football/matches/{match_id}/stats")
    def match_player_stats(self, match_id, **params): return self.get(f"football/matches/{match_id}/player-stats", params)
    def player_season_stats(self, player_id, season_id, competition_id=None):
        params = {"season_id": season_id}
        if competition_id is not None: params["competition_id"] = competition_id
        return self.get(f"football/players/{player_id}/stats", params)
    def coverage(self, competition_id): return self.get(f"coverage/leagues/{competition_id}")
