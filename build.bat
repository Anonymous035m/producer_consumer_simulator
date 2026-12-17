@echo off
setlocal EnableExtensions
cd /d "%~dp0"
title Building Producer-Consumer Simulator

rem Usage:  build.bat            -> single ONE-FILE exe   (Executable\ProducerConsumer.exe)
rem         build.bat folder     -> ONE-FOLDER build      (Executable\ProducerConsumer_folder\)

set "MODE=%~1"
if "%MODE%"=="" set "MODE=onefile"

echo.
echo ===== [1/5] Checking Python =====
python --version >nul 2>nul
if errorlevel 1 goto :nopython
python -c "import struct,sys; sys.exit(0 if struct.calcsize('P')==8 else 1)"
if errorlevel 1 goto :python32
python -c "import tkinter" >nul 2>nul
if errorlevel 1 goto :notk

echo.
echo ===== [2/5] Creating virtual environment and installing PyInstaller =====
if not exist ".venv\Scripts\python.exe" python -m venv .venv
if errorlevel 1 goto :fail
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip --quiet
python -m pip install -r requirements.txt --quiet
if errorlevel 1 goto :fail

echo.
echo ===== [3/5] Compiling the C backend (DLL, 64-bit) =====
set "CC="
where gcc >nul 2>nul && set "CC=gcc"
if not defined CC where cl >nul 2>nul && set "CC=cl"
if "%CC%"=="gcc" goto :usegcc
if "%CC%"=="cl" goto :usecl
if exist "backend\producer_consumer.dll" goto :prebuilt
goto :nocompiler

:usegcc
gcc -O2 -Wall -shared -o backend\pc_new.dll backend\producer_consumer.c -static-libgcc
if errorlevel 1 goto :compilefail
goto :checknew

:usecl
cl /nologo /O2 /LD backend\producer_consumer.c /Fo:backend\ /Fe:backend\pc_new.dll
if errorlevel 1 goto :compilefail
del /q backend\pc_new.lib backend\pc_new.exp backend\*.obj 2>nul
goto :checknew

:checknew
python -c "import ctypes,sys; ctypes.CDLL(sys.argv[1])" backend\pc_new.dll 2>nul
if errorlevel 1 goto :wrongarch
move /y backend\pc_new.dll backend\producer_consumer.dll >nul
echo Compiled the DLL with %CC% - it loads correctly.
goto :test

:wrongarch
del /q backend\pc_new.dll 2>nul
echo Your %CC% compiler makes 32-bit DLLs, which 64-bit Python cannot load. Skipping it.
if exist "backend\producer_consumer.dll" goto :prebuilt
goto :nocompiler

:compilefail
del /q backend\pc_new.dll 2>nul
echo Compiling failed.
if exist "backend\producer_consumer.dll" goto :prebuilt
goto :fail

:prebuilt
echo Using the pre-built 64-bit backend\producer_consumer.dll that ships with the project.
goto :test

:test
echo.
echo ===== [4/5] Testing the backend through the Python wrapper =====
python tests\test_wrapper.py
if errorlevel 1 goto :fail

echo.
echo ===== [5/5] Packaging with PyInstaller (%MODE%) =====
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if /i "%MODE%"=="folder" goto :folder

python -m PyInstaller --noconfirm --clean --onefile --windowed --name ProducerConsumer --icon assets\app.ico --add-binary "backend\producer_consumer.dll;backend" --add-data "assets;assets" main.py
if errorlevel 1 goto :fail
if not exist Executable mkdir Executable
copy /y dist\ProducerConsumer.exe Executable\ProducerConsumer.exe >nul
set "RESULT=Executable\ProducerConsumer.exe"
goto :done

:folder
python -m PyInstaller --noconfirm --clean --onedir --windowed --name ProducerConsumer --icon assets\app.ico --add-binary "backend\producer_consumer.dll;backend" --add-data "assets;assets" main.py
if errorlevel 1 goto :fail
if not exist Executable mkdir Executable
if exist Executable\ProducerConsumer_folder rmdir /s /q Executable\ProducerConsumer_folder
xcopy /e /i /y /q dist\ProducerConsumer Executable\ProducerConsumer_folder >nul
set "RESULT=Executable\ProducerConsumer_folder\ProducerConsumer.exe"
goto :done

:done
if exist ProducerConsumer.spec del /q ProducerConsumer.spec
echo.
echo ============================================================
echo  BUILD FINISHED:  %RESULT%
echo  Double-click it to run. Python is NOT needed on that PC.
echo ============================================================
pause
exit /b 0

:nopython
echo ERROR: Python 3 was not found. Install 64-bit Python 3.10+ from python.org and tick "Add python.exe to PATH".
goto :fail
:python32
echo ERROR: You have 32-bit Python. Install 64-bit Python (the DLL and EXE are 64-bit).
goto :fail
:notk
echo ERROR: Tkinter is missing. Re-run the Python installer - Modify - and enable "tcl/tk and IDLE".
goto :fail
:nocompiler
echo ERROR: No C compiler and no pre-built DLL. Install MSYS2 MinGW-w64 (gcc) or run from "x64 Native Tools Command Prompt for VS".
goto :fail

:fail
echo.
echo ***** BUILD FAILED - read the message above *****
pause
exit /b 1
