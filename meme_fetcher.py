"""
meme_fetcher.py
================
Fetches meme/image URLs from free public APIs based on the detected emotion.

Supported sources (tried in order):
  1. Reddit JSON API  (no key needed)
  2. Meme API         (meme-api.com, no key needed)
  3. Giphy            (requires GIPHY_API_KEY env var or config)
  4. Tenor            (requires TENOR_API_KEY env var or config)

The fetcher returns a list of ImageResult objects containing
the URL, title, source, and whether it is a GIF.
"""

import os
import io
import time
import random
import threading
import requests
from dataclasses import dataclass, field
from PIL import Image, ImageTk
from typing import Callable

# ── Config ─────────────────────────────────────────────────────────────────────

GIPHY_API_KEY  = os.environ.get("GIPHY_API_KEY", "")   # set env var or paste here
TENOR_API_KEY  = os.environ.get("TENOR_API_KEY", "")   # set env var or paste here

REQUEST_TIMEOUT = 10   # seconds per HTTP request
MAX_IMAGES      = 6    # images to return per emotion


# ── Emotion → search terms ─────────────────────────────────────────────────────

EMOTION_QUERIES: dict[str, dict] = {
    "happy": {
        "reddit_subs":  ["memes", "wholesomememes", "funny", "aww"],
        "giphy_query":  "happy funny celebration",
        "tenor_query":  "happy dance meme",
        "reddit_search": "happy funny celebration meme",
    },
    "sad": {
        "reddit_subs":  ["wholesomememes", "MadeMeSmile", "aww", "memes"],
        "giphy_query":  "sad comforting wholesome",
        "tenor_query":  "sad but okay meme wholesome",
        "reddit_search": "wholesome comforting meme sad",
    },
    "angry": {
        "reddit_subs":  ["memes", "funny", "angryupvote"],
        "giphy_query":  "angry rage funny calm down",
        "tenor_query":  "angry rage meme",
        "reddit_search": "angry rage meme funny",
    },
    "surprised": {
        "reddit_subs":  ["memes", "funny", "unexpected"],
        "giphy_query":  "shocked surprised reaction",
        "tenor_query":  "shocked surprised meme",
        "reddit_search": "shocked surprised reaction meme",
    },
    "neutral": {
        "reddit_subs":  ["memes", "funny", "dankmemes"],
        "giphy_query":  "trending funny meme",
        "tenor_query":  "funny trending meme",
        "reddit_search": "trending meme funny",
    },
    "fear": {
        "reddit_subs":  ["memes", "funny", "Unexpected"],
        "giphy_query":  "scared funny spooky meme",
        "tenor_query":  "scared funny meme",
        "reddit_search": "scared funny spooky meme",
    },
    "disgust": {
        "reddit_subs":  ["memes", "funny", "Wellthatsucks"],
        "giphy_query":  "eww gross disgusted reaction",
        "tenor_query":  "disgusted eww meme",
        "reddit_search": "eww disgusted reaction meme",
    },
}


# ── Data model ─────────────────────────────────────────────────────────────────

@dataclass
class ImageResult:
    url:     str
    title:   str   = ""
    source:  str   = "unknown"
    is_gif:  bool  = False
    pil_img: object = field(default=None, repr=False)   # PIL.Image once loaded


# ── Fetcher class ──────────────────────────────────────────────────────────────

class MemeFetcher:
    """
    Fetches images/GIFs matching an emotion.
    All network calls happen on a background thread; a callback is
    invoked when results are ready.
    """

    def __init__(self):
        self._session = requests.Session()
        self._session.headers.update({
            "User-Agent": "EmotionMemeApp/1.0 (educational project)"
        })
        self._lock = threading.Lock()
        self._current_thread: threading.Thread | None = None

    # ── Public API ──────────────────────────────────────────────────────────────

    def fetch_async(
        self,
        emotion: str,
        callback: Callable[[list[ImageResult]], None],
        n: int = MAX_IMAGES,
    ):
        """
        Kick off a background fetch for `emotion`.
        `callback(results)` is called on the worker thread when done.
        """
        t = threading.Thread(
            target=self._fetch_and_callback,
            args=(emotion, callback, n),
            daemon=True,
        )
        with self._lock:
            self._current_thread = t
        t.start()

    def fetch_sync(self, emotion: str, n: int = MAX_IMAGES) -> list[ImageResult]:
        """Blocking version for simple use cases."""
        return self._fetch(emotion, n)

    # ── Internal ────────────────────────────────────────────────────────────────

    def _fetch_and_callback(self, emotion, callback, n):
        results = self._fetch(emotion, n)
        callback(results)

    def _fetch(self, emotion: str, n: int) -> list[ImageResult]:
        """Try each source in order until we have enough results."""
        emotion = emotion.lower()
        if emotion not in EMOTION_QUERIES:
            emotion = "neutral"

        results: list[ImageResult] = []

        # 1. Reddit (no API key needed)
        try:
            results += self._fetch_reddit(emotion, n)
        except Exception as e:
            print(f"[MemeFetcher] Reddit error: {e}")

        # 2. Meme API (meme-api.com)
        if len(results) < n:
            try:
                results += self._fetch_meme_api(emotion, n - len(results))
            except Exception as e:
                print(f"[MemeFetcher] MemeAPI error: {e}")

        # 3. Giphy (if key provided)
        if len(results) < n and GIPHY_API_KEY:
            try:
                results += self._fetch_giphy(emotion, n - len(results))
            except Exception as e:
                print(f"[MemeFetcher] Giphy error: {e}")

        # 4. Tenor (if key provided)
        if len(results) < n and TENOR_API_KEY:
            try:
                results += self._fetch_tenor(emotion, n - len(results))
            except Exception as e:
                print(f"[MemeFetcher] Tenor error: {e}")

        # Deduplicate by URL
        seen = set()
        unique = []
        for r in results:
            if r.url not in seen:
                seen.add(r.url)
                unique.append(r)

        random.shuffle(unique)
        selected = unique[:n]

        # Download actual image data
        for res in selected:
            self._load_image(res)

        return selected

    # ── Reddit ──────────────────────────────────────────────────────────────────

    def _fetch_reddit(self, emotion: str, n: int) -> list[ImageResult]:
        config = EMOTION_QUERIES[emotion]
        subs = config["reddit_subs"]
        subreddit = random.choice(subs)

        url = f"https://www.reddit.com/r/{subreddit}/hot.json?limit=50"
        resp = self._session.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        results = []
        posts = data.get("data", {}).get("children", [])
        random.shuffle(posts)
        for post in posts:
            pd = post.get("data", {})
            if pd.get("is_video") or pd.get("stickied"):
                continue
            img_url = self._extract_reddit_image(pd)
            if img_url:
                is_gif = img_url.lower().endswith(".gif")
                results.append(ImageResult(
                    url=img_url,
                    title=pd.get("title", "")[:80],
                    source="Reddit",
                    is_gif=is_gif,
                ))
                if len(results) >= n:
                    break
        return results

    def _extract_reddit_image(self, post_data: dict) -> str | None:
        """Pull the best image URL from a Reddit post dict."""
        # Direct image link
        url = post_data.get("url", "")
        if url.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
            return url

        # Preview images
        preview = post_data.get("preview", {})
        images = preview.get("images", [])
        if images:
            source = images[0].get("source", {})
            src_url = source.get("url", "").replace("&amp;", "&")
            if src_url:
                return src_url

        return None

    # ── Meme API ────────────────────────────────────────────────────────────────

    def _fetch_meme_api(self, emotion: str, n: int) -> list[ImageResult]:
        """https://meme-api.com  — free, no key required."""
        config = EMOTION_QUERIES[emotion]
        sub = random.choice(config["reddit_subs"])
        url = f"https://meme-api.com/gimme/{sub}/{min(n, 20)}"
        resp = self._session.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for meme in data.get("memes", []):
            img_url = meme.get("url", "")
            if img_url:
                results.append(ImageResult(
                    url=img_url,
                    title=meme.get("title", "")[:80],
                    source="Meme API",
                    is_gif=img_url.lower().endswith(".gif"),
                ))
        return results

    # ── Giphy ───────────────────────────────────────────────────────────────────

    def _fetch_giphy(self, emotion: str, n: int) -> list[ImageResult]:
        config = EMOTION_QUERIES[emotion]
        query = config["giphy_query"]
        url = (
            "https://api.giphy.com/v1/gifs/search"
            f"?api_key={GIPHY_API_KEY}&q={requests.utils.quote(query)}"
            f"&limit={n}&rating=pg"
        )
        resp = self._session.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for gif in data.get("data", []):
            img_url = (
                gif.get("images", {})
                   .get("fixed_height", {})
                   .get("url", "")
            )
            if img_url:
                results.append(ImageResult(
                    url=img_url,
                    title=gif.get("title", "")[:80],
                    source="Giphy",
                    is_gif=True,
                ))
        return results

    # ── Tenor ───────────────────────────────────────────────────────────────────

    def _fetch_tenor(self, emotion: str, n: int) -> list[ImageResult]:
        config = EMOTION_QUERIES[emotion]
        query = config["tenor_query"]
        url = (
            "https://tenor.googleapis.com/v2/search"
            f"?q={requests.utils.quote(query)}&key={TENOR_API_KEY}"
            f"&limit={n}&contentfilter=medium"
        )
        resp = self._session.get(url, timeout=REQUEST_TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        results = []
        for result in data.get("results", []):
            media = result.get("media_formats", {})
            gif_data = media.get("gif", media.get("tinygif", {}))
            img_url = gif_data.get("url", "")
            if img_url:
                results.append(ImageResult(
                    url=img_url,
                    title=result.get("title", "")[:80],
                    source="Tenor",
                    is_gif=True,
                ))
        return results

    # ── Image loading ────────────────────────────────────────────────────────────

    def _load_image(self, result: ImageResult, size: tuple = (280, 200)):
        """Download and resize image; stores PIL.Image in result.pil_img."""
        try:
            resp = self._session.get(result.url, timeout=REQUEST_TIMEOUT, stream=True)
            resp.raise_for_status()
            img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
            img.thumbnail(size, Image.LANCZOS)
            result.pil_img = img
        except Exception as e:
            print(f"[MemeFetcher] Could not load image {result.url}: {e}")
            result.pil_img = self._placeholder(size)

    @staticmethod
    def _placeholder(size: tuple) -> Image.Image:
        """Create a simple dark placeholder image."""
        img = Image.new("RGBA", size, (30, 30, 40, 255))
        return img
