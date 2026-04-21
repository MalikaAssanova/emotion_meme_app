# 🎭 Emotion Meme Matcher

A real-time facial emotion detection app that automatically fetches
matching memes and images from the internet based on your mood.

```
┌─────────────────────────────────────────────────────────────────┐
│  ⚡ EMOTION MEME MATCHER                                        │
├──────────────────────┬──────────────────────────────────────────┤
│                      │  😄 HAPPY  82%                           │
│   [ WEBCAM FEED ]    │  ┌────────┐ ┌────────┐ ┌────────┐       │
│                      │  │ meme 1 │ │ meme 2 │ │ meme 3 │       │
│   😄 HAPPY  82%      │  └────────┘ └────────┘ └────────┘       │
│   ████████████░░░░   │  ┌────────┐ ┌────────┐ ┌────────┐       │
├──────────────────────┤  │ meme 4 │ │ meme 5 │ │ meme 6 │       │
│  📋 History          │  └────────┘ └────────┘ └────────┘       │
│  📊 Graph            │  [🔄 Refresh Memes]   [⭐ Save Favorite] │
│  ⭐ Favorites        │                                          │
└──────────────────────┴──────────────────────────────────────────┘
```

---

## 📋 Features

| Feature | Details |
|---|---|
| **Emotions detected** | Happy, Sad, Angry, Surprised, Neutral, Fear, Disgust |
| **Meme sources** | Reddit (free), Meme-API (free), Giphy*, Tenor* |
| **Confidence meter** | Live color-coded bar per emotion |
| **Emotion history** | Timestamped log of every change |
| **Frequency graph** | Bar chart of emotion counts (requires matplotlib) |
| **Favorites** | Save memes locally to `favorites.json` |
| **Voice messages** | TTS announcement on emotion change (optional) |
| **Dark mode** | Full dark UI with accent colors per emotion |

\* Requires free API key

---

## 🚀 Quick Start

### 1. Clone / download the project

```bash
git clone <repo-url>
cd emotion_meme_app
```

### 2. Create a virtual environment (recommended)

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### 3. Install dependencies

#### Recommended (DeepFace — most accurate):
```bash
pip install opencv-python Pillow requests deepface tensorflow
```

#### Lighter alternative (FER):
```bash
pip install opencv-python Pillow requests fer
```

#### Optional extras:
```bash
pip install matplotlib     # for emotion frequency graph
pip install pyttsx3        # for voice messages
```

### 4. Run the app

```bash
python main.py
```

The webcam opens automatically. Emotion detection starts within 2–3 seconds.

---

## 🔑 API Keys (Optional but recommended)

The app works **without any API key** using Reddit's public JSON API
and meme-api.com. For more GIF content, add free API keys:

### Giphy (free — 1000 req/day)
1. Go to https://developers.giphy.com/
2. Create a free account → **Create an App**
3. Copy your **API Key**
4. Set environment variable:
   ```bash
   # Windows
   set GIPHY_API_KEY=your_key_here

   # macOS / Linux
   export GIPHY_API_KEY=your_key_here
   ```
   Or paste it directly in `meme_fetcher.py` line 25:
   ```python
   GIPHY_API_KEY = "your_key_here"
   ```

### Tenor (free — 300 req/min)
1. Go to https://developers.google.com/tenor/guides/quickstart
2. Create a Google Cloud project → enable Tenor API
3. Generate an API Key
4. Set `TENOR_API_KEY` the same way as Giphy above.

---

## 🧠 Emotion Detection Backends

### DeepFace (recommended)
- Most accurate, uses multiple face analysis models
- Requires TensorFlow (large download ~500 MB)
- Install: `pip install deepface tensorflow`
- First run downloads model weights automatically

### FER (faster / lighter)
- Uses MTCNN + mini-Xception model
- No GPU required, faster startup
- Slightly less accurate
- Install: `pip install fer`

The app auto-detects which library you have installed and uses it.
If **neither** is installed it runs in **demo mode** (cycles through
emotions every 5 seconds so you can test the UI).

---

## 📁 Project Structure

```
emotion_meme_app/
├── main.py              # Entry point
├── emotion_detector.py  # Webcam + emotion analysis
├── meme_fetcher.py      # Image/meme API client
├── ui.py                # Tkinter dark-mode UI
├── favorites.json       # Saved favorite memes (auto-created)
├── requirements.txt     # Python dependencies
└── README.md            # This file
```

---

## 🎮 How to Use

1. **Start** — run `python main.py`. Webcam opens automatically.
2. **Face the camera** — make expressions! Detection runs every 2.5 s.
3. **See memes** — the right panel loads 6 matching memes.
4. **Click a meme** — highlights it (green border).
5. **Save Favorite** — click ⭐ to save the selected meme locally.
6. **Refresh** — click 🔄 to fetch a new batch for the same emotion.
7. **History tab** — see every emotion change with timestamps.
8. **Graph tab** — bar chart of how often each emotion appeared.
9. **Favorites tab** — browse saved memes, open or remove them.
10. **Voice toggle** — check/uncheck 🔊 to enable/disable TTS.

---

## ❓ Troubleshooting

| Problem | Solution |
|---|---|
| `Cannot open camera index 0` | Check webcam is plugged in; try `camera_index=1` in `main.py` |
| DeepFace very slow first run | It downloads models (~150 MB) on first analysis — wait ~30 s |
| No memes loading | Check internet connection; Reddit rate limits ~60 req/min |
| TensorFlow install fails | Try `pip install tensorflow-cpu` for CPU-only version |
| `No module named tkinter` | Install: `sudo apt-get install python3-tk` (Linux) |
| Emotion never changes | Move around / change lighting / try different expressions |

---

## 🛠 Customization

- **Analysis speed**: Change `analysis_interval` in `emotion_detector.py` (default 2.5 s)
- **Image count**: Change `MAX_IMAGES` in `meme_fetcher.py` (default 6)
- **Subreddits**: Edit `EMOTION_QUERIES` dict in `meme_fetcher.py`
- **Colors**: Edit `COLORS` dict in `ui.py`
- **Camera index**: Change `camera_index=0` in `main.py`

---

## 📦 Dependencies Summary

| Package | Purpose | Required? |
|---|---|---|
| `opencv-python` | Webcam + face bounding box | ✅ Yes |
| `Pillow` | Image processing | ✅ Yes |
| `requests` | HTTP calls to meme APIs | ✅ Yes |
| `deepface` | Emotion detection (recommended) | One of these |
| `fer` | Emotion detection (lighter) | One of these |
| `tensorflow` | Backend for DeepFace | With deepface |
| `matplotlib` | Emotion frequency graph | Optional |
| `pyttsx3` | Voice TTS messages | Optional |

---

## 📄 License

MIT — free to use, modify, and distribute.
