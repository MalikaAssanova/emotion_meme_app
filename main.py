"""
Emotion Meme Matcher - Main Entry Point
========================================
Run this file to start the application.

Usage:
    python main.py

Requirements:
    See README.md for full installation instructions.
"""

import sys
import os

# Ensure the app directory is in the path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui import EmotionMemeApp

if __name__ == "__main__":
    app = EmotionMemeApp()
    app.run()
