# Bundesliga Football AI

**Football AI** is een Streamlit-app voor het verkennen van lokaal opgeslagen Bundesliga-wedstrijden, clubs, spelers en statistieken. `bundesliga_app.py` is de officiële hoofdapp (**Bundesliga Football AI**). De interface toont alleen gegevens uit de lokale SQLite-database en houdt ontbrekende dekking zichtbaar.

- Ontwikkelaar: Jip Kretschmar (`jipkretschmar-blip`)
- Repository: [football-predictor-ai](https://github.com/jipkretschmar-blip/football-predictor-ai)
- Hoofdcompetitie: Bundesliga

## Installeren en starten

Vereist Python 3.9 of nieuwer. Vanuit de projectmap:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
streamlit run bundesliga_app.py
```

De Dev Container gebruikt dezelfde hoofdapp. De database wordt bij eerste start aangemaakt op `data/football_ai.sqlite3`. Stel `FOOTBALL_AI_DB` in om een ander lokaal pad te gebruiken.

## GitHub Codespaces

Open de repository op GitHub en kies **Code → Codespaces → Create codespace on main**. De Dev Container installeert `requirements.txt`, opent `bundesliga_app.py` en start de app op poort 8501. Als automatisch starten uitstaat, voer in de Codespaces-terminal uit:

```bash
streamlit run bundesliga_app.py
```

## Interface

- **Dashboard:** aantallen seizoenen, clubs, spelers, wedstrijden en statistiekrecords, met seizoensgrafieken en recente wedstrijden.
- **Wedstrijden:** filter op seizoen, club, status en datum; doorzoek clubnamen en open opstellingen, uitslagen, goals, timeline en beschikbare wedstrijd-/spelersstatistieken.
- **Clubs:** filter en open historie, goals voor/tegen binnen de gekozen periode en spelers die aan de club zijn gekoppeld.
- **Spelers:** zoek spelers, filter seizoensstatistieken en bekijk minuten, goals, assists en wedstrijdhistorie waar die gegevens bestaan.
- **Statistieken:** goals per club, seizoenstotalen, uitslagen en beschikbare spelersstatistieken.
- **Datacentrum:** aantallen per seizoen, coverage-statussen, importruns en ongeldige records. De knop voor lokale controle start geen API-download.
- **Voorspelling:** gebruikt de behouden bestaande functies `bouw_model()`, `poisson_kans()` en `voorspel()`.

De huisstijl gebruikt lokale CSS en standaard Streamlit-componenten. Logo’s en profielbeelden zijn niet getoond omdat gebruiksrechten niet zijn bevestigd. De layout past zich aan smallere schermen aan; tabellen kunnen horizontaal scrollen.

## Projectstructuur

```text
bundesliga_app.py                 Streamlit-hoofdapp en schermrouting
src/football_ai/ingestion.py      Idempotente import- en validatie-opslag
src/football_ai/providers/        TheStatsAPI read-only client
src/football_ai/repositories/     SQLite- en analyticsquery’s
src/football_ai/models/           Behouden legacy-voorspellingsberekeningen
migrations/                       Opeenvolgende SQLite-schemawijzigingen
tests/                            Synthetische tests en fixtures
data/                             Lokale SQLite-database
```

## Database

`migrations/001_initial.sql` maakt provider, competitie, seizoen, club, speler, wedstrijd, opstelling, spelersstatistieken, goal-/assist-events, wissels, wedstrijdstatistieken, coverage, importruns en quarantaine aan. `002_detailed_import.sql` voegt seizoenswaarnemingen, timeline-events en wedstrijdgoals/-assists per speler toe.

Provider-ID’s worden als tekst bewaard. Unieke constraints ondersteunen herhaalde imports. `NULL` blijft onderscheiden van nul. De querylaag gebruikt parameters voor zoek- en filterwaarden. De applicatie haalt bij openen geen externe gegevens op.

## API-configuratie en dekking

TheStatsAPI-verkeer is standaard uitgeschakeld. Voor later gebruik kan lokaal `.env.example` worden gekopieerd naar `.env`; de client vereist `THESTATSAPI_ENABLED=true` en `THESTATSAPI_API_KEY`. Zet geheimen nooit in code, screenshots of Git.

Er is in deze bouw geen echte API-key gebruikt en geen live verzoek gedaan. Synthetische waarden komen alleen in tests voor. De [TheStatsAPI Bundesliga-pagina](https://www.thestatsapi.com/football/league/bundesliga) claimt dekking over 30 seizoenen vanaf 1996 en spelerstatistieken, terwijl de [algemene coverage-pagina](https://www.thestatsapi.com/coverage) voor de Bundesliga een andere seizoensdiepte laat zien. Daarom zijn de exacte seizoenen en velden per fixture nog niet als live dekking geverifieerd.

De gepubliceerde [TheStatsAPI-voorwaarden](https://www.thestatsapi.com/terms) stellen dat betaalde plannen commercieel gebruik in eigen apps toestaan en dat opgehaalde data na beëindiging bewaard mag worden voor eigen toepassingen, analyses en modellen. Ze verbieden onder meer doorverkoop of bulk-herpublicatie van ruwe data. Die voorwaarden geven geen afzonderlijke licentie voor clublogo’s, spelerbeelden of andere rechten van derden. De provider vermeldt ook dat API-gebruik een account vereist en dat gebruikers 18 jaar of de lokale meerderjarigheidsleeftijd moeten hebben. Er is geen account, proefperiode of abonnement geactiveerd; live dekking en app-specifieke rechten moeten vooraf bevestigd blijven.

De gedocumenteerde teamselectie-route levert een huidige selectie en is geen bewijs voor historische rosters. `season_squad_observations` bevat daarom spelers die in geïmporteerde wedstrijddata zijn waargenomen, geen gegarandeerd volledige seizoensselectie. De timeline documenteert geen assist-naar-goal-koppeling of wissel-in/wissel-uit-paar; de UI leidt die informatie niet af.

## Tests

```bash
python -m unittest discover -s tests -v
python -m compileall -q bundesliga_app.py src tests
python -m pip check
```

De tests gebruiken synthetische API-antwoorden en tijdelijke SQLite-databases. Ze doen geen netwerkverzoeken.

## Back-up

Maak vóór databaseonderhoud een consistente SQLite-back-up:

```bash
python -c "from src.football_ai.repositories.database import backup_database; backup_database('data/football_ai.sqlite3', 'data/football_ai.backup.sqlite3')"
```

## Bekende beperkingen

- Zonder import blijft de interface leeg; er zijn geen fictieve Bundesliga-records ingebouwd.
- De volledigheid van API-data is per seizoen en fixture nog niet live gecontroleerd.
- Profielafbeeldingen en clublogo’s zijn niet opgenomen zolang rechten ontbreken.
- Historische spelersselecties kunnen niet uit de gedocumenteerde huidige team-rosterroute worden afgeleid.
- Voorspellingsberekeningen zijn behouden; nieuwe spelersstatistieken zijn niet aan het model toegevoegd.

---

Football AI · Jip Kretschmar
