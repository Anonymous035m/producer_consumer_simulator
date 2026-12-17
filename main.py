"""main.py - entry point of the Producer-Consumer Problem Simulator."""
import ctypes
import os
import sys
import tkinter as tk
from tkinter import messagebox

import backend
from gui import App, TITLE


def main():
    try:                                   # crisp text on high-DPI Windows displays
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    root = tk.Tk()
    icon = backend.resource_path("assets", "app.ico")
    if os.name == "nt" and os.path.isfile(icon):
        try:
            root.iconbitmap(icon)
        except tk.TclError:
            pass
    try:
        be = backend.Backend()
    except (OSError, FileNotFoundError) as exc:
        messagebox.showerror(TITLE, "Could not load the C backend:\n\n%s" % exc)
        sys.exit(1)
    App(root, be)
    root.mainloop()


if __name__ == "__main__":
    main()
