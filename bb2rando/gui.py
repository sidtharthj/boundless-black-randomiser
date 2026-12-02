"""
Simple desktop GUI (tkinter, ships with Python - no extra installs).

Pick your Boundless Black 2 ROM, tick what to randomize, press Randomize.
The share code lets friends produce the exact same ROM for a soullink.
"""
import os
import queue
import sys
import threading
import traceback
import zlib
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .randomizer import (Settings, new_seed, randomize_file, GAMECODE, __version__,
                         POWER_OFF, POWER_STRICT, POWER_LENIENT, CATCH_LABELS,
                         TRAINER_LEVEL_LABELS, FORCE_EVOLVE_LABELS)

SHARE_CODE_HELP = """\
SEED
The number that drives all the randomness. The same seed with the same options \
and the same base ROM always makes the exact same game.

SHARE CODE  (e.g. BB2R6-123456789-100E7B-52C01A46)
Your seed + the options you ticked + your base ROM's fingerprint, packed into \
one line. Paste a friend's code and press "Use pasted code" to copy their exact \
setup. Everyone should use the same version of this app.

SAME for everyone using the code:
  - The 3 starters (same Pokemon in the same ball)
  - Which Pokemon can appear on every route, and at what levels
  - Every trainer's, gym leader's and rival's team and moves
  - Every species' abilities
  - The move each TM teaches, and who can learn which TM
  - Grotto, static, gift and trade Pokemon, catch rates, trainer levels

DIFFERENT for each player (rolled by the game while you play):
  - Which Pokemon you actually run into first on a route
    (same list of possibilities, different luck)
  - Natures, IVs, gender, shininess, and which of its abilities
    a wild Pokemon has
  - Everything else decided during battles

That's normal for a Soul Link: you link catches by ROUTE, not by species.
To check you all have the same game, compare the ROM fingerprint shown at the end."""

OPTIONS = [
    ("wild", "Wild encounters", "random Pokemon on every route (levels kept)"),
    ("starters", "Starters", "3 random starters (real sprite shown)"),
    ("trainers", "Trainers", "random teams, using their own moves"),
    ("abilities", "Abilities", "every Pokemon gets random abilities"),
    ("tm_moves", "TM moves", "random move per TM (HMs unchanged)"),
    ("tm_compat", "TM compatibility", "random who-can-learn-which-TM"),
    ("grottos", "Hidden Grottos", "random Pokemon in every grotto"),
    ("statics", "Static & gift Pokemon", "legendaries, gifts & in-game trades"),
    ("trade_evos", "No trade evolutions", "evolve by level / holding the item instead"),
]


# ---- minimalist Black 2 theme: gold on near-black (matches the tracker) -------
BG, FIELD, TROUGH = "#0f0f13", "#17171d", "#121216"
TEXT, MUTED, FAINT = "#ececf0", "#8b8b98", "#55556a"
ACCENT, LINE = "#36abf0", "#262630"
GOOD, BAD = "#5cbe80", "#df5a5a"


def _dark_titlebar(root):
    """Dark window chrome on Windows 10/11 (no-op elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE: 20, or 19 on older builds
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
    except Exception:
        pass


def apply_theme(root):
    root.configure(bg=BG)
    _dark_titlebar(root)
    st = ttk.Style(root)
    try:
        st.theme_use("clam")  # the one built-in theme that takes full colour control
    except tk.TclError:
        return
    st.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD, bordercolor=LINE,
                 lightcolor=LINE, darkcolor=LINE, troughcolor=TROUGH, insertcolor=TEXT,
                 focuscolor=ACCENT, font=("Segoe UI", 10))
    st.configure("TFrame", background=BG)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("TLabelframe", background=BG, bordercolor=LINE, relief="solid", borderwidth=1)
    st.configure("TLabelframe.Label", background=BG, foreground=ACCENT, font=("Segoe UI", 10, "bold"))
    for w in ("TCheckbutton", "TRadiobutton"):
        st.configure(w, background=BG, foreground=TEXT, focuscolor=BG)
        st.map(w, background=[("active", BG)], foreground=[("disabled", FAINT)])
    st.configure("TButton", background=FIELD, foreground=TEXT, bordercolor=LINE,
                 relief="solid", borderwidth=1, padding=(11, 5))
    st.map("TButton", background=[("active", "#1f1f27"), ("pressed", "#1f1f27"), ("disabled", "#141418")],
           bordercolor=[("active", ACCENT), ("focus", ACCENT)], foreground=[("disabled", FAINT)])
    st.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, bordercolor=LINE, padding=4)
    st.map("TEntry", bordercolor=[("focus", ACCENT)])
    st.configure("TCombobox", fieldbackground=FIELD, background=FIELD, foreground=TEXT,
                 bordercolor=LINE, arrowcolor=ACCENT, padding=3)
    st.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", TEXT)],
           bordercolor=[("focus", ACCENT)], arrowcolor=[("active", ACCENT)])
    st.configure("TProgressbar", background=ACCENT, troughcolor=TROUGH, bordercolor=LINE)
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#06121c")


class App:
    def __init__(self, root):
        self.root = root
        root.title(f"Boundless Black 2 Randomizer v{__version__}")
        root.resizable(False, False)
        self.q = queue.Queue()
        self.rom_crc = None
        self.busy = False

        pad = {"padx": 10, "pady": 4}
        # content sits on a background canvas that carries a faint title watermark
        self.bg = tk.Canvas(root, bg=BG, highlightthickness=0, bd=0)
        self.bg.pack(fill="both", expand=True)

        # 1. ROM
        f1 = ttk.LabelFrame(self.bg, text="1. Your Boundless Black 2 ROM", padding=8)
        self.in_var = tk.StringVar()
        ttk.Entry(f1, textvariable=self.in_var, width=52).grid(row=0, column=0)
        ttk.Button(f1, text="Browse...", command=self.pick_input).grid(row=0, column=1, padx=(6, 0))
        self.rom_status = ttk.Label(f1, text="Choose your patched Boundless Black 2 .nds file.",
                                    foreground=MUTED)
        self.rom_status.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        # 2. Options
        f2 = ttk.LabelFrame(self.bg, text="2. What to randomize", padding=8)
        # right-hand column: difficulty, seed/share code, output, go
        right = ttk.Frame(self.bg)
        self.opt = {}
        for i, (key, label, tip) in enumerate(OPTIONS):
            v = tk.BooleanVar(value=True)
            self.opt[key] = v
            ttk.Checkbutton(f2, text=label, variable=v, command=self.update_code).grid(
                row=i, column=0, sticky="w")
            ttk.Label(f2, text=tip, foreground=MUTED).grid(row=i, column=1, sticky="w", padx=(8, 0))
        self.any_starters = tk.BooleanVar(value=False)
        ttk.Checkbutton(f2, text="Starters can be ANY Pokemon (default: unevolved ones that evolve)",
                        variable=self.any_starters, command=self.update_code).grid(
            row=len(OPTIONS), column=0, columnspan=2, sticky="w", pady=(4, 0))

        self.rival = tk.BooleanVar(value=True)
        ttk.Checkbutton(f2, text="Rival keeps & evolves his starter (uses the starters you didn't pick)",
                        variable=self.rival, command=self.update_code).grid(
            row=len(OPTIONS) + 1, column=0, columnspan=2, sticky="w", pady=(2, 0))

        pw = ttk.Frame(f2)
        pw.grid(row=len(OPTIONS) + 2, column=0, columnspan=2, sticky="w", pady=(8, 0))
        ttk.Label(pw, text="Power scaling:").grid(row=0, column=0, sticky="w")
        self.power = tk.IntVar(value=POWER_OFF)
        for c, (val, label) in enumerate([(POWER_OFF, "Off"),
                                          (POWER_STRICT, "Strict (same base stats)"),
                                          (POWER_LENIENT, "Lenient (+/-10 base stats)")]):
            ttk.Radiobutton(pw, text=label, value=val, variable=self.power,
                            command=self.update_code).grid(row=0, column=c + 1, padx=(8, 0))
        ttk.Label(f2, text="Wild, trainer and starter Pokemon become ones with a similar base stat total.\n"
                           "Legendaries only become Legendaries, Mythicals only Mythicals.",
                  foreground=MUTED).grid(row=len(OPTIONS) + 3, column=0, columnspan=2, sticky="w")

        # Difficulty
        fd = ttk.LabelFrame(right, text="Difficulty", padding=8)
        fd.grid(row=0, column=0, sticky="ew", **pad)
        self.diff = {}
        for r_, (key, label, choices) in enumerate([
                ("catch_min", "Minimum catch rate:", CATCH_LABELS),
                ("trainer_level", "Trainer levels:", TRAINER_LEVEL_LABELS),
                ("force_evolve", "Trainers use fully evolved Pokemon from:", FORCE_EVOLVE_LABELS)]):
            ttk.Label(fd, text=label).grid(row=r_, column=0, sticky="w", pady=1)
            cb = ttk.Combobox(fd, values=choices, state="readonly", width=26)
            cb.current(0)
            cb.grid(row=r_, column=1, sticky="w", padx=(8, 0), pady=1)
            cb.bind("<<ComboboxSelected>>", lambda e: self.update_code())
            self.diff[key] = cb

        # 3. Seed / share code
        f3 = ttk.LabelFrame(right, text="3. Seed & share code (for playing together)", padding=8)
        f3.grid(row=1, column=0, sticky="ew", **pad)
        ttk.Label(f3, text="Seed:").grid(row=0, column=0, sticky="w")
        self.seed_var = tk.StringVar(value=str(new_seed()))
        se = ttk.Entry(f3, textvariable=self.seed_var, width=14)
        se.grid(row=0, column=1, sticky="w")
        se.bind("<KeyRelease>", lambda e: self.update_code())
        ttk.Button(f3, text="New seed", command=self.reroll).grid(row=0, column=2, padx=6)
        ttk.Label(f3, text="Share code:").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.code_var = tk.StringVar()
        ttk.Entry(f3, textvariable=self.code_var, width=34).grid(row=1, column=1, columnspan=2,
                                                                  sticky="w", pady=(6, 0))
        ttk.Button(f3, text="Copy", command=self.copy_code).grid(row=1, column=3, padx=(6, 0), pady=(6, 0))
        ttk.Button(f3, text="Use pasted code", command=self.apply_code).grid(row=1, column=4, padx=(6, 0), pady=(6, 0))
        ttk.Label(f3, text="Same share code + same base ROM = identical game for everyone.",
                  foreground=MUTED).grid(row=2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Button(f3, text="What does this mean?", command=self.explain).grid(
            row=2, column=3, columnspan=2, sticky="e", pady=(4, 0))

        # 4. Output
        f4 = ttk.LabelFrame(right, text="4. Save randomized ROM as", padding=8)
        f4.grid(row=2, column=0, sticky="ew", **pad)
        self.out_var = tk.StringVar()
        ttk.Entry(f4, textvariable=self.out_var, width=52).grid(row=0, column=0)
        ttk.Button(f4, text="Browse...", command=self.pick_output).grid(row=0, column=1, padx=(6, 0))
        self.log_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(f4, text="Also save a spoiler log (starters, TMs, every route)",
                        variable=self.log_var).grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))

        # Go
        bottom = ttk.Frame(right)
        bottom.grid(row=3, column=0, sticky="ew", **pad)
        self.go = ttk.Button(bottom, text="Randomize!", command=self.start)
        self.go.grid(row=0, column=0, sticky="w")
        self.bar = ttk.Progressbar(bottom, mode="determinate", length=320, value=0)
        self.bar.grid(row=0, column=1, padx=10)
        self.status = ttk.Label(right, text="Ready.", foreground=MUTED)
        self.status.grid(row=4, column=0, sticky="w", padx=10)

        self.update_code()
        self._compose_bg(f1, f2, right, [f1, f2, fd, f3, f4])
        root.after(100, self.poll)

    def _compose_bg(self, f1, f2, right, labelframes):
        """Lay the panels on the background canvas, then show the boot logo
        behind everything: bright in the gaps, dimmed to ~20% inside each box so
        it reads like a translucent panel (the desktop take on the web tracker's
        see-through boxes)."""
        c = self.bg
        self.root.update_idletasks()
        w1, h1 = f1.winfo_reqwidth(), f1.winfo_reqheight()
        w2, h2 = f2.winfo_reqwidth(), f2.winfo_reqheight()
        wr, hr = right.winfo_reqwidth(), right.winfo_reqheight()
        m = g = 14
        cw = max(w1, w2 + g + wr)
        y2 = m + h1 + g
        total_w, total_h = cw + 2 * m, y2 + max(h2, hr) + m
        c.config(width=total_w, height=total_h)
        c.create_window(m, m, anchor="nw", window=f1, width=cw)
        c.create_window(m, y2, anchor="nw", window=f2)
        c.create_window(m + w2 + g, y2, anchor="nw", window=right)
        self._paint_logo(c, total_w, total_h, labelframes, right)

    def _paint_logo(self, c, total_w, total_h, labelframes, right):
        base = getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
        try:
            bright = tk.PhotoImage(file=os.path.join(base, "assets", "boot-logo.png"))
            dim = tk.PhotoImage(file=os.path.join(base, "assets", "boot-logo-dim.png"))
        except Exception:
            return
        z = max(1, round(total_w / bright.width()))
        if z > 1:
            bright, dim = bright.zoom(z), dim.zoom(z)
        iw, ih = bright.width(), bright.height()
        ox, oy = (total_w - iw) // 2, (total_h - ih) // 2
        self._imgs = [bright, dim]            # keep references alive
        c.create_image(ox, oy, anchor="nw", image=bright)   # bright logo fills the gaps
        self.root.update_idletasks()
        cx, cy = c.winfo_rootx(), c.winfo_rooty()
        self._bglabels = []
        # a box's interior gets the dimmed logo, aligned to where it sits on screen
        for box in labelframes + [right]:
            inset_top = 19 if box in labelframes else 3   # clear the LabelFrame title
            bx, by = box.winfo_rootx() - cx, box.winfo_rooty() - cy
            pw, ph = box.winfo_width() - 6, box.winfo_height() - inset_top - 3
            if pw <= 0 or ph <= 0:
                continue
            crop = tk.PhotoImage(width=pw, height=ph)
            sx, sy = (bx + 3) - ox, (by + inset_top) - oy
            fx1, fy1, fx2, fy2 = max(0, sx), max(0, sy), min(iw, sx + pw), min(ih, sy + ph)
            if fx2 > fx1 and fy2 > fy1:
                crop.tk.call(str(crop), "copy", str(dim), "-from", fx1, fy1, fx2, fy2,
                             "-to", fx1 - sx, fy1 - sy)
            lbl = tk.Label(box, image=crop, bd=0, bg=BG)
            lbl.place(x=3, y=inset_top, width=pw, height=ph)
            lbl.lower()
            self._imgs.append(crop)
            self._bglabels.append(lbl)

    # ---- helpers ----
    def settings(self):
        seed = int(self.seed_var.get().strip())
        kw = {k: v.get() for k, v in self.opt.items()}
        kw.update({k: cb.current() for k, cb in self.diff.items()})
        return Settings(seed=seed, starters_any=self.any_starters.get(),
                        power=self.power.get(), rival_starter=self.rival.get(), **kw)

    def explain(self):
        messagebox.showinfo("Seed & share code", SHARE_CODE_HELP)

    def update_code(self):
        try:
            self.code_var.set(self.settings().to_code(self.rom_crc))
        except ValueError:
            self.code_var.set("(seed must be a number)")

    def reroll(self):
        self.seed_var.set(str(new_seed()))
        self.update_code()

    def copy_code(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.code_var.get())
        self.status.config(text="Share code copied to clipboard.")

    def apply_code(self):
        try:
            s, crc = Settings.from_code(self.code_var.get())
        except ValueError as e:
            messagebox.showerror("Share code", str(e))
            return
        self.seed_var.set(str(s.seed))
        for k in self.opt:
            self.opt[k].set(getattr(s, k))
        self.any_starters.set(s.starters_any)
        self.power.set(s.power)
        self.rival.set(s.rival_starter)
        for k, cb in self.diff.items():
            cb.current(getattr(s, k))
        if crc is not None and self.rom_crc is not None and crc != self.rom_crc:
            messagebox.showwarning(
                "Different base ROM",
                "This code was made from a different Boundless Black 2 file than yours "
                f"(theirs {crc:08X}, yours {self.rom_crc:08X}).\n\nYour randomized ROM "
                "will NOT match theirs. Make sure everyone uses the same patched ROM "
                "(same hack version).")
        self.update_code()
        self.status.config(text="Share code applied.")

    def pick_input(self):
        p = filedialog.askopenfilename(title="Choose your Boundless Black 2 ROM",
                                       filetypes=[("NDS ROM", "*.nds"), ("All files", "*.*")])
        if not p:
            return
        self.in_var.set(p)
        root, _ = os.path.splitext(p)
        if not self.out_var.get():
            self.out_var.set(root + " (randomized).nds")
        self.rom_status.config(text="Checking ROM...", foreground=MUTED)
        threading.Thread(target=self._check_rom, args=(p,), daemon=True).start()

    def _check_rom(self, p):
        try:
            with open(p, "rb") as f:
                data = f.read()
            code = data[12:16].decode("latin1")
            crc = zlib.crc32(data) & 0xFFFFFFFF
            self.q.put(("romcheck", code, crc))
        except Exception as e:
            self.q.put(("romerr", str(e)))

    def pick_output(self):
        p = filedialog.asksaveasfilename(title="Save randomized ROM as", defaultextension=".nds",
                                         filetypes=[("NDS ROM", "*.nds")])
        if p:
            self.out_var.set(p)

    # ---- run ----
    def start(self):
        if self.busy:
            return
        inp, out = self.in_var.get().strip(), self.out_var.get().strip()
        if not inp or not os.path.isfile(inp):
            messagebox.showerror("No ROM", "Choose your Boundless Black 2 ROM first.")
            return
        if not out:
            messagebox.showerror("No output", "Choose where to save the randomized ROM.")
            return
        if os.path.abspath(inp) == os.path.abspath(out):
            messagebox.showerror("Output", "Save to a different file so your original ROM stays safe.")
            return
        try:
            s = self.settings()
        except ValueError:
            messagebox.showerror("Seed", "The seed must be a whole number.")
            return
        log = os.path.splitext(out)[0] + " - spoiler log.txt" if self.log_var.get() else None
        self.busy = True
        self.go.state(["disabled"])
        self.bar.config(mode="indeterminate")
        self.bar.start(12)
        threading.Thread(target=self._work, args=(inp, out, s, log), daemon=True).start()

    def _work(self, inp, out, s, log):
        try:
            res = randomize_file(inp, out, s, log, progress=lambda m: self.q.put(("status", m)))
            self.q.put(("done", out, res, log))
        except Exception as e:
            self.q.put(("error", f"{e}\n\n{traceback.format_exc(limit=3)}"))

    def poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "status":
                    self.status.config(text=msg[1])
                elif kind == "romcheck":
                    _, code, crc = msg
                    if code == GAMECODE:
                        self.rom_crc = crc
                        self.rom_status.config(text=f"OK - Boundless Black 2 detected (fingerprint {crc:08X})",
                                               foreground=GOOD)
                    else:
                        self.rom_crc = None
                        self.rom_status.config(text=f"Not Boundless Black 2 (game code {code!r}). "
                                                    "Patch your Black 2 ROM with the hack first.",
                                               foreground=BAD)
                    self.update_code()
                elif kind == "romerr":
                    self.rom_status.config(text=f"Can't read file: {msg[1]}", foreground=BAD)
                elif kind in ("done", "error"):
                    self.busy = False
                    self.go.state(["!disabled"])
                    self.bar.stop()
                    self.bar.config(mode="determinate", value=100 if kind == "done" else 0)
                    if kind == "done":
                        _, out, res, log = msg
                        self.code_var.set(res["code"])
                        self.status.config(text="Done!")
                        extra = f"\nSpoiler log: {log}" if log else ""
                        messagebox.showinfo(
                            "Randomized!",
                            f"Saved: {out}{extra}\n\n"
                            f"Share code (send this to your friends):\n{res['code']}\n\n"
                            f"ROM fingerprint: {res['output_crc']:08X}\n"
                            "Everyone's fingerprint should match if you're playing together.\n\n"
                            "Open the new .nds in melonDS and start a NEW game.")
                    else:
                        self.status.config(text="Failed.")
                        messagebox.showerror("Something went wrong", msg[1])
        except queue.Empty:
            pass
        self.root.after(100, self.poll)


def main():
    # Command-line mode for the packaged exe: BB2-Randomizer.exe --cli in.nds out.nds ...
    if len(sys.argv) > 1 and sys.argv[1] == "--cli":
        from .cli import main as cli_main
        sys.exit(cli_main(sys.argv[2:]))
    if sys.platform == "win32":  # crisp text on high-DPI screens
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    apply_theme(root)
    # app icon (bundled into the exe; from the repo's assets/ when run from source)
    base = getattr(sys, "_MEIPASS", os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
    try:
        root.iconbitmap(default=os.path.join(base, "assets", "icon.ico"))
    except tk.TclError:
        pass
    app = App(root)
    if "--screenshot" in sys.argv:  # dev aid: render the window to a PNG and exit
        out = sys.argv[sys.argv.index("--screenshot") + 1]
        root.attributes("-topmost", True)
        root.lift()
        def snap():
            from PIL import ImageGrab
            root.update()
            x, y = root.winfo_rootx(), root.winfo_rooty()
            ImageGrab.grab((x, y, x + root.winfo_width(), y + root.winfo_height())).save(out)
            root.destroy()
        root.after(1500, snap)
    root.mainloop()


if __name__ == "__main__":
    main()
