"""
Call Session and State Machine for RedTape.

Manages the lifecycle of a single phone call, including:
- Audio transcoding and buffering
- Gemini classification integration
- State machine with debounced human detection
- Barge-in triggering
"""

import asyncio
import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Callable, Optional, Awaitable

from .transcoder import AudioTranscoder
from .gemini_client import GeminiLiveClient, ClassificationToken

logger = logging.getLogger("redtape.session")


class CallState(Enum):
    """
    State machine for call classification.
    
    State Transitions:
        MONITORING -> CONFIRMING  (first [HUMAN_DETECTED])
        CONFIRMING -> BARGE_IN    (second consecutive [HUMAN_DETECTED])
        CONFIRMING -> MONITORING  (any non-human token)
        BARGE_IN -> TALKING       (user patched in)
        Any -> ENDED              (call terminated)
    """
    MONITORING = auto()   # Listening for human, hold music playing
    CONFIRMING = auto()   # Got one human detection, need confirmation
    BARGE_IN = auto()     # Human confirmed, initiating user patch-in
    TALKING = auto()      # User connected to human representative
    ENDED = auto()        # Call terminated


@dataclass
class SessionConfig:
    """Configuration for a call session."""
    call_sid: str
    stream_sid: str = ""
    user_phone: str = ""
    
    # Buffer settings
    buffer_threshold_ms: int = 100  # Buffer audio before sending to Gemini
    
    # Debounce settings
    human_confirmations_required: int = 2  # Consecutive [HUMAN_DETECTED] required


@dataclass
class SessionMetrics:
    """Metrics for a call session."""
    chunks_received: int = 0
    chunks_sent_to_gemini: int = 0
    classifications: dict = field(default_factory=lambda: {
        "MUSIC": 0,
        "ROBOT_VOICE": 0,
        "HUMAN_DETECTED": 0,
    })
    human_detection_streak: int = 0


class CallSession:
    """
    Manages a single call session between Twilio and Gemini.
    
    Responsibilities:
    - Buffer incoming audio chunks from Twilio
    - Transcode μ-law to PCM
    - Stream to Gemini for classification
    - Manage state machine for human detection
    - Trigger barge-in when human confirmed
    
    Usage:
        session = CallSession(config, api_key, on_barge_in)
        await session.start()
        await session.process_twilio_audio(base64_payload)
        await session.stop()
    """
    
    # Buffer size: 100ms at 16kHz, 16-bit = 3200 bytes
    # This balances latency (want quick response) with accuracy (need enough audio)
    DEFAULT_BUFFER_THRESHOLD = 3200
    
    def __init__(
        self,
        config: SessionConfig,
        gemini_api_key: str,
        on_barge_in: Optional[Callable[["CallSession"], Awaitable[None]]] = None,
        on_state_change: Optional[Callable[[CallState, CallState], Awaitable[None]]] = None,
    ) -> None:
        """
        Initialize a call session.
        
        Args:
            config: Session configuration
            gemini_api_key: API key for Gemini
            on_barge_in: Callback when human is confirmed (2 consecutive detections)
            on_state_change: Callback when state changes
        """
        self.config = config
        self.api_key = gemini_api_key
        self.on_barge_in = on_barge_in
        self.on_state_change = on_state_change
        
        # Components
        self.transcoder = AudioTranscoder()
        self.gemini: Optional[GeminiLiveClient] = None
        
        # State
        self._state = CallState.MONITORING
        self._human_streak = 0
        
        # Audio buffer
        self._audio_buffer = bytearray()
        self._buffer_threshold = (
            config.buffer_threshold_ms * 16000 * 2 // 1000  # ms to bytes @ 16kHz 16-bit
        )
        
        # Metrics
        self.metrics = SessionMetrics()
        
        # Control
        self._running = False
    
    @property
    def state(self) -> CallState:
        """Current call state."""
        return self._state
    
    @property
    def call_sid(self) -> str:
        """Call SID from config."""
        return self.config.call_sid
    
    async def start(self) -> None:
        """
        Start the session and connect to Gemini.
        
        Raises:
            ConnectionError: If Gemini connection fails
        """
        if self._running:
            logger.warning(f"[{self.call_sid}] Session already running")
            return
        
        logger.info(f"[{self.call_sid}] Starting session")
        
        # Create Gemini client
        self.gemini = GeminiLiveClient(
            api_key=self.api_key,
            on_token_callback=self._on_classification
        )
        
        # Connect to Gemini
        await self.gemini.connect()
        self._running = True
        
        logger.info(f"[{self.call_sid}] Session started, state={self._state.name}")
    
    async def stop(self) -> None:
        """Stop the session and clean up resources."""
        if not self._running:
            return
        
        logger.info(f"[{self.call_sid}] Stopping session")
        self._running = False
        
        # Change state
        await self._set_state(CallState.ENDED)
        
        # Close Gemini
        if self.gemini:
            await self.gemini.close()
            self.gemini = None
        
        # Clear buffer
        self._audio_buffer.clear()
        
        # Log metrics
        logger.info(
            f"[{self.call_sid}] Session metrics: "
            f"chunks={self.metrics.chunks_received}, "
            f"sent={self.metrics.chunks_sent_to_gemini}, "
            f"classifications={self.metrics.classifications}"
        )
    
    async def process_twilio_audio(self, mulaw_b64: str) -> None:
        """
        Process incoming audio from Twilio.
        
        Args:
            mulaw_b64: Base64-encoded μ-law audio from Twilio
        """
        if not self._running or self._state == CallState.ENDED:
            return
        
        self.metrics.chunks_received += 1
        
        # Transcode to PCM
        pcm_chunk = self.transcoder.mulaw_to_pcm(mulaw_b64)
        
        # Buffer the audio
        self._audio_buffer.extend(pcm_chunk)
        
        # Send to Gemini when buffer is full
        if len(self._audio_buffer) >= self._buffer_threshold:
            await self._flush_buffer()
    
    async def _flush_buffer(self) -> None:
        """Send buffered audio to Gemini."""
        if not self._audio_buffer or not self.gemini:
            return
        
        audio_data = bytes(self._audio_buffer)
        self._audio_buffer.clear()
        
        self.metrics.chunks_sent_to_gemini += 1
        await self.gemini.send_audio(audio_data)
    
    async def _on_classification(self, token: ClassificationToken) -> None:
        """
        Handle classification token from Gemini.
        
        Implements the debouncing logic: requires 2 consecutive
        [HUMAN_DETECTED] tokens to trigger barge-in.
        """
        # Update metrics
        token_name = token.name
        self.metrics.classifications[token_name] = (
            self.metrics.classifications.get(token_name, 0) + 1
        )
        
        logger.info(f"[{self.call_sid}] Classification: {token.value}")
        
        # State machine logic
        if token == ClassificationToken.HUMAN_DETECTED:
            await self._handle_human_detected()
        else:
            await self._handle_non_human(token)
    
    async def _handle_human_detected(self) -> None:
        """Handle a [HUMAN_DETECTED] token."""
        self._human_streak += 1
        self.metrics.human_detection_streak = self._human_streak
        
        logger.debug(
            f"[{self.call_sid}] Human streak: {self._human_streak}/"
            f"{self.config.human_confirmations_required}"
        )
        
        if self._state == CallState.MONITORING:
            # First detection - move to confirming
            await self._set_state(CallState.CONFIRMING)
            
        elif self._state == CallState.CONFIRMING:
            # Check if we have enough confirmations
            if self._human_streak >= self.config.human_confirmations_required:
                await self._trigger_barge_in()
    
    async def _handle_non_human(self, token: ClassificationToken) -> None:
        """Handle a non-human token (MUSIC or ROBOT_VOICE)."""
        # Reset streak
        self._human_streak = 0
        self.metrics.human_detection_streak = 0
        
        # If we were confirming, go back to monitoring
        if self._state == CallState.CONFIRMING:
            logger.info(f"[{self.call_sid}] False alarm, back to monitoring")
            await self._set_state(CallState.MONITORING)
    
    async def _trigger_barge_in(self) -> None:
        """Trigger the barge-in sequence."""
        logger.info(f"[{self.call_sid}] 🚨 HUMAN CONFIRMED! Triggering barge-in")
        
        await self._set_state(CallState.BARGE_IN)
        
        # Invoke callback
        if self.on_barge_in:
            try:
                await self.on_barge_in(self)
            except Exception as e:
                logger.error(f"[{self.call_sid}] Barge-in callback failed: {e}")
    
    async def _set_state(self, new_state: CallState) -> None:
        """Update state and invoke callback."""
        if new_state == self._state:
            return
        
        old_state = self._state
        self._state = new_state
        
        logger.info(f"[{self.call_sid}] State: {old_state.name} -> {new_state.name}")
        
        if self.on_state_change:
            try:
                await self.on_state_change(old_state, new_state)
            except Exception as e:
                logger.error(f"[{self.call_sid}] State change callback failed: {e}")
    
    def set_talking(self) -> None:
        """
        Mark session as in TALKING state (user connected).
        
        Called by the bridge when user joins the call.
        """
        if self._state == CallState.BARGE_IN:
            asyncio.create_task(self._set_state(CallState.TALKING))
