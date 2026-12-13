@echo off
setlocal
cd /d "%~dp0"
(
    if exist ".git" (
        where git >nul 2>&1
        if not errorlevel 1 (
            set "GIT_TERMINAL_PROMPT=0"
            echo Checking for updates...
            git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=10 pull --ff-only >nul 2>&1
            if not errorlevel 1 (
                echo Up to date.
            ) else (
                echo Auto-update skipped ^(offline or local changes^). Starting local version...
            )
        )
    )
    where pythonw >nul 2>&1
    if not errorlevel 1 (
        start "" pythonw main.py
    ) else (
        python main.py
    )
    exit /b 0
)
