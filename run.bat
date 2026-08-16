@echo off
setlocal enabledelayedexpansion

echo ==========================================
echo MCP ResearchOS Stack Runner Setup
echo ==========================================

:: Step 1: Create virtual environment if it does not exist
if not exist .venv (
    echo Creating virtual environment in .venv...
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment. Ensure Python is installed and in your PATH.
        pause
        exit /b 1
    )
)

:: Step 2: Activate virtual environment
echo Activating virtual environment...
call .venv\Scripts\activate.bat

:: Step 3: Install/update project dependencies
echo Installing/updating dependencies in development mode...
pip install -e ".[dev]"
if errorlevel 1 (
    echo [ERROR] Failed to install Python dependencies.
    pause
    exit /b 1
)

:: Step 4: Ensure .env file exists
if not exist .env (
    if exist .env.example (
        echo Initializing .env from .env.example...
        copy .env.example .env
    ) else (
        echo [WARNING] .env.example not found. Please create a .env file.
    )
)

:: Step 5: Start all services using run_all.py
echo Starting all services...
python run_all.py

pause
