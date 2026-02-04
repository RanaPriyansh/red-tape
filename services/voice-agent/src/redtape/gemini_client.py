"""
Gemini Live API WebSocket Client for RedTape.

Provides real-time audio classification via Google's Gemini Multimodal Live API.
The client streams audio and receives classification tokens:
- [MUSIC] - Hold music detected
- [ROBOT_VOICE] - IVR/automated message
- [HUMAN_DETECTED] - Live human representative

Reference: https://ai.google.dev/gemini-api/docs/live
"""

import asyncio
import base64
import json
import logging
import re
from enum import Enum
from typing import Awaitable, Callable, Final, Optional

import websockets
from websockets.client import WebSocketClientProtocol

logger = logging.getLogger("redtape.gemini")


class ClassificationToken(str, Enum):
    """Classification tokens output by Gemini."""
    MUSIC = "[MUSIC]"
    ROBOT_VOICE = "[ROBOT_VOICE]"
    HUMAN_DETECTED = "[HUMAN_DETECTED]"


# System instruction for audio classification
# Carefully engineered to produce discrete tokens with minimal latency
SYSTEM_INSTRUCTION: Final[str] = """
You are RedTape, an audio classification sentinel. Your ONLY job is to analyze
incoming telephone hold audio in real-time and instantly output ONE classification
token per analysis window.

## YOUR OUTPUT TOKENS (output ONLY these, nothing else):

- `[MUSIC]` — Hold music, jingles, or instrumental audio
- `[ROBOT_VOICE]` — Automated IVR, pre-recorded messages, robotic speech patterns
- `[HUMAN_DETECTED]` — A live human representative is speaking

## CRITICAL INSTRUCTIONS:

1. SPEED IS PARAMOUNT: Output your classification within 200ms of receiving audio.
2. STRICT TOKEN OUTPUT: Do not output any conversational text, explanations, or punctuation outside the square brackets.
3. BIAS TOWARD HUMAN_DETECTED: If you hear any non-repetitive speech that could be a human, output [HUMAN_DETECTED]. False alarms are better than missing the representative.
4. CONTINUOUS MONITORING: Output a token for every 500ms audio window you receive.
5. NO EXPLANATIONS: Never output anything except the three tokens above.

## DETECTION HINTS:

- Hold music: repetitive patterns, instruments, no speech
- Robot/IVR: "Your call is important to us", "Please hold", synthesized voice
- Human: Natural speech patterns, "Hello?", "How can I help you?", varied intonation
""".strip()

# Regex pattern to extract classification tokens from Gemini output
TOKEN_PATTERN: Final[re.Pattern] = re.compile(
    r"\[(MUSIC|ROBOT_VOICE|HUMAN_DETECTED)\]"
)


class GeminiLiveClient:
    """
    WebSocket client for Google Gemini Multimodal Live API.
    
    Handles:
    - Connection and setup handshake
    - Streaming audio input
    - Parsing classification tokens from responses
    
    Usage:
        async def on_token(token: ClassificationToken):
            print(f"Detected: {token}")
        
        client = GeminiLiveClient(api_key, on_token)
        await client.connect()
        await client.send_audio(pcm_bytes)
        await client.close()
    """
    
    # Gemini Live API endpoint (v1beta)
    WS_URL_TEMPLATE: Final[str] = (
        "wss://generativelanguage.googleapis.com/ws/"
        "google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
        "?key={api_key}"
    )
    
    # Model to use for audio classification
    MODEL: Final[str] = "models/gemini-2.0-flash-exp"
    
    def __init__(
        self,
        api_key: str,
        on_token_callback: Callable[[ClassificationToken], Awaitable[None]],
        *,
        model: str | None = None,
    ) -> None:
        """
        Initialize the Gemini client.
        
        Args:
            api_key: Google AI API key
            on_token_callback: Async callback invoked when a classification token is received
            model: Optional model override (defaults to gemini-2.0-flash-exp)
        """
        self.api_key = api_key
        self.on_token = on_token_callback
        self.model = model or self.MODEL
        
        self._ws: Optional[WebSocketClientProtocol] = None
        self._connected = False
        self._listener_task: Optional[asyncio.Task] = None
        self._setup_complete = asyncio.Event()
    
    @property
    def is_connected(self) -> bool:
        """Check if client is connected and ready."""
        return self._connected and self._setup_complete.is_set()
    
    async def connect(self) -> None:
        """
        Establish WebSocket connection to Gemini and send setup message.
        
        Raises:
            ConnectionError: If connection fails
            TimeoutError: If setup handshake times out
        """
        url = self.WS_URL_TEMPLATE.format(api_key=self.api_key)
        
        try:
            self._ws = await websockets.connect(
                url,
                additional_headers={"Content-Type": "application/json"},
                ping_interval=20,  # Keep-alive for long holds
                ping_timeout=10,
            )
            self._connected = True
            logger.info("Connected to Gemini Live API")
        except Exception as e:
            logger.error(f"Failed to connect to Gemini: {e}")
            raise ConnectionError(f"Gemini connection failed: {e}") from e
        
        # Send setup message
        await self._send_setup()
        
        # Wait for setup confirmation
        try:
            setup_response = await asyncio.wait_for(
                self._ws.recv(),
                timeout=10.0
            )
            setup_data = json.loads(setup_response)
            
            if "setupComplete" in setup_data:
                self._setup_complete.set()
                logger.info("Gemini setup complete")
            else:
                logger.warning(f"Unexpected setup response: {setup_data}")
                # Still mark as complete if we got any response
                self._setup_complete.set()
                
        except asyncio.TimeoutError:
            logger.error("Gemini setup timed out")
            await self.close()
            raise TimeoutError("Gemini setup handshake timed out")
        
        # Start background listener for responses
        self._listener_task = asyncio.create_task(self._listen_for_responses())
    
    async def _send_setup(self) -> None:
        """Send the setup configuration message."""
        setup_msg = {
            "setup": {
                "model": self.model,
                "generationConfig": {
                    "responseModalities": ["TEXT"],  # We want text tokens, not audio
                    "temperature": 0.1,  # Low temperature for consistent classification
                    "maxOutputTokens": 16,  # Tokens are short
                },
                "systemInstruction": {
                    "parts": [{"text": SYSTEM_INSTRUCTION}]
                }
            }
        }
        
        await self._ws.send(json.dumps(setup_msg))
        logger.debug("Sent Gemini setup message")
    
    async def send_audio(self, pcm_bytes: bytes) -> None:
        """
        Send PCM audio chunk to Gemini for classification.
        
        Args:
            pcm_bytes: PCM 16-bit audio at 16kHz mono
        """
        if not self.is_connected:
            logger.warning("Cannot send audio: not connected")
            return
        
        audio_b64 = base64.b64encode(pcm_bytes).decode("ascii")
        
        msg = {
            "realtimeInput": {
                "mediaChunks": [{
                    "mimeType": "audio/pcm;rate=16000",
                    "data": audio_b64
                }]
            }
        }
        
        try:
            await self._ws.send(json.dumps(msg))
        except websockets.exceptions.ConnectionClosed:
            logger.error("Connection closed while sending audio")
            self._connected = False
    
    async def _listen_for_responses(self) -> None:
        """Background task to process Gemini responses."""
        try:
            async for message in self._ws:
                await self._process_response(message)
        except websockets.exceptions.ConnectionClosed as e:
            logger.info(f"Gemini connection closed: {e}")
        except Exception as e:
            logger.error(f"Error in Gemini listener: {e}")
        finally:
            self._connected = False
    
    async def _process_response(self, message: str) -> None:
        """
        Process a response message from Gemini.
        
        Extracts classification tokens and invokes callback.
        """
        try:
            data = json.loads(message)
        except json.JSONDecodeError:
            logger.warning(f"Invalid JSON from Gemini: {message[:100]}")
            return
        
        # Handle interruption (barge-in from Gemini's perspective)
        if data.get("serverContent", {}).get("interrupted"):
            logger.debug("Gemini detected interruption")
            return
        
        # Extract text from model turn
        server_content = data.get("serverContent", {})
        model_turn = server_content.get("modelTurn", {})
        parts = model_turn.get("parts", [])
        
        for part in parts:
            if "text" in part:
                text = part["text"].strip()
                await self._parse_tokens(text)
    
    async def _parse_tokens(self, text: str) -> None:
        """
        Parse classification tokens from text and invoke callback.
        
        Args:
            text: Raw text from Gemini response
        """
        # Find all token matches
        matches = TOKEN_PATTERN.findall(text)
        
        for match in matches:
            try:
                token = ClassificationToken(f"[{match}]")
                logger.info(f"Classification token: {token.value}")
                await self.on_token(token)
            except ValueError:
                logger.warning(f"Unknown token: {match}")
        
        # Log if we got text but no valid tokens
        if text and not matches:
            logger.debug(f"Non-token text from Gemini: {text[:100]}")
    
    async def close(self) -> None:
        """Close the WebSocket connection."""
        self._connected = False
        
        if self._listener_task and not self._listener_task.done():
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
        
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None
        
        logger.info("Gemini client closed")


def parse_classification_token(text: str) -> ClassificationToken | None:
    """
    Parse a classification token from text.
    
    Utility function for testing and external use.
    
    Args:
        text: Text potentially containing a token
        
    Returns:
        ClassificationToken if found, None otherwise
    """
    match = TOKEN_PATTERN.search(text)
    if match:
        try:
            return ClassificationToken(f"[{match.group(1)}]")
        except ValueError:
            return None
    return None
