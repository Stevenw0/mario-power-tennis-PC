"""Live Xbox, Wiimote and tennis-engine traces for the PC controller profile."""
from collections import Counter
from pathlib import Path
import os
import subprocess
import sys
import time
import tkinter as tk
from tkinter import ttk


BG, CARD, TEXT, MUTED, LIME = "#10221C", "#19382D", "#F5FAEE", "#ABC1B4", "#DAF477"
BUTTONS = {
    "a": "A", "b": "B", "x": "X", "y": "Y",
    "leftshoulder": "LB", "rightshoulder": "RB", "lt": "LT", "rt": "RT",
    "dpup": "↑", "dpdown": "↓", "dpleft": "←", "dpright": "→",
    "back": "View", "start": "Menu", "leftstick": "L3", "rightstick": "R3",
    "guide": "Xbox", "misc1": "Share",
}
WII = {
    0x0001: "←", 0x0002: "→", 0x0004: "↓", 0x0008: "↑", 0x0010: "+",
    0x0100: "2", 0x0200: "1", 0x0400: "B", 0x0800: "A", 0x1000: "−", 0x8000: "HOME",
}
SHOTS = {
    "lift": "Lift", "slice": "Slice", "strong lift": "Lift puissant",
    "strong slice": "Slice puissant", "lob": "Lob", "drop": "Amortie",
    "flat/smash": "À plat / smash", "power attack": "Spécial offensif",
    "power defense": "Spécial défensif",
}
TENNIS_TYPES = {
    (2, 5): "À plat", (3, 4): "Lob", (4, 3): "Amortie",
    (5, 1): "Lift", (6, 1): "Lift renforcé",
    (7, 2): "Slice", (8, 2): "Slice renforcé",
}



def decode_report(raw):
    """Decode the actual bytes copied to the guest HID read buffer."""
    data = bytes.fromhex(raw)
    if not data:
        raise ValueError("empty HID report")
    mode = data[0]
    buttons = None
    if mode in (0x30, 0x31, 0x32, 0x33, 0x34, 0x35, 0x36, 0x37) and len(data) >= 3:
        mask = (data[1] | data[2] << 8) & 0x9F1F
        buttons = {name for bit, name in WII.items() if mask & bit}
    accel = None
    if mode in (0x31, 0x33, 0x35, 0x37) and len(data) >= 6:
        values = (
            (data[3] << 2) | ((data[1] >> 5) & 3),
            (data[4] << 2) | ((data[2] >> 4) & 2),
            (data[5] << 2) | ((data[2] >> 5) & 2),
        )
        accel = tuple((value - 512) / 104 for value in values)
    return mode, buttons, accel


class Tester(tk.Tk):
    def __init__(self, base):
        super().__init__()
        self.base = base
        self.title("Mario Power Tennis PC · Testeur Xbox")
        self.configure(background=BG)
        self.geometry("800x660")
        self.minsize(630, 595)
        self.process = None
        self.log = None
        self.stream = None
        self.buffer = b""
        self.started_at = 0
        self.xbox_held = set()
        self.last_gc = None
        self.wii_held = set()
        self.counts = Counter()
        self.shots = Counter()
        self.player = tk.StringVar(value="1")
        self.player.trace_add("write", lambda *_: self.reset())
        self.status = tk.StringVar(value="Lance le jeu pour commencer le test.")
        self.axes = tk.StringVar(value="Sticks et gâchettes en attente")
        self.wii = tk.StringVar(value="En attente d’une entrée PC")
        self.motion = tk.StringVar(value="")
        self.shot = tk.StringVar(value="En attente d’un appui")
        self.tennis = tk.StringVar(value="En attente d’une frappe en match")
        self.extra = tk.StringVar(value="")
        self.raw_report = tk.StringVar(value="")
        self.badges = {}
        self.draw()
        self.after(40, self.poll)

    def draw(self):
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=TEXT,
                        rowheight=23, borderwidth=0, font=("Segoe UI", 10))
        style.configure("Treeview.Heading", background="#234938", foreground=LIME, relief="flat")
        style.map("Treeview", background=[("selected", "#385B42")])
        header = tk.Frame(self, background=BG)
        header.pack(fill="x", padx=20, pady=(16, 8))
        tk.Label(header, text="MARIO POWER TENNIS PC", fg=LIME, bg=BG,
                 font=("Segoe UI Semibold", 10)).pack(anchor="w")
        tk.Label(header, text="Testeur de manette", fg=TEXT, bg=BG,
                 font=("Segoe UI Semibold", 23)).pack(side="left")
        self.launch = tk.Button(header, text="Lancer le jeu", command=self.start, background=LIME,
                                foreground=BG, padx=14, pady=4, relief="flat",
                                font=("Segoe UI Semibold", 11))
        self.launch.pack(side="right")
        tk.Label(self, textvariable=self.status, fg=MUTED, bg=BG, anchor="w").pack(fill="x", padx=22)
        tk.Label(self, text="Mode GameCube   ·   Charge automatique   ·   LB / L1 pour annuler",
                 fg=MUTED, bg=BG).pack(anchor="w", padx=22, pady=(6, 0))

        cards = tk.Frame(self, background=BG)
        cards.pack(fill="x", padx=20, pady=10)
        cards.columnconfigure(0, weight=1)
        cards.columnconfigure(1, weight=1)
        physical = tk.Frame(cards, background=CARD, padx=10, pady=8)
        physical.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        received = tk.Frame(cards, background=CARD, padx=10, pady=8)
        received.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self.label(physical, "XBOX · ENTRÉES SDL", LIME)
        grid = tk.Frame(physical, bg=CARD)
        grid.pack(fill="x", pady=6)
        for i, caption in enumerate(BUTTONS.values()):
            badge = tk.Label(grid, text=caption, fg=MUTED, bg=BG, width=6, pady=3,
                             font=("Segoe UI Semibold", 9))
            badge.grid(row=i // 6, column=i % 6, sticky="ew", padx=2, pady=2)
            grid.columnconfigure(i % 6, weight=1)
            self.badges[caption] = badge
        self.label(physical, self.axes, TEXT)
        self.label(physical, self.extra, MUTED)
        self.label(received, "MANETTE · LUE PAR LE JEU", LIME)
        self.label(received, self.wii, TEXT)
        self.label(received, self.motion, MUTED)
        self.label(received, "BOUTONS EN MATCH", LIME)
        self.label(received, self.shot, TEXT)
        self.label(received, "CODE RETENU PAR LE JEU", LIME)
        self.label(received, self.tennis, TEXT)

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=20, pady=(0, 5))
        tk.Label(bar, text="Journal des entrées", bg=BG, fg=TEXT,
                 font=("Segoe UI Semibold", 12)).pack(side="left")
        tk.Button(bar, text="Effacer l’affichage", command=self.reset).pack(side="right")
        ttk.Combobox(bar, textvariable=self.player, values=("1", "2", "3", "4"),
                     width=3, state="readonly").pack(side="right", padx=(4, 12))
        tk.Label(bar, text="Joueur", bg=BG, fg=MUTED).pack(side="right")

        self.history = ttk.Treeview(self, columns=("time", "source", "detail"), show="headings", height=7)
        self.history.heading("time", text="Temps")
        self.history.heading("source", text="Étape")
        self.history.heading("detail", text="Commande")
        self.history.column("time", width=75, stretch=False)
        self.history.column("source", width=125, stretch=False)
        self.history.column("detail", width=420)
        self.history.pack(fill="both", expand=True, padx=20)
        tk.Label(self, textvariable=self.raw_report, anchor="w", fg=MUTED, bg=BG,
                 font=("Consolas", 9)).pack(fill="x", padx=21, pady=(5, 2))
        tk.Label(self, text="Moteur indique le coup préparé. Contact confirme la frappe de la balle.",
                 anchor="w", fg=MUTED, bg=BG).pack(fill="x", padx=21, pady=(0, 10))

    @staticmethod
    def label(parent, text, color):
        options = {"textvariable": text} if isinstance(text, tk.Variable) else {"text": text}
        tk.Label(parent, **options, fg=color, background=CARD, anchor="w", justify="left",
                 wraplength=315, font=("Segoe UI", 10), pady=2).pack(fill="x")

    def reset(self):
        self.xbox_held.clear()
        self.last_gc = None
        self.wii_held.clear()
        self.counts.clear()
        self.shots.clear()
        self.history.delete(*self.history.get_children())
        self.axes.set("Sticks et gâchettes en attente")
        self.wii.set("En attente d’une entrée PC")
        self.motion.set("")
        self.shot.set("En attente d’un appui")
        self.tennis.set("En attente d’une frappe en match")
        self.extra.set("")
        self.raw_report.set("")
        self.paint_buttons()

    def paint_buttons(self):
        for caption, widget in self.badges.items():
            active = caption in self.xbox_held
            seen = self.counts[caption]
            widget.configure(text=f"{caption} {seen}" if seen else caption,
                             bg=LIME if active else BG, fg=BG if active else TEXT if seen else MUTED)

    def start(self):
        if self.process is not None and self.process.poll() is None:
            return
        if not (self.base / "games" / "RMAE01-shot-probe.wrd").is_file():
            self.status.set("L’image instrumentée du jeu est introuvable.")
            return
        try:
            running = subprocess.run(
                ["tasklist.exe", "/FI", "IMAGENAME eq wii-recomp.exe", "/FO", "CSV", "/NH"],
                capture_output=True, check=True, timeout=3, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except (OSError, subprocess.SubprocessError) as error:
            self.status.set(f"Impossible de vérifier si le jeu est déjà ouvert · {error}")
            return
        if b'"wii-recomp.exe"' in running.stdout.lower():
            self.status.set("Ferme la fenêtre du jeu déjà ouverte, puis lance-le depuis le testeur.")
            return
        if self.stream:
            self.stream.close()
            self.stream = None
        self.reset()
        try:
            folder = self.base / "logs"
            folder.mkdir(exist_ok=True)
            self.log = folder / f"testeur-xbox-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000000:06d}.log"
            env = dict(os.environ, WII_RECOMP_TRACE_LOG=str(self.log))
            self.process = subprocess.Popen(
                ["cmd.exe", "/d", "/c", "Play-Trace-Coups.bat"],
                cwd=self.base, env=env, creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except OSError as error:
            self.status.set(f"Impossible de lancer le jeu · {error}")
            return
        self.buffer = b""
        self.started_at = time.monotonic()
        self.launch.configure(state="disabled")
        self.status.set("Jeu lancé. Entre en match pour voir les codes des frappes.")

    def event(self, stage, description):
        elapsed = time.monotonic() - self.started_at
        self.history.insert("", 0, values=(f"{elapsed:.2f} s", stage, description))
        rows = self.history.get_children()
        if len(rows) > 160:
            self.history.delete(*rows[160:])

    def parse(self, line):
        parts = line.split()
        if len(parts) < 3:
            return
        if parts[0] == "TENNIS":
            self.parse_tennis(parts[1], dict(field.split("=", 1) for field in parts[2:] if "=" in field))
            return
        if parts[0] != "PADTRACE" or parts[2] != self.player.get():
            return
        try:
            if parts[1] == "RAW" and len(parts) == 10:
                lx, ly, rx, ry, lt, rt = map(int, parts[3:9])
                names = {BUTTONS.get(name, name) for name in parts[9].split(",") if name != "-"}
                if lt >= 16384:
                    names.add("LT")
                if rt >= 16384:
                    names.add("RT")
                for name in sorted(names - self.xbox_held):
                    self.counts[name] += 1
                    self.event("Xbox", f"{name} enfoncé")
                for name in sorted(self.xbox_held - names):
                    self.event("Xbox", f"{name} relâché")
                self.xbox_held = names
                self.paint_buttons()
                self.axes.set(f"G {lx/32768:+.2f}, {-ly/32768:+.2f}    D {rx/32768:+.2f}, {-ry/32768:+.2f}\n"
                              f"LT {lt/32767:.0%}    RT {rt/32767:.0%}")
                extra = names - set(self.badges)
                self.extra.set("Autres · " + ", ".join(sorted(extra)) if extra else "")
            elif parts[1] == "SHOT":
                name = " ".join(parts[3:])
                self.shots[name] += 1
                label = SHOTS.get(name, name)
                self.shot.set(f"{label}   ×{self.shots[name]}")
                self.event("Combinaison", label)
            elif parts[1] == "PC" and len(parts) == 9:
                held, down, up, x, y, mode = map(int, parts[3:])
                label = ("Navigation", "Service", "Échange")[mode]
                self.motion.set(f"{label}  ·  Stick {x:+d} %, {y:+d} %")
                if down or up:
                    caption = " + ".join(v for k, v in WII.items() if (down or up) & k)
                    self.event("Entrée PC", caption + (" appuyé" if down else " relâché"))
            elif parts[1] == "GAME" and len(parts) == 6:
                held, trigger, repeat = map(int, parts[3:])
                keys = {1:"←", 2:"→", 4:"↓", 8:"↑", 0x100:"A", 0x200:"B",
                        0x20:"Pause", 0x40:"−", 0x1000:"1", 0x10:"2"}
                caption = " + ".join(v for k,v in keys.items() if (held | trigger | repeat) & k)
                self.wii.set(caption or "Aucun bouton")
                if trigger or repeat:
                    self.event("Contrôleur jeu", caption or f"0x{trigger|repeat:04X}")
                self.raw_report.set(f"TContData   tenu {held:04X}   appui {trigger:04X}   direction {repeat:04X}")
            elif parts[1] == "CHARGE":
                self.event("Charge", "En attente du relâchement")
            elif parts[1] == "Wii":
                return  # Background compatibility traffic is not gameplay input.
        except (ValueError, IndexError):
            return  # A malformed or interrupted line must not stop the viewer.

    def parse_tennis(self, stage, values):
        if values.get("pad") != self.player.get():
            return
        try:
            if stage == "CAMERA":
                self.event("Caméra", f"Vue {int(values['view'])} sélectionnée")
            elif stage == "GC":
                mask = int(values["held"],16)
                edge = int(values["down"],16)
                action = int(values["action"])
                charge = int(values["charge"])
                names = {0x100:"A",0x200:"B",0x400:"X",0x800:"Y",0x2000:"L",0x4000:"R",0x10:"Z"}
                keys = " + ".join(v for k,v in names.items() if mask & k)
                self.shot.set(keys or "Relâché")
                if edge:
                    self.event("GameCube", keys or f"0x{edge:04X}")
                shots = {1:"Lift",2:"Lift puissant",3:"Lob",5:"Slice",6:"Slice puissant",
                         14:"À plat / smash",26:"Amortie"}
                label = shots.get(action, f"Action {action}") if charge else "Au repos"
                self.tennis.set(f"{label} · état {charge} · code {action}")
                current = (action,charge)
                if self.last_gc != current:
                    self.event("Moteur", self.tennis.get())
                    self.last_gc = current
            elif stage == "TAUNT_REQUEST":
                self.event("Provocation", "R3 demandé")
            elif stage == "TAUNT_MANUAL":
                self.event("Provocation", "Déclenchée par R3")
            elif stage == "TAUNT_BLOCKED":
                self.event("Provocation", "Bloquée par le profil PC")
            elif stage == "TOSS":
                self.event("Service", "Lancer de balle enregistré")
            elif stage == "PACK":
                code = int(values["type"])
                motion = int(values["motion"])
                confirmed_name = TENNIS_TYPES.get((code, motion))
                if (code, motion, values.get("flags")) == (2, 3, "1"):
                    confirmed_name = "Amortie"
                label = f"Type {code}"
                if confirmed_name:
                    label += f" · {confirmed_name}"
                label += f" · classe {motion}"
                self.tennis.set(label)
                self.event("Jeu", label)
            elif stage == "CLASSIFY":
                self.event("Classe du moteur", f"Classe {int(values['motion'])}")
            elif stage == "DIRECT":
                result = {"0": "Écartée par l’état du joueur", "1": "Transmise aux règles du jeu"}
                self.event("Demande directe", result[values["accepted"]])
            elif stage == "WINDOW":
                result = {"0": "fermée", "1": "ouverte"}[values["open"]]
                self.event("Fenêtre de frappe", result)
            elif stage == "CONTACT":
                self.event("Contact", "Le jeu applique une frappe à la balle")
        except (KeyError, ValueError):
            return

    def poll(self):
        try:
            if self.log and not self.stream and self.log.is_file():
                self.stream = self.log.open("rb")
            if self.stream:
                self.buffer += self.stream.read(65536)
                rows = self.buffer.split(b"\n")
                self.buffer = rows.pop()
                for row in rows:
                    if row.startswith((b"PADTRACE ", b"TENNIS ")):
                        self.parse(row.decode("utf-8", errors="replace"))
            if self.process is not None and self.process.poll() is not None:
                self.status.set(f"Jeu terminé · journal conservé dans logs\\{self.log.name}")
                self.launch.configure(state="normal")
                self.process = None
        except OSError as error:
            self.status.set(f"Lecture du journal interrompue · {error}")
        self.after(40, self.poll)


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent
    Tester(folder).mainloop()
