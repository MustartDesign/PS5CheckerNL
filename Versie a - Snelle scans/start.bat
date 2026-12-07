@echo off
rem PS5-Checker v1.5 A: opens the status page; checks the consoles marked "fast" in watchlist.json (refurbished PS5 Pro, digital edition slim, PS5 Console 1 TB) every 30 s, the other consoles in watchlist.json every 1 min, and all other shop consoles every 15 min.
rem Keep this window open; close it (or Ctrl+C) to stop checking.
rem If the site blocks the invisible browser, add --show to the python line below.
rem Change the numbers below to check faster/slower (seconds). Use --all instead of the watch list to check every PS5 product in the shop (slower).
cd /d "%~dp0"
rem Check for Python, and install Playwright automatically the first time.
where python >nul 2>nul || (
  echo Python is not installed. Get it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
  pause
  exit /b 1
)
python -c "import playwright" >nul 2>nul || (
  echo First run: installing Playwright, this takes a minute...
  python -m pip install playwright || (
    echo Installing Playwright failed. Run this yourself: python -m pip install playwright
    pause
    exit /b 1
  )
)
start "" "%~dp0index.html"
python "%~dp0checker.py" --fast-interval 30 --interval 60 --shop-interval 900
pause
