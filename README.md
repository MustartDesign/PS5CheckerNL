# PS5 Checker

Watches the PS5 consoles on the Dutch PlayStation store ([playstation.com/nl-nl](https://www.playstation.com/nl-nl/consoles/ps5/shop-all/)) and alerts you when one is back in stock. It opens the product page in your browser, plays a sound and shows a popup.

## What you need
- Windows with Microsoft Edge
- Python 3.10 or newer ([download](https://www.python.org/downloads/); tick "Add python.exe to PATH" when installing)

No other setup: the first time you run `start.bat` it installs what it needs (Playwright) by itself.

## Use
1. Pick a version and double-click its `start.bat`:
   - `a/`: checks the refurbished PS5 Pro every 30 s, the consoles in `watchlist.json` every 1 min, and all other consoles every 15 min.
   - `b/`: checks all consoles every 5 min.
2. Keep the black console window open; it does the checking.
3. The status page opens in your browser. Click it once to turn on sound.

When a console comes into stock, its page opens in your browser right away. Be quick: stock is often gone within a minute.

To choose which consoles version A watches, edit `a/watchlist.json`.

## Change the refresh times
Open `start.bat` in Notepad (right-click → Edit) and change the numbers on the `python` line. All numbers are in seconds. Restart `start.bat` afterwards.

**Version A** (`a/start.bat`):
```
python "%~dp0checker.py" --fast-interval 30 --interval 60 --shop-interval 900
```
- `--fast-interval 30`: the console marked `"fast": true` in `watchlist.json` (the refurbished PS5 Pro), every 30 s
- `--interval 60`: the other consoles in `watchlist.json`, every 1 min
- `--shop-interval 900`: all other consoles in the shop, every 15 min (`0` = off)

**Version B** (`b/start.bat`):
```
python "%~dp0checker.py" --all --interval 300 --fast-interval 0 --shop-interval 0
```
- `--interval 300`: all consoles, every 5 min. Leave the other options as they are.

Shorter times catch stock sooner, but if you go too low the site may start blocking the checks (tiles show "?").

Not affiliated with Sony. For personal use; please keep the check intervals reasonable.
