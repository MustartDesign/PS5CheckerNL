@echo off
rem PS5-Checker v1.4 B: opens the status page; checks ALL consoles in the shop in one round every 5 min.
rem Keep this window open; close it (or Ctrl+C) to stop checking.
rem If the site blocks the invisible browser, add --show to the python line below.
rem Change --interval below to check faster/slower (seconds; 300 = 5 min).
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
python "%~dp0checker.py" --all --interval 300 --fast-interval 0 --shop-interval 0
pause
