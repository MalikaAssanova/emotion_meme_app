"""
ui.py
======
Main application UI built with Tkinter.

Layout:
  ┌──────────────────────────────────────────────────────┐
  │  EMOTION MEME MATCHER                        [─][□][×] │
  ├────────────────────┬─────────────────────────────────┤
  │                    │  😄 HAPPY  82%                   │
  │   WEBCAM FEED      │  ┌──────┐ ┌──────┐ ┌──────┐    │
  │   640×480          │  │meme 1│ │meme 2│ │meme 3│    │
  │                    │  └──────┘ └──────┘ └──────┘    │
  │                    │  ┌──────┐ ┌──────┐ ┌──────┐    │
  ├────────────────────┤  │meme 4│ │meme 5│ │meme 6│    │
  │ History | Graph    │  └──────┘ └──────┘ └──────┘    │
  │ Favorites          │  [Refresh]           [Favorite] │
  └────────────────────┴─────────────────────────────────┘
"""

import tkinter as tk
from tkinter import ttk, messagebox
import threading
import time
import json
import os
import io
import math
import platform

from PIL import Image, ImageTk, ImageDraw, ImageFont
import cv2

from emotion_detector import EmotionDetector
from meme_fetcher import MemeFetcher, ImageResult

try:
    import pyttsx3
    TTS_AVAILABLE = True
except ImportError:
    TTS_AVAILABLE = False

try:
    import matplotlib
    matplotlib.use("TkAgg")
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    MPL_AVAILABLE = True
except ImportError:
    MPL_AVAILABLE = False


# ── Palette ────────────────────────────────────────────────────────────────────

COLORS = {
    "bg":          "#0D0F14",
    "surface":     "#161820",
    "surface2":    "#1E2030",
    "border":      "#2A2D3E",
    "accent":      "#7C5CFC",
    "accent2":     "#00E5FF",
    "text":        "#E8EAF0",
    "text_muted":  "#6B7080",
    "happy":       "#FFD700",
    "sad":         "#4FC3F7",
    "angry":       "#FF5252",
    "surprised":   "#FF9800",
    "neutral":     "#78909C",
    "fear":        "#CE93D8",
    "disgust":     "#A5D6A7",
    "card_hover":  "#252840",
}

EMOTION_ICONS = {
    "happy":     "😄",
    "sad":       "😢",
    "angry":     "😠",
    "surprised": "😲",
    "neutral":   "😐",
    "fear":      "😱",
    "disgust":   "🤢",
}

EMOTION_MESSAGES = {
    "happy":     "You look happy today! Here are some fun memes!",
    "sad":       "Cheer up! Here's something wholesome for you.",
    "angry":     "Take a breath! These memes feel your rage.",
    "surprised": "Whoa! Something surprised you! Check these out.",
    "neutral":   "Keeping it chill. Here's what's trending.",
    "fear":      "Scared? These spooky-funny memes might help!",
    "disgust":   "Eww face detected! These reaction memes get it.",
}

FAVORITES_FILE = os.path.join(os.path.dirname(__file__), "favorites.json")


# ── Helpers ────────────────────────────────────────────────────────────────────

def rounded_rectangle(draw, xy, radius, fill, outline=None, width=1):
    """Draw a rounded rectangle on a PIL ImageDraw."""
    x1, y1, x2, y2 = xy
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def pil_to_tk(img: Image.Image) -> ImageTk.PhotoImage:
    return ImageTk.PhotoImage(img)


def load_favorites() -> list[dict]:
    try:
        if os.path.exists(FAVORITES_FILE):
            with open(FAVORITES_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return []


def save_favorites(favs: list[dict]):
    with open(FAVORITES_FILE, "w") as f:
        json.dump(favs, f, indent=2)


# ── Main App ───────────────────────────────────────────────────────────────────

class EmotionMemeApp:
    """
    Root application class. Creates the Tkinter window and wires
    together EmotionDetector + MemeFetcher.
    """

    def __init__(self):
        self.detector = EmotionDetector(camera_index=0, analysis_interval=2.5)
        self.fetcher  = MemeFetcher()

        self.current_emotion  = "neutral"
        self.current_results: list[ImageResult] = []
        self.favorites: list[dict] = load_favorites()
        self._tk_images: list[ImageTk.PhotoImage] = []   # prevent GC
        self._selected_meme_index: int | None = None

        self.tts_engine = None
        if TTS_AVAILABLE:
            try:
                self.tts_engine = pyttsx3.init()
                self.tts_engine.setProperty("rate", 150)
            except Exception:
                pass

        self._build_window()

    # ── Window construction ────────────────────────────────────────────────────

    def _build_window(self):
        self.root = tk.Tk()
        self.root.title("Emotion Meme Matcher")
        self.root.geometry("1300x820")
        self.root.minsize(1100, 700)
        self.root.configure(bg=COLORS["bg"])

        # Custom title bar style
        self.root.option_add("*Font", "Helvetica 10")

        self._apply_dark_theme()
        self._build_header()
        self._build_body()
        self._build_status_bar()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_dark_theme(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        bg   = COLORS["bg"]
        surf = COLORS["surface"]
        acc  = COLORS["accent"]
        txt  = COLORS["text"]
        mut  = COLORS["text_muted"]

        style.configure(".",          background=bg,   foreground=txt, borderwidth=0)
        style.configure("TFrame",     background=bg)
        style.configure("TLabel",     background=bg,   foreground=txt)
        style.configure("TButton",    background=surf, foreground=txt, padding=(12, 6),
                        relief="flat", borderwidth=0)
        style.map("TButton",
                  background=[("active", acc), ("pressed", "#5B3FD4")],
                  foreground=[("active", "#fff")])
        style.configure("Accent.TButton", background=acc, foreground="#fff")
        style.map("Accent.TButton",
                  background=[("active", "#9575FF"), ("pressed", "#5B3FD4")])
        style.configure("TNotebook",  background=bg,   tabmargins=[4, 4, 0, 0])
        style.configure("TNotebook.Tab",
                        background=COLORS["surface2"], foreground=mut,
                        padding=[14, 8], focuscolor=bg)
        style.map("TNotebook.Tab",
                  background=[("selected", surf)],
                  foreground=[("selected", txt)])
        style.configure("TScrollbar", background=surf, troughcolor=bg,
                        arrowcolor=mut, borderwidth=0)

    def _build_header(self):
        hdr = tk.Frame(self.root, bg=COLORS["surface"], height=56)
        hdr.pack(fill="x", side="top")
        hdr.pack_propagate(False)

        tk.Label(
            hdr, text="⚡  EMOTION MEME MATCHER",
            font=("Courier", 15, "bold"),
            bg=COLORS["surface"], fg=COLORS["accent"],
        ).pack(side="left", padx=20, pady=10)

        tk.Label(
            hdr, text="AI-Powered Mood Detection",
            font=("Helvetica", 10),
            bg=COLORS["surface"], fg=COLORS["text_muted"],
        ).pack(side="left", padx=4)

        # Right side buttons
        btn_frame = tk.Frame(hdr, bg=COLORS["surface"])
        btn_frame.pack(side="right", padx=16)

        self._tts_var = tk.BooleanVar(value=True)
        tk.Checkbutton(
            btn_frame, text="🔊 Voice",
            variable=self._tts_var,
            bg=COLORS["surface"], fg=COLORS["text_muted"],
            selectcolor=COLORS["bg"], activebackground=COLORS["surface"],
            activeforeground=COLORS["text"], font=("Helvetica", 10),
        ).pack(side="left", padx=8)

    def _build_body(self):
        body = tk.Frame(self.root, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, padx=0, pady=0)
        body.columnconfigure(0, weight=0, minsize=420)
        body.columnconfigure(1, weight=1)
        body.rowconfigure(0, weight=1)

        self._build_left_panel(body)
        self._build_right_panel(body)

    def _build_left_panel(self, parent):
        left = tk.Frame(parent, bg=COLORS["surface"], width=420)
        left.grid(row=0, column=0, sticky="nsew")
        left.pack_propagate(False)

        # ── Webcam canvas
        cam_frame = tk.Frame(left, bg=COLORS["bg"], padx=12, pady=12)
        cam_frame.pack(fill="x")

        self.cam_canvas = tk.Canvas(
            cam_frame, width=396, height=297,
            bg="#000", highlightthickness=0,
        )
        self.cam_canvas.pack()

        # ── Emotion display
        emo_frame = tk.Frame(left, bg=COLORS["surface"], padx=16, pady=10)
        emo_frame.pack(fill="x")

        self.emo_icon_label = tk.Label(
            emo_frame, text="😐",
            font=("Helvetica", 48), bg=COLORS["surface"],
        )
        self.emo_icon_label.pack(side="left", padx=(0, 12))

        emo_text_frame = tk.Frame(emo_frame, bg=COLORS["surface"])
        emo_text_frame.pack(side="left", fill="both", expand=True)

        self.emo_name_label = tk.Label(
            emo_text_frame, text="NEUTRAL",
            font=("Courier", 22, "bold"),
            bg=COLORS["surface"], fg=COLORS["text"],
        )
        self.emo_name_label.pack(anchor="w")

        self.emo_conf_label = tk.Label(
            emo_text_frame, text="Confidence: 0%",
            font=("Helvetica", 11),
            bg=COLORS["surface"], fg=COLORS["text_muted"],
        )
        self.emo_conf_label.pack(anchor="w")

        # ── Confidence bar
        bar_frame = tk.Frame(left, bg=COLORS["surface"], padx=16, pady=4)
        bar_frame.pack(fill="x")
        self.conf_bar = tk.Canvas(
            bar_frame, height=8, bg=COLORS["border"],
            highlightthickness=0,
        )
        self.conf_bar.pack(fill="x")

        # ── Bottom tabs: History / Graph / Favorites
        tab_frame = tk.Frame(left, bg=COLORS["bg"])
        tab_frame.pack(fill="both", expand=True, padx=8, pady=8)

        notebook = ttk.Notebook(tab_frame)
        notebook.pack(fill="both", expand=True)

        self._build_history_tab(notebook)
        self._build_graph_tab(notebook)
        self._build_favorites_tab(notebook)

    def _build_history_tab(self, notebook):
        frame = tk.Frame(notebook, bg=COLORS["bg"])
        notebook.add(frame, text="📋  History")

        self.history_listbox = tk.Listbox(
            frame,
            bg=COLORS["surface"], fg=COLORS["text"],
            selectbackground=COLORS["accent"],
            font=("Courier", 10),
            borderwidth=0, highlightthickness=0,
            activestyle="none",
        )
        self.history_listbox.pack(fill="both", expand=True, padx=4, pady=4)

    def _build_graph_tab(self, notebook):
        frame = tk.Frame(notebook, bg=COLORS["bg"])
        notebook.add(frame, text="📊  Graph")

        if MPL_AVAILABLE:
            self.fig = Figure(figsize=(4, 2.5), dpi=90, facecolor=COLORS["bg"])
            self.ax  = self.fig.add_subplot(111)
            self.ax.set_facecolor(COLORS["surface"])
            self.ax.tick_params(colors=COLORS["text_muted"])
            for spine in self.ax.spines.values():
                spine.set_color(COLORS["border"])
            self.ax.set_title("Emotion Frequency", color=COLORS["text_muted"], fontsize=9)
            self.mpl_canvas = FigureCanvasTkAgg(self.fig, master=frame)
            self.mpl_canvas.get_tk_widget().pack(fill="both", expand=True, padx=4, pady=4)
        else:
            tk.Label(
                frame,
                text="Install matplotlib\nfor emotion graph",
                bg=COLORS["bg"], fg=COLORS["text_muted"],
                font=("Helvetica", 10),
            ).pack(expand=True)

    def _build_favorites_tab(self, notebook):
        frame = tk.Frame(notebook, bg=COLORS["bg"])
        notebook.add(frame, text="⭐  Favorites")

        scroll = tk.Scrollbar(frame, orient="vertical")
        self.fav_listbox = tk.Listbox(
            frame,
            bg=COLORS["surface"], fg=COLORS["text"],
            selectbackground=COLORS["accent"],
            font=("Helvetica", 9),
            borderwidth=0, highlightthickness=0,
            yscrollcommand=scroll.set,
            activestyle="none",
        )
        scroll.config(command=self.fav_listbox.yview)
        scroll.pack(side="right", fill="y")
        self.fav_listbox.pack(fill="both", expand=True, padx=4, pady=4)

        btn_row = tk.Frame(frame, bg=COLORS["bg"])
        btn_row.pack(fill="x", padx=4, pady=4)
        ttk.Button(btn_row, text="Open URL", command=self._open_fav_url).pack(side="left", padx=2)
        ttk.Button(btn_row, text="Remove",   command=self._remove_favorite).pack(side="left", padx=2)

        self._refresh_favorites_list()

    def _build_right_panel(self, parent):
        right = tk.Frame(parent, bg=COLORS["bg"])
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        # ── Top bar
        top_bar = tk.Frame(right, bg=COLORS["bg"], pady=12, padx=16)
        top_bar.grid(row=0, column=0, sticky="ew")

        self.message_label = tk.Label(
            top_bar,
            text=EMOTION_MESSAGES["neutral"],
            font=("Helvetica", 12),
            bg=COLORS["bg"], fg=COLORS["text_muted"],
            wraplength=500, justify="left",
        )
        self.message_label.pack(side="left", fill="x", expand=True)

        btn_frame = tk.Frame(top_bar, bg=COLORS["bg"])
        btn_frame.pack(side="right")

        ttk.Button(
            btn_frame, text="🔄  Refresh Memes",
            style="Accent.TButton",
            command=self._refresh_memes,
        ).pack(side="left", padx=4)

        ttk.Button(
            btn_frame, text="⭐  Save Favorite",
            command=self._save_selected_favorite,
        ).pack(side="left", padx=4)

        # ── Meme grid (3 columns × 2 rows)
        grid_outer = tk.Frame(right, bg=COLORS["bg"], padx=12)
        grid_outer.grid(row=1, column=0, sticky="nsew")

        self.meme_frames: list[tk.Frame] = []
        self.meme_labels: list[tk.Label] = []
        self.meme_titles: list[tk.Label] = []
        self.loading_label = tk.Label(
            grid_outer,
            text="🎭  Detecting emotion…",
            font=("Helvetica", 14),
            bg=COLORS["bg"], fg=COLORS["text_muted"],
        )
        self.loading_label.place(relx=0.5, rely=0.5, anchor="center")

        for row in range(2):
            grid_outer.rowconfigure(row, weight=1)
            for col in range(3):
                grid_outer.columnconfigure(col, weight=1)
                card = tk.Frame(
                    grid_outer,
                    bg=COLORS["surface2"],
                    padx=4, pady=4,
                    highlightbackground=COLORS["border"],
                    highlightthickness=1,
                )
                card.grid(row=row, column=col, padx=6, pady=6, sticky="nsew")

                img_lbl = tk.Label(card, bg=COLORS["surface2"], cursor="hand2")
                img_lbl.pack(fill="both", expand=True)

                title_lbl = tk.Label(
                    card, text="", bg=COLORS["surface2"],
                    fg=COLORS["text_muted"], font=("Helvetica", 8),
                    wraplength=240, justify="center",
                )
                title_lbl.pack(fill="x", pady=(2, 4))

                idx = row * 3 + col
                img_lbl.bind("<Button-1>",  lambda e, i=idx: self._select_meme(i))
                img_lbl.bind("<Enter>",     lambda e, c=card: c.configure(bg=COLORS["card_hover"]))
                img_lbl.bind("<Leave>",     lambda e, c=card: c.configure(bg=COLORS["surface2"]))

                self.meme_frames.append(card)
                self.meme_labels.append(img_lbl)
                self.meme_titles.append(title_lbl)

        self._meme_grid = grid_outer

    def _build_status_bar(self):
        bar = tk.Frame(self.root, bg=COLORS["surface"], height=28)
        bar.pack(fill="x", side="bottom")
        bar.pack_propagate(False)

        self.status_label = tk.Label(
            bar,
            text="Starting webcam…",
            font=("Helvetica", 9),
            bg=COLORS["surface"], fg=COLORS["text_muted"],
        )
        self.status_label.pack(side="left", padx=12)

        self.fps_label = tk.Label(
            bar, text="",
            font=("Courier", 9),
            bg=COLORS["surface"], fg=COLORS["text_muted"],
        )
        self.fps_label.pack(side="right", padx=12)

    # ── Run ────────────────────────────────────────────────────────────────────

    def run(self):
        try:
            self.detector.start()
            self.status_label.config(text="Webcam active  •  Analyzing emotions…")
        except RuntimeError as e:
            messagebox.showerror("Camera Error", str(e))
            self.status_label.config(text=f"Camera error: {e}")

        self._poll()  # start the UI update loop
        self.root.mainloop()

    # ── Main poll loop (runs in Tkinter main thread via after) ─────────────────

    def _poll(self):
        """Called every ~33 ms to update webcam feed and emotion."""
        # Update webcam frame
        frame = self.detector.get_frame()
        if frame is not None:
            self._update_cam_canvas(frame)

        # Check for emotion change
        emotion, confidence = self.detector.get_emotion()
        self._update_emotion_ui(emotion, confidence)

        if self.detector.consume_emotion_change():
            if emotion != self.current_emotion:
                self.current_emotion = emotion
                self._on_new_emotion(emotion, confidence)

        self.root.after(33, self._poll)

    # ── UI updaters ────────────────────────────────────────────────────────────

    def _update_cam_canvas(self, frame_bgr):
        # Convert BGR → RGB → PIL → Tk
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(rgb)
        pil.thumbnail((396, 297), Image.LANCZOS)
        tk_img = ImageTk.PhotoImage(pil)
        self.cam_canvas.config(width=pil.width, height=pil.height)
        self.cam_canvas.create_image(0, 0, anchor="nw", image=tk_img)
        self._cam_tk_img = tk_img  # prevent GC

    def _update_emotion_ui(self, emotion: str, confidence: float):
        color = COLORS.get(emotion, COLORS["text"])
        icon  = EMOTION_ICONS.get(emotion, "😐")
        conf_pct = int(confidence * 100)

        self.emo_icon_label.config(text=icon)
        self.emo_name_label.config(text=emotion.upper(), fg=color)
        self.emo_conf_label.config(text=f"Confidence: {conf_pct}%")

        # Confidence bar
        self.conf_bar.delete("all")
        w = self.conf_bar.winfo_width() or 380
        self.conf_bar.create_rectangle(0, 0, w, 8, fill=COLORS["border"], outline="")
        bar_w = int(w * confidence)
        if bar_w > 0:
            self.conf_bar.create_rectangle(0, 0, bar_w, 8, fill=color, outline="")

        # Update history list
        if self.detector.emotion_history:
            ts, em = self.detector.emotion_history[-1]
            t_str = time.strftime("%H:%M:%S", time.localtime(ts))
            entry = f"{t_str}  {EMOTION_ICONS.get(em, '?')} {em.capitalize()}"
            current_items = list(self.history_listbox.get(0, "end"))
            if not current_items or current_items[-1] != entry:
                self.history_listbox.insert("end", entry)
                self.history_listbox.see("end")
                if self.history_listbox.size() > 200:
                    self.history_listbox.delete(0)

    def _on_new_emotion(self, emotion: str, confidence: float):
        """Called when emotion changes — fetch new memes, speak, update graph."""
        self.message_label.config(
            text=EMOTION_MESSAGES.get(emotion, ""),
            fg=COLORS.get(emotion, COLORS["text_muted"]),
        )
        self.status_label.config(text=f"Emotion changed → {emotion}  •  Fetching memes…")
        self._show_loading()
        self.fetcher.fetch_async(emotion, callback=self._on_memes_ready)

        if self._tts_var.get() and self.tts_engine:
            msg = EMOTION_MESSAGES.get(emotion, "")
            threading.Thread(
                target=self._speak, args=(msg,), daemon=True
            ).start()

        self._update_graph()

    def _show_loading(self):
        for lbl in self.meme_labels:
            lbl.config(image="", text="⏳", font=("Helvetica", 24))
        for t in self.meme_titles:
            t.config(text="Loading…")

    def _on_memes_ready(self, results: list[ImageResult]):
        """Called from background thread; schedule UI update on main thread."""
        self.current_results = results
        self.root.after(0, self._display_memes)

    def _display_memes(self):
        self._tk_images.clear()
        for i, card in enumerate(self.meme_frames):
            card.config(highlightbackground=COLORS["border"])

        for i, result in enumerate(self.current_results[:6]):
            lbl   = self.meme_labels[i]
            title = self.meme_titles[i]
            if result.pil_img is not None:
                tk_img = pil_to_tk(result.pil_img.convert("RGB"))
                self._tk_images.append(tk_img)
                lbl.config(image=tk_img, text="")
            else:
                lbl.config(image="", text="🖼️", font=("Helvetica", 28))

            src_badge = f"[{result.source}]{'  🎬' if result.is_gif else ''}"
            title.config(text=f"{result.title[:50]}\n{src_badge}")

        # Clear unused slots
        for i in range(len(self.current_results), 6):
            self.meme_labels[i].config(image="", text="")
            self.meme_titles[i].config(text="")

        self.status_label.config(
            text=f"Showing {len(self.current_results)} memes for: {self.current_emotion}"
        )

    def _update_graph(self):
        if not MPL_AVAILABLE:
            return
        history = self.detector.emotion_history[-100:]
        if not history:
            return
        counts: dict = {}
        for _, em in history:
            counts[em] = counts.get(em, 0) + 1

        self.ax.clear()
        self.ax.set_facecolor(COLORS["surface"])
        emotions = list(counts.keys())
        values   = [counts[e] for e in emotions]
        bar_colors = [COLORS.get(e, COLORS["accent"]) for e in emotions]
        self.ax.bar(emotions, values, color=bar_colors)
        self.ax.set_title("Emotion Frequency", color=COLORS["text_muted"], fontsize=9)
        self.ax.tick_params(colors=COLORS["text_muted"], labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_color(COLORS["border"])
        self.mpl_canvas.draw()

    # ── Actions ─────────────────────────────────────────────────────────────────

    def _refresh_memes(self):
        self._show_loading()
        self.status_label.config(text="Refreshing memes…")
        self.fetcher.fetch_async(self.current_emotion, callback=self._on_memes_ready)

    def _select_meme(self, idx: int):
        """Highlight a selected meme card."""
        for i, card in enumerate(self.meme_frames):
            color = COLORS["accent"] if i == idx else COLORS["border"]
            card.config(highlightbackground=color, highlightthickness=2 if i == idx else 1)
        self._selected_meme_index = idx

    def _save_selected_favorite(self):
        idx = self._selected_meme_index
        if idx is None or idx >= len(self.current_results):
            messagebox.showinfo(
                "No Selection",
                "Click on a meme image first, then press Save Favorite.",
            )
            return
        result = self.current_results[idx]
        fav = {
            "url":     result.url,
            "title":   result.title,
            "source":  result.source,
            "emotion": self.current_emotion,
            "saved_at": time.strftime("%Y-%m-%d %H:%M"),
        }
        if any(f["url"] == fav["url"] for f in self.favorites):
            messagebox.showinfo("Already Saved", "This meme is already in your favorites.")
            return
        self.favorites.append(fav)
        save_favorites(self.favorites)
        self._refresh_favorites_list()
        messagebox.showinfo("Saved!", f"Meme saved to favorites!\n\n{result.title[:60]}")

    def _refresh_favorites_list(self):
        self.fav_listbox.delete(0, "end")
        for fav in self.favorites:
            icon = EMOTION_ICONS.get(fav.get("emotion", "neutral"), "⭐")
            self.fav_listbox.insert(
                "end",
                f"{icon}  {fav['emotion'].capitalize()}  •  {fav.get('saved_at','')}  •  {fav['title'][:40]}",
            )

    def _open_fav_url(self):
        sel = self.fav_listbox.curselection()
        if not sel:
            return
        fav = self.favorites[sel[0]]
        import webbrowser
        webbrowser.open(fav["url"])

    def _remove_favorite(self):
        sel = self.fav_listbox.curselection()
        if not sel:
            return
        self.favorites.pop(sel[0])
        save_favorites(self.favorites)
        self._refresh_favorites_list()

    # ── TTS ─────────────────────────────────────────────────────────────────────

    def _speak(self, text: str):
        try:
            self.tts_engine.say(text)
            self.tts_engine.runAndWait()
        except Exception:
            pass

    # ── Cleanup ──────────────────────────────────────────────────────────────────

    def _on_close(self):
        self.detector.stop()
        self.root.destroy()
