"""
MenZ-Moonshine
Moonshine Voiceベースの音声認識システム
"""

__version__ = "1.0.0"
__author__ = "MenZ Project"

from .config import MoonshineConfig
from .model import MoonshineModel

__all__ = ["MoonshineConfig", "MoonshineModel"]
