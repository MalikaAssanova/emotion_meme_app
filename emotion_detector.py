"""
emotion_detector.py
====================
Handles webcam capture and facial emotion detection using DeepFace.
Falls back to FER library if DeepFace is unavailable.

Detected emotions:
    happy, sad, angry, surprised, neutral, fear, disgust
"""

import cv2
import numpy as np
import threading
import time
from collections import deque

# ── Attempt to import DeepFace, fall back to FER ──────────────────────────────
BACKEND = None

try:
    from deepface import DeepFace
    BACKEND = "deepface"
    print("[EmotionDetector] Using DeepFace backend.")
except ImportError:
    pass

if BACKEND is None:
    try:
        from fer import FER
        BACKEND = "fer"
        print("[EmotionDetector] Using FER backend.")
    except ImportError:
        pass

if BACKEND is None:
    print("[EmotionDetector] WARNING: No emotion library found. Install deepface or fer.")
    print("  pip install deepface   (recommended)")
    print("  pip install fer")


# ── Emotion smoothing helper ───────────────────────────────────────────────────

class EmotionSmoother:
    """
    Keeps a rolling window of the last N detections and returns
    the most-voted emotion + averaged confidence.
    """
    def __init__(self, window: int = 5):
        self.window = window
        self._history: deque = deque(maxlen=window)

    def update(self, emotion: str, confidence: float):
        self._history.append((emotion, confidence))

    def get_smoothed(self):
        if not self._history:
            return "neutral", 0.0
        emotion_votes: dict = {}
        conf_sum: dict = {}
        for em, cf in self._history:
            emotion_votes[em] = emotion_votes.get(em, 0) + 1
            conf_sum[em] = conf_sum.get(em, 0) + cf
        best = max(emotion_votes, key=emotion_votes.get)
        avg_conf = conf_sum[best] / emotion_votes[best]
        return best, round(avg_conf, 2)


# ── Main Detector Class ────────────────────────────────────────────────────────

class EmotionDetector:
    """
    Captures frames from the webcam and runs emotion analysis
    on a background thread to avoid blocking the UI.
    """

    # Map raw library keys → canonical lowercase names
    EMOTION_MAP = {
        "happy":     "happy",
        "happiness": "happy",
        "sad":       "sad",
        "sadness":   "sad",
        "angry":     "angry",
        "anger":     "angry",
        "surprise":  "surprised",
        "surprised": "surprised",
        "neutral":   "neutral",
        "fear":      "fear",
        "fearful":   "fear",
        "disgust":   "disgust",
        "disgusted": "disgust",
    }

    VALID_EMOTIONS = {"happy", "sad", "angry", "surprised", "neutral", "fear", "disgust"}

    def __init__(self, camera_index: int = 0, analysis_interval: float = 2.5):
        """
        Args:
            camera_index:      Which webcam to open (0 = default).
            analysis_interval: Seconds between emotion analysis calls.
        """
        self.camera_index = camera_index
        self.analysis_interval = analysis_interval

        self.cap: cv2.VideoCapture | None = None
        self._frame: np.ndarray | None = None
        self._frame_lock = threading.Lock()

        self.current_emotion: str = "neutral"
        self.current_confidence: float = 0.0
        self.emotion_changed: bool = False  # flag consumed by UI

        self._smoother = EmotionSmoother(window=5)
        self._running = False
        self._capture_thread: threading.Thread | None = None
        self._analysis_thread: threading.Thread | None = None

        # Emotion history: list of (timestamp, emotion) tuples
        self.emotion_history: list = []

        # FER detector instance (if using FER backend)
        self._fer_detector = None
        if BACKEND == "fer":
            self._fer_detector = FER(mtcnn=False)

        # Haar cascade fallback for face bounding box drawing
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        self._face_cascade = cv2.CascadeClassifier(cascade_path)

    # ── Public API ─────────────────────────────────────────────────────────────

    def start(self):
        """Open webcam and start background threads."""
        self.cap = cv2.VideoCapture(self.camera_index)
        if not self.cap.isOpened():
            raise RuntimeError(
                f"Cannot open camera index {self.camera_index}. "
                "Check that a webcam is connected."
            )
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.cap.set(cv2.CAP_PROP_FPS, 30)

        self._running = True
        self._capture_thread = threading.Thread(target=self._capture_loop, daemon=True)
        self._analysis_thread = threading.Thread(target=self._analysis_loop, daemon=True)
        self._capture_thread.start()
        self._analysis_thread.start()
        print("[EmotionDetector] Started.")

    def stop(self):
        """Stop threads and release camera."""
        self._running = False
        if self.cap:
            self.cap.release()
        print("[EmotionDetector] Stopped.")

    def get_frame(self) -> np.ndarray | None:
        """Return the latest annotated webcam frame (thread-safe)."""
        with self._frame_lock:
            return self._frame.copy() if self._frame is not None else None

    def get_emotion(self) -> tuple[str, float]:
        """Return (emotion, confidence) tuple."""
        return self.current_emotion, self.current_confidence

    def consume_emotion_change(self) -> bool:
        """Returns True once after an emotion change, then resets flag."""
        if self.emotion_changed:
            self.emotion_changed = False
            return True
        return False

    # ── Internal threads ───────────────────────────────────────────────────────

    def _capture_loop(self):
        """Continuously grab frames from the webcam."""
        while self._running:
            if self.cap and self.cap.isOpened():
                ret, frame = self.cap.read()
                if ret:
                    annotated = self._annotate_frame(frame)
                    with self._frame_lock:
                        self._frame = annotated
            time.sleep(1 / 30)  # ~30 fps

    def _analysis_loop(self):
        """Run emotion analysis every `analysis_interval` seconds."""
        while self._running:
            time.sleep(self.analysis_interval)
            frame = self.get_frame()
            if frame is None:
                continue
            emotion, confidence = self._analyze(frame)
            if emotion:
                self._smoother.update(emotion, confidence)
                smoothed_emotion, smoothed_conf = self._smoother.get_smoothed()
                prev = self.current_emotion
                self.current_emotion = smoothed_emotion
                self.current_confidence = smoothed_conf
                if smoothed_emotion != prev:
                    self.emotion_changed = True
                    self.emotion_history.append((time.time(), smoothed_emotion))

    def _analyze(self, frame: np.ndarray) -> tuple[str, float]:
        """Run the chosen backend and return (emotion, confidence 0-1)."""
        if BACKEND is None:
            # Demo mode: cycle through emotions slowly
            emotions = list(self.VALID_EMOTIONS)
            idx = int(time.time() / 5) % len(emotions)
            return emotions[idx], 0.75

        try:
            if BACKEND == "deepface":
                result = DeepFace.analyze(
                    frame,
                    actions=["emotion"],
                    enforce_detection=False,
                    silent=True,
                )
                if isinstance(result, list):
                    result = result[0]
                raw_emotion = result["dominant_emotion"].lower()
                scores = result.get("emotion", {})
                confidence = scores.get(raw_emotion, 75.0) / 100.0

            elif BACKEND == "fer":
                result = self._fer_detector.detect_emotions(frame)
                if not result:
                    return "neutral", 0.5
                emotions_dict = result[0]["emotions"]
                raw_emotion = max(emotions_dict, key=emotions_dict.get)
                confidence = emotions_dict[raw_emotion]

            else:
                return "neutral", 0.5

            canonical = self.EMOTION_MAP.get(raw_emotion, raw_emotion)
            if canonical not in self.VALID_EMOTIONS:
                canonical = "neutral"
            return canonical, min(max(float(confidence), 0.0), 1.0)

        except Exception as e:
            # Silently ignore frames that fail analysis
            return None, 0.0

    def _annotate_frame(self, frame: np.ndarray) -> np.ndarray:
        """Draw face bounding boxes and emotion label on the frame."""
        display = frame.copy()
        gray = cv2.cvtColor(display, cv2.COLOR_BGR2GRAY)
        faces = self._face_cascade.detectMultiScale(
            gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
        )
        for (x, y, w, h) in faces:
            cv2.rectangle(display, (x, y), (x + w, y + h), (0, 255, 180), 2)

        # Emotion label overlay
        label = f"{self.current_emotion.upper()}  {int(self.current_confidence * 100)}%"
        cv2.putText(
            display, label,
            (10, display.shape[0] - 15),
            cv2.FONT_HERSHEY_DUPLEX, 0.7,
            (0, 255, 180), 2, cv2.LINE_AA,
        )
        return display
