"""gui.py - Tkinter front end for the Producer-Consumer Problem Simulator.

The GUI never changes a semaphore value itself. It calls the C backend from worker
threads (blocking calls) and, every 40 ms, polls the backend for the real semaphore
values, buffer contents, process states and the ordered event log.
"""
import queue
import random
import threading
import time
import tkinter as tk
import traceback
from datetime import datetime
from tkinter import messagebox

import backend as B
import education
from widgets import *   # noqa: F401,F403  (palette, font, Card, RoundedButton, BufferView)

TITLE = "Producer-Consumer Problem Simulator"
SUBTITLE = "Process Synchronization Using Semaphores"
HOLD_MANUAL_MS = 220     # how long MUTEX is held, so the critical section is visible
HOLD_AUTO_MS = 150
TICK_MS = 40


class App:
    def __init__(self, root, be):
        self.root, self.be = root, be
        self.cap, self.n_prod, self.n_cons = 5, 2, 2
        self.speed_val = 5
        self.mode = tk.StringVar(value="manual")
        self.cap_var = tk.IntVar(value=self.cap)
        self.np_var = tk.IntVar(value=self.n_prod)
        self.nc_var = tk.IntVar(value=self.n_cons)
        self.busy, self.results = set(), queue.Queue()
        self.gen, self.resetting = 0, False
        self.auto_on = threading.Event()
        self.auto_threads, self.step_idx = {}, 0
        self.actors, self.sel = {}, (0, 0)
        self.sem_cache, self.help_win = {}, None

        root.title(TITLE)
        root.configure(bg=WORK_BG)
        sh = root.winfo_screenheight()
        root.geometry("1300x%d" % min(790, sh - 90))
        root.minsize(1180, 640)
        self._build()
        root.protocol("WM_DELETE_WINDOW", self.on_close)

        rc = self.be.init(self.cap)
        if rc != B.OK:
            messagebox.showerror(TITLE, "Backend initialisation failed (code %d)." % rc)
        self._announce_actors()
        self.log("Simulation initialised: buffer capacity = %d, EMPTY = %d, FULL = 0, MUTEX = 1." %
                 (self.cap, self.cap), "sys")
        self._apply_actor_visibility()
        root.after(TICK_MS, self.tick)

    # ------------------------------------------------------------------ UI
    def _build(self):
        r = self.root
        head = tk.Frame(r, bg=HEAD_BG, height=66)
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text=TITLE, bg=HEAD_BG, fg="white", font=font(22, True)).place(x=20, y=8)
        tk.Label(head, text=SUBTITLE, bg=HEAD_BG, fg="#9FD3DB", font=font(13)).place(x=22, y=40)
        close = RoundedButton(head, "\u2715", self.on_close, bg="#176476", hover="#C0392B", width=42, height=34, size=14)
        close.place(relx=1.0, x=-58, y=16)
        mini = RoundedButton(head, "\u2014", lambda: self.root.iconify(), bg="#176476", hover="#1F8195", width=42, height=34, size=14)
        mini.place(relx=1.0, x=-108, y=16)
        self.reset_btn = RoundedButton(head, "\u21BB  Reset", self.reset, bg=ORANGE, hover=ORANGE_HOVER, width=104, height=34)
        self.reset_btn.place(relx=1.0, x=-224, y=16)
        self.help_btn = RoundedButton(head, "How It Works", self.show_help, bg="#176476", hover="#1F8195", width=130, height=34)
        self.help_btn.place(relx=1.0, x=-364, y=16)

        main = tk.Frame(r, bg=WORK_BG)
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(0, weight=1)
        work = tk.Frame(main, bg=WORK_BG)
        work.grid(row=0, column=0, sticky="nsew", padx=(14, 10), pady=12)
        work.columnconfigure(0, weight=2, minsize=225)
        work.columnconfigure(1, weight=5)
        work.columnconfigure(2, weight=2, minsize=225)
        work.rowconfigure(0, weight=1)

        self.pcol = tk.Frame(work, bg=WORK_BG)
        self.pcol.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        self.ccol = tk.Frame(work, bg=WORK_BG)
        self.ccol.grid(row=0, column=2, sticky="nsew", padx=(10, 0))
        for col, kind in ((self.pcol, 0), (self.ccol, 1)):
            col.columnconfigure(0, weight=1)
            for i in range(2):
                col.rowconfigure(i, weight=1)
                self._make_proc_card(col, kind, i)

        bcard = Card(work, height=300)
        bcard.grid(row=0, column=1, sticky="nsew")
        self.bufview = BufferView(bcard.body)
        self.bufview.pack(fill="both", expand=True)

        # semaphore dashboard
        dash = Card(work, height=178)
        dash.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(10, 0), padx=(0, 0))
        tk.Label(dash.body, text="Semaphore Dashboard", bg=CARD, fg=TEXT, font=font(15, True)).pack(anchor="w")
        row = tk.Frame(dash.body, bg=CARD)
        row.pack(fill="both", expand=True, pady=(6, 0))
        self.tiles = {}
        for i, (key, cap_txt) in enumerate((("EMPTY", "free slots"), ("FULL", "occupied slots"), ("MUTEX", "buffer lock"))):
            row.columnconfigure(i, weight=1, uniform="t")
            t = Card(row, height=96, bg=TILE, outline=BORDER, radius=12, pad=6)
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            hdr = tk.Label(t.body, text="%s  \u00B7  %s" % (key, cap_txt), bg=TILE, fg=MUTED, font=font(12, True))
            hdr.pack(pady=(2, 0))
            val = tk.Label(t.body, text="-", bg=TILE, fg=TEAL, font=font(40, True))
            val.pack(expand=True)
            self.tiles[key] = (val, hdr)
        row.rowconfigure(0, weight=1)

        # process properties
        pr = Card(work, height=178)
        pr.grid(row=1, column=2, sticky="nsew", pady=(10, 0), padx=(10, 0))
        tk.Label(pr.body, text="Process Properties", bg=CARD, fg=TEXT, font=font(15, True)).pack(anchor="w")
        grid = tk.Frame(pr.body, bg=CARD)
        grid.pack(fill="both", expand=True, pady=(4, 0))
        grid.columnconfigure(1, weight=1)
        self.prop = {}
        for i, name in enumerate(("Process ID", "Type", "State", "Operation", "Completed")):
            tk.Label(grid, text=name + ":", bg=CARD, fg=MUTED, font=font(12), anchor="w").grid(row=i, column=0, sticky="w")
            v = tk.Label(grid, text="-", bg=CARD, fg=TEXT, font=font(12, True), anchor="w", justify="left")
            v.grid(row=i, column=1, sticky="w", padx=(8, 0))
            self.prop[name] = v

        # controls
        ctl = Card(work, height=104)
        ctl.grid(row=2, column=0, columnspan=3, sticky="nsew", pady=(10, 0))
        cb = ctl.body
        a = tk.Frame(cb, bg=CARD)
        a.pack(fill="x")
        tk.Label(a, text="Mode:", bg=CARD, fg=TEXT, font=font(13, True)).pack(side="left")
        for txt, val in (("Manual", "manual"), ("Automatic", "auto")):
            tk.Radiobutton(a, text=txt, value=val, variable=self.mode, command=self.on_mode, bg=CARD,
                           activebackground=CARD, selectcolor="white", font=font(13), fg=TEXT).pack(side="left", padx=(8, 0))
        self.start_btn = RoundedButton(a, "\u25B6  START", self.start, bg=GREEN, hover=GREEN_DARK, width=106)
        self.start_btn.pack(side="left", padx=(24, 6))
        self.pause_btn = RoundedButton(a, "\u23F8  PAUSE", self.pause, bg=ORANGE, hover=ORANGE_HOVER, width=106)
        self.pause_btn.pack(side="left", padx=6)
        self.step_btn = RoundedButton(a, "STEP", self.step, width=90)
        self.step_btn.pack(side="left", padx=6)
        tk.Label(a, text="Speed", bg=CARD, fg=TEXT, font=font(13, True)).pack(side="left", padx=(24, 6))
        sc = tk.Scale(a, from_=1, to=10, orient="horizontal", length=170, showvalue=True, command=self.on_speed,
                      bg=CARD, highlightthickness=0, troughcolor="#DCE5E8", activebackground=TEAL, font=font(11), bd=0)
        sc.set(self.speed_val)
        sc.pack(side="left")
        b = tk.Frame(cb, bg=CARD)
        b.pack(fill="x", pady=(2, 0))
        for label, var, lo, hi, cmd in (("Buffer size (3-10):", self.cap_var, B.MIN_CAPACITY, B.MAX_CAPACITY, self.on_cap),
                                        ("Producers (1-2):", self.np_var, 1, 2, self.on_counts),
                                        ("Consumers (1-2):", self.nc_var, 1, 2, self.on_counts)):
            tk.Label(b, text=label, bg=CARD, fg=TEXT, font=font(13)).pack(side="left", padx=(0, 6))
            tk.Spinbox(b, from_=lo, to=hi, textvariable=var, width=3, state="readonly", command=cmd,
                       readonlybackground="white", font=font(13), justify="center").pack(side="left", padx=(0, 22))
        tk.Label(b, text="Tip: press PRODUCE on a full buffer to watch a producer block.", bg=CARD, fg=MUTED,
                 font=font(12)).pack(side="right")

        # log panel
        logp = tk.Frame(main, bg=LOG_BG, width=340)
        logp.grid(row=0, column=1, sticky="ns")
        logp.grid_propagate(False)
        logp.pack_propagate(False)
        tk.Label(logp, text="System Logs", bg=LOG_BG, fg="white", font=font(17, True)).pack(anchor="w", padx=14, pady=(14, 6))
        box = tk.Frame(logp, bg=LOG_BG)
        box.pack(fill="both", expand=True, padx=(14, 6))
        sb = tk.Scrollbar(box)
        sb.pack(side="right", fill="y")
        self.logbox = tk.Text(box, bg="#08303A", fg=LOG_FG, font=font(12, mono=True), wrap="word", bd=0,
                              highlightthickness=0, state="disabled", yscrollcommand=sb.set, padx=8, pady=6)
        self.logbox.pack(side="left", fill="both", expand=True)
        sb.config(command=self.logbox.yview)
        for tag, col in (("sys", "#8FC9D3"), ("prod", "#7EE0A3"), ("cons", "#8CCBFF"), ("warn", "#FFB347"),
                         ("sem", "#EDE88F"), ("mutex", "#D2B4FF"), ("ts", "#5E8F99")):
            self.logbox.tag_configure(tag, foreground=col)
        RoundedButton(logp, "Clear Logs", self.clear_logs, bg="#176476", hover="#1F8195", width=120).pack(
            anchor="e", padx=14, pady=12)

    def _make_proc_card(self, parent, kind, ident):
        name = ("P" if kind == B.PRODUCER else "C") + str(ident + 1)
        role = "Producer" if kind == B.PRODUCER else "Consumer"
        card = Card(parent, height=140)
        card.grid(row=ident, column=0, sticky="nsew", pady=(0 if ident == 0 else 10, 0))
        body = card.body
        top = tk.Frame(body, bg=CARD)
        top.pack(fill="x")
        title = tk.Label(top, text="%s %s" % (role, name), bg=CARD, fg=TEXT, font=font(16, True))
        title.pack(side="left")
        badge = tk.Label(top, text="READY", bg=SLATE, fg="white", font=font(11, True), padx=10, pady=2)
        badge.pack(side="right")
        cnt = tk.Label(body, text="Items %s: 0" % ("produced" if kind == 0 else "consumed"), bg=CARD, fg=MUTED,
                       font=font(13))
        cnt.pack(anchor="w", pady=(8, 8))
        btn = RoundedButton(body, "PRODUCE" if kind == 0 else "CONSUME",
                            lambda k=kind, i=ident: self.manual_op(k, i),
                            bg=TEAL if kind == 0 else "#2F6DB5", hover=TEAL_HOVER if kind == 0 else "#255A98",
                            width=150, height=36)
        btn.pack(fill="x")
        opl = tk.Label(body, text="Idle", bg=CARD, fg=MUTED, font=font(12), anchor="w", justify="left", wraplength=190)
        opl.pack(fill="x", pady=(8, 0))
        key = (kind, ident)
        self.actors[key] = dict(kind=kind, id=ident, name=name, role=role, card=card, badge=badge, cnt=cnt, btn=btn, opl=opl, shown_op="",
                                count=0, op="Idle", shown_count=-1, shown_state=-1)
        for w in (card, body, top, title, cnt):
            w.bind("<Button-1>", lambda e, k=key: self.select(k))
        self.select(key) if key == (0, 0) else None

    def select(self, key):
        self.sel = key
        for k, a in self.actors.items():
            a["card"].set_outline(TEAL if k == key else BORDER, 3 if k == key else 1)

    # ------------------------------------------------------------- logging
    def log(self, msg, tag="sys"):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        t = self.logbox
        t.configure(state="normal")
        t.insert("end", "[%s] " % ts, "ts")
        t.insert("end", msg + "\n", tag)
        if int(t.index("end-1c").split(".")[0]) > 1500:
            t.delete("1.0", "300.0")
        t.configure(state="disabled")
        t.see("end")

    def clear_logs(self):
        self.logbox.configure(state="normal")
        self.logbox.delete("1.0", "end")
        self.logbox.configure(state="disabled")

    def _announce_actors(self):
        for k, a in self.actors.items():
            if self._visible(k):
                self.log("%s %s created." % (a["role"], a["name"]), "prod" if k[0] == 0 else "cons")

    # ------------------------------------------------------------ helpers
    def _visible(self, key):
        return key[1] < (self.n_prod if key[0] == B.PRODUCER else self.n_cons)

    def _apply_actor_visibility(self):
        for col, kind in ((self.pcol, 0), (self.ccol, 1)):
            n = self.n_prod if kind == 0 else self.n_cons
            col.rowconfigure(1, weight=1 if n == 2 else 0)
            if n == 2:
                self.actors[(kind, 1)]["card"].grid()
            else:
                self.actors[(kind, 1)]["card"].grid_remove()
        if not self._visible(self.sel):
            self.select((self.sel[0], 0))

    # --------------------------------------------------------- user actions
    def on_speed(self, v):
        self.speed_val = int(float(v))

    def on_mode(self):
        if self.mode.get() == "manual":
            self.pause(silent=True)

    def on_cap(self):
        self.reset(self.cap_var.get())

    def on_counts(self):
        old = (self.n_prod, self.n_cons)
        self.n_prod, self.n_cons = self.np_var.get(), self.nc_var.get()
        if (self.n_prod, self.n_cons) != old:
            self._apply_actor_visibility()
            self.log("Active processes: %d producer(s), %d consumer(s)." % (self.n_prod, self.n_cons), "sys")

    def manual_op(self, kind, ident):
        if self.resetting or self.mode.get() != "manual" or (kind, ident) in self.busy:
            return
        self.select((kind, ident))
        self._spawn_op(kind, ident, HOLD_MANUAL_MS)

    def _spawn_op(self, kind, ident, hold):
        self.busy.add((kind, ident))
        gen = self.gen
        fn = self.be.produce if kind == B.PRODUCER else self.be.consume

        def run():
            rc, item, slot = fn(ident, -1, hold)       # may block inside C until a slot/item exists
            self.results.put(("op", gen, kind, ident, rc))
        threading.Thread(target=run, daemon=True).start()

    def start(self):
        if self.resetting or self.mode.get() != "auto" or self.auto_on.is_set():
            return
        self.auto_on.set()
        for kind, n in ((0, self.n_prod), (1, self.n_cons)):
            for i in range(n):
                t = self.auto_threads.get((kind, i))
                if (t and t.is_alive()) or (kind, i) in self.busy:
                    continue
                t = threading.Thread(target=self._auto_loop, args=(kind, i, self.gen), daemon=True)
                self.auto_threads[(kind, i)] = t
                t.start()
        self.log("Automatic simulation started (each process runs in its own thread).", "sys")

    def pause(self, silent=False):
        if self.auto_on.is_set():
            self.auto_on.clear()
            if not silent:
                self.log("Automatic simulation paused (threads stop after their current operation).", "sys")

    def _auto_loop(self, kind, ident, gen):          # runs in a worker thread: no Tk calls here
        fn = self.be.produce if kind == B.PRODUCER else self.be.consume
        while self.auto_on.is_set() and gen == self.gen and ident < (self.n_prod if kind == 0 else self.n_cons):
            rc, _item, _slot = fn(ident, -1, HOLD_AUTO_MS)
            if rc != B.OK:
                break
            base = 2.2 / self.speed_val
            end = time.time() + base * (random.uniform(0.3, 1.4) if kind == 0 else random.uniform(0.6, 2.0))
            while time.time() < end and self.auto_on.is_set() and gen == self.gen:
                time.sleep(0.02)

    def step(self):
        if self.resetting or self.auto_on.is_set():
            return
        seq = []
        for i in range(max(self.n_prod, self.n_cons)):
            if i < self.n_prod:
                seq.append((0, i))
            if i < self.n_cons:
                seq.append((1, i))
        for _ in seq:
            key = seq[self.step_idx % len(seq)]
            self.step_idx += 1
            if key not in self.busy:
                a = self.actors[key]
                self.log("STEP: running one operation of %s %s." % (a["role"], a["name"]), "sys")
                self.select(key)
                self._spawn_op(key[0], key[1], HOLD_MANUAL_MS)
                return

    def reset(self, capacity=None):
        if self.resetting:
            return
        cap = capacity or self.cap_var.get()
        self.resetting = True
        self.auto_on.clear()
        self.gen += 1
        self.busy.clear()
        self.cap_var.set(cap)

        def run():
            rc = self.be.reset(cap)                  # wakes blocked threads, waits for them, rebuilds semaphores
            self.results.put(("reset", rc, cap))
        threading.Thread(target=run, daemon=True).start()

    def on_close(self):
        self.auto_on.clear()
        self.gen += 1
        try:
            self.be.shutdown()                       # aborts waiters and closes all semaphore handles
        finally:
            self.root.destroy()

    # --------------------------------------------------------------- tick
    def tick(self):
        try:
            self._process_results()
            if not self.resetting:
                for ev in self.be.poll_events():
                    self._handle_event(ev)
                self._refresh_sems()
                snap = self.be.buffer_state()
                if snap:
                    self.bufview.set_snapshot(snap)
                self._refresh_actors()
            self.bufview.render_if_needed()
            self._refresh_controls()
            self._refresh_props()
        except Exception:                            # never let one bad frame kill the UI loop
            self.log("Internal GUI error:\n" + traceback.format_exc(limit=3), "warn")
        finally:
            self.root.after(TICK_MS, self.tick)

    def _process_results(self):
        while True:
            try:
                item = self.results.get_nowait()
            except queue.Empty:
                return
            if item[0] == "op":
                _, gen, kind, ident, rc = item
                if gen == self.gen:
                    self.busy.discard((kind, ident))
                    if rc not in (B.OK, B.ABORTED, B.BUSY):
                        self.log("Backend returned error code %d." % rc, "warn")
            else:
                _, rc, cap = item
                self.resetting = False
                if rc != B.OK:
                    self.log("Reset failed (code %d)." % rc, "warn")
                    continue
                self.cap = cap
                self.bufview.clear()
                self.sem_cache.clear()
                for a in self.actors.values():
                    a["count"], a["op"] = 0, "Idle"
                self.log("Simulation reset: buffer cleared, EMPTY = %d, FULL = 0, MUTEX = 1." % cap, "sys")
                self._announce_actors()

    def _handle_event(self, ev):
        code, kind, ident, a, b = ev
        if code == B.EV_RESET:
            return                                   # reset is logged by _process_results
        act = self.actors.get((kind, ident))
        if act is None:
            return
        n, role = act["name"], act["role"]
        tag = "prod" if kind == 0 else "cons"
        waits, sigs = ("EMPTY", "FULL") if kind == 0 else ("FULL", "EMPTY")
        if code == B.EV_START:
            self.log("%s %s started %s." % (role, n, "producing" if kind == 0 else "consuming"), tag)
            act["op"] = "wait(%s)" % waits
        elif code == B.EV_BLOCKED:
            self.log("%s %s blocked because buffer is %s." % (role, n, "full" if kind == 0 else "empty"), "warn")
            act["op"] = "BLOCKED in wait(%s): buffer %s" % (waits, "full" if kind == 0 else "empty")
        elif code == B.EV_WAKE:
            self.log("%s %s unblocked: %s available." % (role, n, "a free slot" if kind == 0 else "an item"), tag)
        elif code == B.EV_SEM_WAIT:
            self.log("%s: wait(%s) done -> %s = %d" % (n, waits, waits, a), "sem")
            act["op"] = "wait(MUTEX)"
        elif code == B.EV_MUTEX_ACQ:
            self.log("Mutex acquired by %s (MUTEX = 0)." % n, "mutex")
            act["op"] = "In critical section (holds MUTEX)"
        elif code == B.EV_ITEM:
            if kind == 0:
                self.log("Item #%d inserted into buffer slot %d." % (a, b), "prod")
                act["op"] = "Inserted item #%d" % a
            else:
                self.log("Item #%d removed from buffer slot %d." % (a, b), "cons")
                act["op"] = "Removed item #%d" % a
            act["count"] += 1
            self.bufview.animate("in" if kind == 0 else "out", b, a)
        elif code == B.EV_MUTEX_REL:
            self.log("Mutex released by %s (MUTEX = 1)." % n, "mutex")
            act["op"] = "signal(%s)" % sigs
        elif code == B.EV_SEM_SIGNAL:
            self.log("%s semaphore updated: signal(%s) -> %s = %d" % (sigs, sigs, sigs, a), "sem")
        elif code == B.EV_DONE:
            act["op"] = "Idle"

    def _refresh_sems(self):
        v = self.be.semaphores()
        if not v:
            return
        for key, val in zip(("EMPTY", "FULL", "MUTEX"), v):
            if self.sem_cache.get(key) == val:
                continue
            self.sem_cache[key] = val
            lab, cap = self.tiles[key]
            lab.configure(text=str(val))
            if key == "MUTEX":
                lab.configure(fg=GREEN if val else ORANGE)
                cap.configure(text="MUTEX  \u00B7  free (unlocked)" if val else "MUTEX  \u00B7  LOCKED (in use)")
            else:
                lab.configure(fg=TEAL if val else ORANGE)

    def _refresh_actors(self):
        cols = {B.READY: SLATE, B.RUNNING: GREEN, B.BLOCKED: ORANGE}
        for key, a in self.actors.items():
            if not self._visible(key):
                continue
            st = self.be.actor_state(*key)
            if st != a["shown_state"] and st in B.STATE_NAMES:
                a["shown_state"] = st
                a["badge"].configure(text=B.STATE_NAMES[st], bg=cols[st])
            if a["op"] != a["shown_op"]:
                a["shown_op"] = a["op"]
                a["opl"].configure(text=a["op"], fg=ORANGE_HOVER if a["op"].startswith("BLOCKED") else MUTED)
            if a["count"] != a["shown_count"]:
                a["shown_count"] = a["count"]
                a["cnt"].configure(text="Items %s: %d" % ("produced" if key[0] == 0 else "consumed", a["count"]))

    def _refresh_controls(self):
        manual = self.mode.get() == "manual"
        idle = not self.resetting
        running = self.auto_on.is_set()
        self.start_btn.set_enabled(idle and not manual and not running)
        self.pause_btn.set_enabled(idle and not manual and running)
        self.step_btn.set_enabled(idle and not running)
        self.reset_btn.set_enabled(idle)
        for key, a in self.actors.items():
            a["btn"].set_enabled(idle and manual and key not in self.busy and self._visible(key))

    def _refresh_props(self):
        a = self.actors[self.sel]
        st = self.be.actor_state(*self.sel)
        self.prop["Process ID"].configure(text="%s  (id %d)" % (a["name"], a["id"]))
        self.prop["Type"].configure(text=a["role"])
        self.prop["State"].configure(text=B.STATE_NAMES.get(st, "?"),
                                     fg={B.RUNNING: GREEN_DARK, B.BLOCKED: ORANGE_HOVER}.get(st, TEXT))
        self.prop["Operation"].configure(text=a["op"], wraplength=190)
        self.prop["Completed"].configure(text=str(a["count"]))

    # ------------------------------------------------------------ help
    def show_help(self):
        if self.help_win and self.help_win.winfo_exists():
            self.help_win.lift()
            return
        w = self.help_win = tk.Toplevel(self.root)
        w.title("How It Works - " + TITLE)
        w.geometry("800x680")
        w.configure(bg=WORK_BG)
        sb = tk.Scrollbar(w)
        sb.pack(side="right", fill="y")
        t = tk.Text(w, wrap="word", bg="white", fg=TEXT, bd=0, padx=24, pady=16, yscrollcommand=sb.set,
                    font=font(14), spacing3=8)
        t.pack(fill="both", expand=True)
        sb.config(command=t.yview)
        t.tag_configure("h1", font=font(26, True), foreground=HEAD_BG, spacing3=14)
        t.tag_configure("h2", font=font(18, True), foreground=TEAL, spacing1=12, spacing3=6)
        t.tag_configure("h3", font=font(15, True), foreground=TEXT, spacing1=4, spacing3=2)
        t.tag_configure("p", font=font(14), lmargin1=2, lmargin2=2)
        t.tag_configure("code", font=font(13, mono=True), background="#EDF3F5", lmargin1=12, lmargin2=12,
                        rmargin=12, spacing1=2, spacing3=10)
        for style, text in education.SECTIONS:
            t.insert("end", text + "\n", style)
        t.configure(state="disabled")
