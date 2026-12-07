@echo off
rem PS5-Checker v1.3 B: opens the status page; checks ALL consoles in the shop in one round every 5 min.
rem Keep this window open; close it (or Ctrl+C) to stop checking.
rem If the site blocks the invisible browser, add --show to the python line below.
rem Change --interval below to check faster/slower (seconds; 300 = 5 min).
cd /d "%~dp0"
start "" "%~dp0index.html"
python "%~dp0checker.py" --all --interval 300 --fast-interval 0 --shop-interval 0
pause
