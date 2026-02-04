"""
RedTape: AI agent that waits on hold for users.

Bridges Twilio Media Streams (G.711 μ-law @ 8kHz) to Google Gemini Live API 
(PCM @ 16kHz) for real-time audio classification.
"""

__version__ = "0.1.0"

from .transcoder import AudioTranscoder
from .gemini_client import GeminiLiveClient, ClassificationToken, parse_classification_token
from .session import CallSession, SessionConfig, CallState
from .barge_in import TwilioClient, TwilioConfig, BargeInHandler

__all__ = [
    "AudioTranscoder",
    "GeminiLiveClient",
    "ClassificationToken",
    "parse_classification_token",
    "CallSession",
    "SessionConfig",
    "CallState",
    "TwilioClient",
    "TwilioConfig",
    "BargeInHandler",
]
