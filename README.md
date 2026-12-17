# Producer-Consumer Problem Simulator

An educational Windows desktop simulator for the **Producer-Consumer (bounded buffer) problem solved with
semaphores**. The synchronization is done by a **C DLL that uses real Windows semaphores**
(`CreateSemaphore`, `WaitForSingleObject`, `ReleaseSemaphore`, `CloseHandle`). A **Python/Tkinter** GUI talks to
the DLL through `ctypes`. PyInstaller packages everything into a standalone `.exe`.

```
Producer_Consumer_Simulator/
  main.py                      entry point
  gui.py                       Tkinter GUI (cards, dashboard, log, controls)
  widgets.py                   rounded buttons / cards / animated buffer view
  backend.py                   ctypes wrapper for the DLL
  education.py                 text of the "How It Works" window
  backend/
    producer_consumer.c        semaphore logic (EMPTY, FULL, MUTEX) in C
    producer_consumer.h        API + event codes
    producer_consumer.dll      64-bit build (rebuilt by build.bat if a compiler exists)
  assets/app.ico               application icon
  tests/test_wrapper.py        Python tests against the real DLL
  tests/test_backend.c         C-level scenario / stress test
  requirements.txt  build.bat  run_dev.bat
  Executable/                  build.bat puts ProducerConsumer.exe here
```

## 1. Requirements (Windows 10/11, 64-bit)

* **64-bit Python 3.10+** from python.org. In the installer tick *Add python.exe to PATH* and keep *tcl/tk and IDLE* enabled.
* *(Optional)* a C compiler, only if you want to recompile the DLL: MSYS2/MinGW-w64 `gcc` **or** Visual Studio Build Tools.
  A 64-bit pre-built `producer_consumer.dll` is included, so a compiler is not required.

## 2. Quick start (recommended)

Open **Command Prompt** (Win + R, type `cmd`, Enter) and run:

```bat
cd path\to\Producer_Consumer_Simulator
build.bat
```

`build.bat` creates a virtual environment, installs PyInstaller, compiles the DLL (if a compiler is found), runs the
backend tests, and builds `Executable\ProducerConsumer.exe`. For a one-folder build use `build.bat folder`.

To just run the program without building an exe: `run_dev.bat` (or `python main.py`).

## 3. Manual commands

```bat
cd path\to\Producer_Consumer_Simulator
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

:: compile the DLL  (choose ONE)
gcc -O2 -Wall -shared -o backend\producer_consumer.dll backend\producer_consumer.c -static-libgcc
cl /nologo /O2 /LD backend\producer_consumer.c /Fo:backend\ /Fe:backend\producer_consumer.dll

:: tests
python tests\test_wrapper.py
gcc -O2 tests\test_backend.c backend\producer_consumer.c -o tests\test_backend.exe && tests\test_backend.exe

:: run
python main.py

:: package - ONE FILE
pyinstaller --noconfirm --clean --onefile --windowed --name ProducerConsumer --icon assets\app.ico --add-binary "backend\producer_consumer.dll;backend" --add-data "assets;assets" main.py
:: result: dist\ProducerConsumer.exe

:: package - ONE FOLDER (starts faster, fewer antivirus warnings)
pyinstaller --noconfirm --clean --onedir --windowed --name ProducerConsumer --icon assets\app.ico --add-binary "backend\producer_consumer.dll;backend" --add-data "assets;assets" main.py
:: result: dist\ProducerConsumer\ProducerConsumer.exe  (share the whole folder)
```

## 4. Using the simulator

| Control | What it does |
|---|---|
| **PRODUCE / CONSUME** (on each card) | Manual mode: runs one operation in a worker thread. On a full/empty buffer the process turns **BLOCKED** (orange) until the opposite action frees it. |
| **Mode: Manual / Automatic** | Automatic gives every visible producer/consumer its own thread. |
| **START / PAUSE** | Start or pause the automatic threads (they stop after their current operation). |
| **STEP** | Runs one operation (P1, C1, P2, C2, ... in turn). |
| **Speed** | Automatic speed 1-10. |
| **Buffer size 3-10** | Changing it resets the simulation with the new capacity. |
| **Producers / Consumers 1-2** | Number of active processes. |
| **Reset** | Wakes all blocked threads, clears the buffer, restores EMPTY = size, FULL = 0, MUTEX = 1. |
| **Clear Logs**, **How It Works** | Clear the log; open the theory + pseudocode window. |

Click a producer/consumer card to see its details in **Process Properties**.

## 5. How it is built

* **EMPTY** (initial = buffer size), **FULL** (initial 0) and **MUTEX** (initial 1) are Windows semaphores created in C.
* Producer: `wait(EMPTY) -> wait(MUTEX) -> insert -> signal(MUTEX) -> signal(FULL)`. Consumer is the mirror image.
* Blocking `WaitForMultipleObjects` calls happen in Python **worker threads** (ctypes releases the GIL), so the GUI never freezes.
* A manual-reset *abort* event lets Reset/Exit wake every blocked thread. A reset-in-progress flag makes concurrent resets safe (second one is refused).
* The GUI never edits counters. Every 40 ms it reads the real semaphore values, buffer contents, process states and an ordered event queue from the DLL; the log lines come from that queue.
* Windows cannot read a semaphore's count, so the DLL keeps mirror counters (raised before `ReleaseSemaphore`, lowered after a successful wait) for display.
* Exported C API: `initialize_simulation`, `produce_item`, `consume_item`, `get_buffer_state`, `get_semaphore_values`, `get_actor_state`, `poll_event`, `reset_simulation`, `shutdown_simulation`.

## 6. Sharing the .exe

**GitHub Releases:** create a repository, then *Releases -> Draft a new release*, attach `ProducerConsumer.exe` (or a zip of the one-folder build), publish, and copy the asset link.
**Google Drive:** upload the file (zip it first if Gmail/Drive complains about an .exe), *Share -> Anyone with the link -> Viewer*, copy the link.

## 7. Troubleshooting

* *"Backend library not found"* - the DLL is missing; run `build.bat` or compile as in section 3.
* *Windows SmartScreen / antivirus warns about the exe* - normal for unsigned PyInstaller apps. Click *More info -> Run anyway*, or use the one-folder build.
* *"32-bit Python"* error - install the 64-bit Python.
* *`No module named tkinter`* - re-run the Python installer, Modify, enable *tcl/tk and IDLE*.
