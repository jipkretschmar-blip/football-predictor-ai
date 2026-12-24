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

De bezoekersnavigatie heeft twee pagina's:

- **Home:** kies seizoen, thuisclub en uitclub; bekijk de bestaande voorspelling, onderlinge historische wedstrijden en aankomende Bundesliga-wedstrijden.
- **Clubs & Spelers:** zoek clubs, bekijk hun wedstrijdhistorie en eventuele geïmporteerde seizoensselectieregels; zoek/filter spelers en open een profiel met uitsluitend beschikbare databasegegevens.

Technische beheerpagina's (Statistieken, Voorspelling en Datacentrum) blijven behouden en zijn alleen zichtbaar met `?admin=1`. Deze route is verborgen voor bezoekers, maar is **geen beveiligde login**. De Datacentrum-pagina behoudt de expliciete OpenLigaDB-import; niets wordt automatisch gedownload bij starten.

De bestaande functies `bouw_model()`, `poisson_kans()` en `voorspel()` blijven behouden. Spelersinformatie ontbreekt waar er geen betrouwbare brondata is; geobserveerde doelpuntenmakers worden niet als volledige selectie gepresenteerd.

De huisstijl gebruikt lokale CSS en standaard Streamlit-componenten. Logo’s en profielbeelden zijn niet getoond omdat gebruiksrechten niet zijn bevestigd. De layout past zich aan smallere schermen aan; tabellen kunnen horizontaal scrollen.

## Projectstructuur

```text
bundesliga_app.py                 Streamlit-hoofdapp en schermrouting
src/football_ai/ingestion.py      Idempotente import- en validatie-opslag
src/football_ai/providers/        OpenLigaDB- en TheStatsAPI-clients
src/football_ai/services/        Expliciete, idempotente OpenLigaDB-seizoensimport
src/football_ai/repositories/     SQLite- en analyticsquery’s
src/football_ai/models/           Behouden legacy-voorspellingsberekeningen
migrations/                       Opeenvolgende SQLite-schemawijzigingen
tests/                            Synthetische tests en fixtures
data/                             Lokale SQLite-database
```

## Database

`migrations/001_initial.sql` maakt provider, competitie, seizoen, club, speler, wedstrijd, opstelling, spelersstatistieken, goal-/assist-events, wissels, wedstrijdstatistieken, coverage, importruns en quarantaine aan. `002_detailed_import.sql` voegt seizoenswaarnemingen en timeline-events toe; `004_goal_club.sql` koppelt doelpunten aan de bronclub; `005_player_rosters.sql` voegt lengte, kaarten en seizoensselectiekoppelingen toe.

Provider-ID’s worden als tekst bewaard. Unieke constraints ondersteunen herhaalde imports. `NULL` blijft onderscheiden van nul. De querylaag gebruikt parameters voor zoek- en filterwaarden. De applicatie haalt bij openen geen externe gegevens op. Een herhaalde OpenLigaDB-import wordt zes uur hergebruikt; een expliciete verversing kan in Datacentrum worden aangevinkt.

## Echte data importeren

Open **Datacentrum** via `?admin=1`, kies een Bundesliga-seizoen-startjaar en klik **Importeer Bundesliga**. Dit maakt één GET-verzoek naar OpenLigaDB voor die jaargang. Importeren is opt-in; de app doet geen downloads op de achtergrond. Fixtures en uitslagen worden op provider-ID bijgewerkt in plaats van gedupliceerd. Beschikbare goal events worden opgeslagen; spelers verschijnen alleen wanneer ze als doelpuntenmaker in de bron voorkomen. Ontbrekende opstellingen, minuten, assists en uitgebreide statistieken blijven niet beschikbaar.

OpenLigaDB publiceert de sportdata onder **ODbL 1.0**, ook voor commercieel gebruik, met verplichte bronvermelding. Bij publieke herdistributie van een gewijzigde database geldt share-alike. De API is momenteel gratis en zonder registratie; de aanbieder vraagt om weinig verzoeken, lokaal cachen en exponentiële backoff bij storingen. De data is community-invoer zonder volledigheids- of nauwkeurigheidsgarantie. Clubnamen, logo’s en externe afbeeldingen vallen niet onder de ODbL; deze app laadt geen logo’s. Bronvermelding staat in Datacentrum.

De geïmporteerde spelers zijn uitsluitend geobserveerde doelpuntenmakers, geen complete historische selecties. OpenLigaDB levert hier geen volledige spelersprofielen, basisspelers, bank, wissels, minuten, assists of uitgebreide team-/wedstrijdstatistieken. Geen ontbrekend veld wordt als nul ingevuld.

## API-configuratie en dekking

TheStatsAPI-verkeer is standaard uitgeschakeld. Voor later gebruik kan lokaal `.env.example` worden gekopieerd naar `.env`; de client vereist `THESTATSAPI_ENABLED=true` en `THESTATSAPI_API_KEY`. Zet geheimen nooit in code, screenshots of Git.

TheStatsAPI is standaard uitgeschakeld. De officiële Bundesliga-pagina claimt 30 seizoenen vanaf 1996 en spelerstatistieken; de algemene coverage-pagina beschrijft voor grote competities tien jaar en geeft een afwijkende dekking. Dit is nog niet onafhankelijk per wedstrijd gecontroleerd.

De [TheStatsAPI-voorwaarden](https://www.thestatsapi.com/terms) vereisen een account en minimaal 18 jaar (of lokale meerderjarigheid). De API is dus niet ingeschakeld of aangeroepen. Officiële prijzen beginnen volgens de Bundesliga-pagina bij $50 per maand. Betaalde plannen geven onder voorwaarden gebruik in eigen producten, maar verbieden ruwe bulk-herpublicatie en geven geen afzonderlijke logo-/beeldrechten.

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

- De volledigheid van OpenLigaDB verschilt per seizoen; importaantallen zijn geen garantie op volledige dekking.
- Een club bij een spelersprofiel kan een laatste historische waarneming zijn, geen actuele transferstatus.
- TheStatsAPI-dekking en rechten zijn nog niet getest met een account of API-key.
- Profielafbeeldingen en clublogo’s zijn niet opgenomen zolang rechten ontbreken.
- Historische spelersselecties kunnen niet uit de gedocumenteerde huidige team-rosterroute worden afgeleid.
- Voorspellingsberekeningen zijn behouden; nieuwe spelersstatistieken zijn niet aan het model toegevoegd.

---

Football AI · Jip Kretschmar
