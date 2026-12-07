# PS5 Checker

Houdt de PS5-consoles in de Nederlandse PlayStation-winkel in de gaten ([playstation.com/nl-nl](https://www.playstation.com/nl-nl/consoles/ps5/shop-all/)) en waarschuwt je zodra er een weer op voorraad is. De productpagina gaat dan direct open in je browser, je hoort een geluid en je ziet een pop-up.

## Wat je nodig hebt
- Windows met Microsoft Edge
- Python 3.10 of nieuwer ([downloaden](https://www.python.org/downloads/); vink bij het installeren "Add python.exe to PATH" aan)

Verder hoef je niets te installeren: de eerste keer dat je `start.bat` start, installeert hij zelf wat nodig is (Playwright).

## Gebruiken
1. Kies een versie en dubbelklik op de `start.bat` in die map:
   - **Versie a - Snelle scans**: checkt de refurbished PS5 Pro, de PS5 digitale editie (slim) en de PS5 Console 1 TB elke 30 sec, de consoles in `watchlist.json` elke minuut en alle andere consoles elke 15 min.
   - **Versie b - Langzame scans**: checkt alle consoles elke 5 min.
2. Laat het zwarte consolevenster open staan; dat doet het checken.
3. De statuspagina opent in je browser. Klik er één keer op om het geluid aan te zetten.

Komt er een console op voorraad, dan gaat de pagina meteen open in je browser. Wees snel: de voorraad is vaak binnen een minuut weer weg.

Welke consoles versie A in de gaten houdt (en welke elke 30 sec), pas je aan in `Versie a - Snelle scans/watchlist.json`.

## Verversingstijden aanpassen
Open `start.bat` in Kladblok (rechtsklik → Bewerken) en verander de getallen op de regel die met `python` begint. Alle getallen zijn in seconden. Start `start.bat` daarna opnieuw.

**Versie A** (`Versie a - Snelle scans/start.bat`):
```
python "%~dp0checker.py" --fast-interval 30 --interval 60 --shop-interval 900
```
- `--fast-interval 30`: de consoles met `"fast": true` in `watchlist.json` (refurbished PS5 Pro, digitale editie slim, PS5 Console 1 TB), elke 30 sec
- `--interval 60`: de andere consoles in `watchlist.json`, elke minuut
- `--shop-interval 900`: alle andere consoles in de winkel, elke 15 min (`0` = uit)

**Versie B** (`Versie b - Langzame scans/start.bat`):
```
python "%~dp0checker.py" --all --interval 300 --fast-interval 0 --shop-interval 0
```
- `--interval 300`: alle consoles, elke 5 min. Laat de andere opties zoals ze zijn.

Kortere tijden zien voorraad eerder, maar als je te laag gaat kan de site de checks gaan blokkeren (de tegels tonen dan "?").

Niet verbonden aan Sony. Voor persoonlijk gebruik; houd de tijden tussen de checks redelijk.
