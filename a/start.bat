@echo off
rem PS5-Checker v1.3 A: opens the status page; checks the refurbished PS5 Pro every 30 s, the other consoles in watchlist.json every 2 min, and all other shop consoles every 15 min.
rem Keep this window open; close it (or Ctrl+C) to stop checking.
rem If the site blocks the invisible browser, add --show to the python line below.
rem Change the numbers below to check faster/slower (seconds). Use --all instead of the watch list to check every PS5 product in the shop (slower).
cd /d "%~dp0"
start "" "%~dp0index.html"
python "%~dp0checker.py" --fast-interval 30 --interval 120 --shop-interval 900
pause
