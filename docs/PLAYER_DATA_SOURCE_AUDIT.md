# Onderzoek spelersdatabronnen voor Football AI

Bijgewerkt: 24 december 2026

## Doel

De pagina **Clubs & Spelers** vullen met echte, controleerbare Bundesliga-spelersgegevens. Dit document maakt onderscheid tussen data die daadwerkelijk beschikbaar is en data die alleen via een andere bron of toestemming kan worden verkregen.

## Bevindingen

### 1. OpenFootball Deutschland — geschikt voor wedstrijdhistorie; beperkte rosterdekking

- Repository: https://github.com/openfootball/deutschland
- Licentie: public domain volgens de repository (data, schema en scripts).
- De repository bevat Bundesliga-seizoensmappen van 2010/11 tot en met 2026/27.
- De README toont ook een voorbeeld van een Bayern-selectie met rugnummers, posities, nationaliteiten en jaartallen.
- De hoofddekking bestaat uit fixtures en uitslagen. De README-voorbeeldselectie bewijst op zichzelf niet dat voor ieder seizoen en iedere club een volledige, actuele selectie beschikbaar is.
- Besluit: veilige kandidaat om wedstrijddata te hergebruiken en eerst per seizoensmap te inspecteren op echte club-rosterbestanden. Niet presenteren als volledige spelersdatabase voordat de bestanden en aantallen zijn gecontroleerd.

### 2. OpenFootball Players — bruikbare biografische aanvullingen, geen clubselecties

- Repository: https://github.com/openfootball/players
- Licentie: CC0-1.0.
- Bevat namen, posities, lengte, geboortedatum en geboorteplaats, gegroepeerd per land.
- Bevat geen betrouwbare club- of seizoenstoewijzing in het beschreven formaat.
- Besluit: kan alleen als aanvullende bron worden gebruikt na gecontroleerde persoonsmatching. Niet gebruiken om te beweren dat iemand bij een bepaalde Bundesliga-club speelt.

### 3. OpenFootballBase-Data — mogelijke selectiedata met bronvermelding

- Repository: https://github.com/florentfougeres/OpenFootballBase-Data
- De projectdocumentatie beschrijft clubselecties per land/competitie/seizoen en een datarelease met schema en manifest.
- De documentatie vermeldt Wikipedia-bronnen voor selectieregels (CC BY-SA 4.0), Wikidata (CC0) en OpenFootball (public domain).
- Besluit: veelbelovende kandidaat voor historische selecties. Voor import moet eerst de actuele release worden opgehaald en het manifest/schema worden gecontroleerd. Behoud per rij de bronpagina/revisie en volg de CC BY-SA-attributie- en share-alikevoorwaarden voor afgeleide selectiedata.

### 4. IMPECT Open Data — niet gebruiken voor deze toepassing

- Repository: https://github.com/ImpectAPI/open-data
- Bevat Bundesliga 2023/24-data, waaronder line-ups, wissels, spelersinformatie en wedstrijd-KPI's.
- De meegeleverde voorwaarden beperken het gebruik tot niet-commercieel onderzoek/analyses.
- Besluit: niet importeren of in een publiek/commercieel product opnemen zonder expliciete aanvullende toestemming.

### 5. Historische Transfermarkt-afgeleide datasets — niet als standaardbron gebruiken

- Repository: https://github.com/ewenme/squads
- Bevat historische Europese selecties, inclusief Duitse Bundesliga, voor seizoenen 2004/05 t/m 2020/21.
- De repository beschrijft dat de data van Transfermarkt is verzameld.
- Een openbare GitHub-repository betekent niet automatisch dat de onderliggende gegevens vrij hergebruikt mogen worden.
- Besluit: niet importeren zonder controle van de oorspronkelijke rechten en voorwaarden.

### 6. 11footy dataset — niet gebruiken voor een commercieel product

- Repository: https://github.com/fm-devlab/11footy-dataset
- Bevat uitgebreide match-, event-, lineup- en spelersdata.
- De vermelde licentie is CC BY-NC 4.0 (niet-commercieel).
- Besluit: niet importeren voor een product dat mogelijk commercieel wordt gebruikt.

## Aanbevolen uitvoeringsvolgorde

1. Inspecteer de OpenFootball Deutschland seizoensmappen en bepaal welke roster-/clubbestanden werkelijk bestaan.
2. Inspecteer OpenFootballBase-Data manifest en schema; bepaal exacte Bundesliga-seizoensdekking.
3. Importeer alleen selectieregels waarvan bron, seizoen en club expliciet bekend zijn.
4. Gebruik OpenFootball Players alleen voor biografische velden na conservatieve matching; sla onzekere matches over.
5. Voeg per geïmporteerd record bron, bron-URL, licentie, seizoen en importdatum toe.
6. Houd onbekende waarden NULL. Maak nooit zelf een positie, geboortedatum, rugnummer, nationaliteit, minuten, assists of optredens aan.
7. Test deduplicatie en conflicterende bronwaarden voordat de dataset in de bezoekersinterface wordt getoond.

## Huidige projectstatus

De repository bevat al tabellen voor spelers, seizoensselectiekoppelingen en seizoensstatistieken. De bestaande database-status uit het eerdere projectrapport is 612 wedstrijden, 23 clubs, 455 namen uit doelpunt-events en 1.278 doelpunt-events. Dat zijn geen volledige selecties en geen bewijs van optredens.

Deze broninventarisatie heeft geen live spelersdata in de SQLite-database geïmporteerd. De GitHub-repository bevat geen lokale Codespaces-database; een data-import moet later in de Codespaces-runtime of een andere geautoriseerde uitvoeromgeving plaatsvinden.

## Bronnen

- OpenFootball Deutschland: https://github.com/openfootball/deutschland
- OpenFootball Players: https://github.com/openfootball/players
- OpenFootballBase-Data: https://github.com/florentfougeres/OpenFootballBase-Data
- IMPECT Open Data: https://github.com/ImpectAPI/open-data
- Historical squads dataset: https://github.com/ewenme/squads
- 11footy dataset: https://github.com/fm-devlab/11footy-dataset
