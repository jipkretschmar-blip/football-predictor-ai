"""Small, public OpenLigaDB client. The API needs no key; callers control cadence."""
import json
import time
import urllib.error
import urllib.request


BASE_URL = "https://api.openligadb.de"


class OpenLigaDBError(Exception):
    pass


class OpenLigaDB:
    def __init__(self, transport=None, timeout=15, sleep=time.sleep):
        self.transport = transport or self._urlopen
        self.timeout = timeout
        self.sleep = sleep
        self._last_request = None

    @staticmethod
    def _urlopen(url, headers, timeout):
        request = urllib.request.Request(url, headers=headers, method="GET")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise OpenLigaDBError("OpenLigaDB is tijdelijk niet bereikbaar") from exc

    def get(self, path):
        # Provider guidance caps live polling and asks for sparse, cached access.
        if self._last_request is not None:
            delay = 1.1 - (time.monotonic() - self._last_request)
            if delay > 0:
                self.sleep(delay)
        self._last_request = time.monotonic()
        url = f"{BASE_URL}/{path.lstrip('/')}"
        for attempt in range(3):
            status, payload = self.transport(url, {"Accept": "application/json", "User-Agent": "FootballAI/1.0 (+https://github.com/jipkretschmar-blip/football-predictor-ai; contact via GitHub)"}, self.timeout)
            if status < 200 or status >= 300:
                if status in (429, 500, 502, 503, 504) and attempt < 2:
                    self.sleep(2 ** attempt)
                    continue
                raise OpenLigaDBError(f"OpenLigaDB gaf HTTP {status}")
            break
        try:
            value = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise OpenLigaDBError("OpenLigaDB gaf ongeldige JSON terug") from exc
        return value

    def leagues_for_year(self, year):
        value = self.get(f"getavailableleagues/{int(year)}")
        if not isinstance(value, list):
            raise OpenLigaDBError("Seizoensrespons heeft geen lijststructuur")
        return value

    def matches(self, year):
        value = self.get(f"getmatchdata/bl1/{int(year)}")
        if not isinstance(value, list):
            raise OpenLigaDBError("Wedstrijdrespons heeft geen lijststructuur")
        return value
