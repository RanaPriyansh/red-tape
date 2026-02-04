# RedTape Voice Agent — Technical Specification

> A Python-based AI agent that waits on hold for users, detecting when a human representative answers

---

## 1. System Architecture

```mermaid
flowchart TB
    subgraph PSTN["☎️ PSTN / Phone Network"]
        CALLER["User's Phone"]
        HOLDLINE["Business Hold Line"]
    end

    subgraph TWILIO["🔷 Twilio Voice"]
        TW_VOICE["Twilio<br/>Programmable Voice"]
        TW_STREAM["Media Stream<br/>(WebSocket)"]
    end

    subgraph REDTAPE["🔴 RedTape Backend (FastAPI)"]
        WS_BRIDGE["WebSocket Bridge<br/>/ws/call/{call_sid}"]
        TRANSCODER["Audio Transcoder<br/>(μ-law → PCM)"]
        STATE_MACHINE["State Machine<br/>Controller"]
        PATCH_ENGINE["Patch / Barge-In<br/>Engine"]
    end

    subgraph GEMINI["🟢 Google Gemini"]
        GEMINI_LIVE["Multimodal Live API<br/>(WebSocket)"]
        CLASSIFIER["Audio Classifier<br/>[MUSIC] [ROBOT] [HUMAN]"]
    end

    subgraph NOTIFY["📱 User Notification"]
        WEBHOOK["Webhook / Push"]
        SMS["SMS Alert"]
        VOICE_PATCH["Voice Patch"]
    end

    CALLER -->|"Initiates Call"| TW_VOICE
    TW_VOICE -->|"Connects to"| HOLDLINE
    TW_VOICE -->|"<Connect><Stream>"| TW_STREAM
    TW_STREAM <-->|"audio/x-mulaw<br/>Base64 Chunks"| WS_BRIDGE
    WS_BRIDGE --> TRANSCODER
    TRANSCODER -->|"audio/pcm<br/>16-bit 16kHz"| GEMINI_LIVE
    GEMINI_LIVE --> CLASSIFIER
    CLASSIFIER -->|"[MUSIC]<br/>[ROBOT_VOICE]<br/>[HUMAN_DETECTED]"| STATE_MACHINE
    STATE_MACHINE -->|"On HUMAN"| PATCH_ENGINE
    PATCH_ENGINE --> WEBHOOK
    PATCH_ENGINE --> SMS
    PATCH_ENGINE -->|"Dial User In"| VOICE_PATCH
    VOICE_PATCH -.->|"Conference Bridge"| TW_VOICE

    style REDTAPE fill:#1a1a2e,stroke:#e94560,color:#fff
    style GEMINI fill:#0d4d0d,stroke:#00ff00,color:#fff
    style TWILIO fill:#1c2526,stroke:#f22f46,color:#fff
```

### Data Flow Summary

| Stage | Direction | Format | Sample Rate |
|-------|-----------|--------|-------------|
| Twilio → RedTape | Inbound | μ-law Base64 | 8 kHz |
| RedTape → Gemini | Outbound | Linear PCM 16-bit | 16 kHz |
| Gemini → RedTape | Inbound | JSON tokens | N/A |
| RedTape → Twilio | Outbound (on barge-in) | μ-law Base64 | 8 kHz |

---

## 2. Audio Handshaking & Transcoding

### 2.1 The Problem

- **Twilio Media Streams** deliver audio as **μ-law (G.711)** at **8 kHz**, base64-encoded
- **Gemini Multimodal Live API** expects **Linear PCM 16-bit** at **16 kHz** mono

### 2.2 Transformation Pipeline

> [!NOTE]
> `audioop` is deprecated since Python 3.11 and removed in 3.13. For production applications, use `numpy` or a specialized C-extension for transcoding to maintain latency targets.

#### Option A: Lookup-Table Transcoding (Fastest)

```python
import numpy as np

# Pre-computed μ-law to PCM16 lookup table
ULAW_TO_PCM = np.array([
    # ... (lookup table values) ...
], dtype=np.int16)

def fast_mulaw_to_pcm(mulaw_bytes: bytes) -> bytes:
    """Uses a lookup table for O(1) sample conversion."""
    ulaw_data = np.frombuffer(mulaw_bytes, dtype=np.uint8)
    pcm16_data = ULAW_TO_PCM[ulaw_data]
    return pcm16_data.tobytes()
```

#### Option B: Library-Based (Easy)

```python
import numpy as np
import scipy.signal as signal

class AudioTranscoder:
    """
    Converts Twilio μ-law 8kHz audio to Gemini-compatible PCM 16kHz.
    """
    
    INPUT_RATE = 8000
    OUTPUT_RATE = 16000
    
    def transcode_mulaw_to_pcm(self, mulaw_b64: str) -> bytes:
        import base64
        # Decode base64
        mulaw_bytes = base64.b64decode(mulaw_b64)
        
        # 1. Convert μ-law to Linear PCM (using a lookup or helper)
        # For simplicity in this spec, we use a conceptual decode
        pcm_8k = self._decode_mulaw(mulaw_bytes)
        
        # 2. Resample from 8kHz to 16kHz
        # Simple sample duplication is often enough for voice classification
        pcm_16k = np.repeat(pcm_8k, 2)
        
        return pcm_16k.tobytes()

    def _decode_mulaw(self, mulaw_bytes: bytes) -> np.ndarray:
        # Implementation of mu-law decoding to int16
        pass
```

### 2.3 Chunk Size Considerations

| Source | Typical Chunk Duration | Bytes per Chunk |
|--------|----------------------|-----------------|
| Twilio μ-law (8kHz) | 20ms | 160 bytes |
| After transcode (16kHz PCM) | 20ms | 640 bytes |

> **⚠️ Important**: Twilio's default chunk is 20ms. Gemini processes best with 100-200ms buffers for classification. Consider buffering 5-10 chunks before sending to Gemini for optimal latency vs. accuracy.

---

## 3. Gemini System Instruction (Prompt Engineering)

### 3.1 The State Machine Prompt

```python
GEMINI_SYSTEM_INSTRUCTION = """
You are RedTape, an audio classification sentinel. Your ONLY job is to analyze
incoming telephone hold audio in real-time and instantly output ONE classification
token per analysis window.

## YOUR OUTPUT TOKENS (output ONLY these, nothing else):

- `[MUSIC]` — Hold music, jingles, or instrumental audio
- `[ROBOT_VOICE]` — Automated IVR, pre-recorded messages, robotic speech patterns
- `[HUMAN_DETECTED]` — A live human representative is speaking

## CRITICAL INSTRUCTIONS:

1. **SPEED IS PARAMOUNT**: Output your classification within 100ms of receiving audio.
2. **STRICT TOKEN OUTPUT**: Do not output any conversational text, explanations, or punctuation outside the square brackets.
3. **BIAS TOWARD HUMAN_DETECTED**: If you hear any non-repetitive speech that could be a human, output [HUMAN_DETECTED]. False alarms are better than missing the representative.
4. **NO VAD RELIANCE**: Do not wait for silence to finish. Process the stream continuously.
"""
```

### 3.2 Prompt Engineering Rationale

| Design Choice | Rationale |
|--------------|-----------|
| **Explicit token format `[TOKEN]`** | Easy regex parsing, unambiguous output |
| **Bias toward false positives** | User would rather be alerted unnecessarily than miss a human |
| **500ms output cadence** | Balance between latency and classification confidence |
| **No explanations rule** | Reduces token generation time, lowers latency |
| **Transition awareness** | Real hold calls have patterns: music → robot → human |

---

## 4. Latency Defense Strategy

### 4.1 The 500ms Budget

```
Target: < 500ms from human speech onset → user notification

┌─────────────────────────────────────────────────────────────────┐
│                    500ms LATENCY BUDGET                        │
├──────────┬──────────┬──────────┬──────────┬──────────┬─────────┤
│ Network  │ Transcode│  Buffer  │  Gemini  │ Decision │ Notify  │
│  20ms    │   5ms    │  100ms   │  250ms   │   25ms   │  100ms  │
└──────────┴──────────┴──────────┴──────────┴──────────┴─────────┘
```

### 4.2 Optimization Techniques

#### A. Streaming-First Architecture

```python
import asyncio
from collections import deque


class LowLatencyBuffer:
    """
    Rolling buffer that triggers Gemini classification on voice activity.
    """
    
    def __init__(
        self,
        min_buffer_ms: int = 100,  # Minimum audio before classification
        max_buffer_ms: int = 500,  # Maximum before forced flush
        sample_rate: int = 16000
    ):
        self.min_samples = (min_buffer_ms * sample_rate) // 1000
        self.max_samples = (max_buffer_ms * sample_rate) // 1000
        self.buffer = bytearray()
        self.sample_rate = sample_rate
        self._last_classification = asyncio.get_event_loop().time()
    
    def add_chunk(self, pcm_chunk: bytes) -> bytes | None:
        """
        Add audio chunk, return buffer if ready for classification.
        """
        self.buffer.extend(pcm_chunk)
        
        current_samples = len(self.buffer) // 2  # 16-bit = 2 bytes per sample
        
        # Force flush at max buffer
        if current_samples >= self.max_samples:
            return self._flush()
        
        # Check if minimum reached + voice activity detected
        if current_samples >= self.min_samples:
            if self._detect_voice_activity(pcm_chunk):
                return self._flush()
        
        return None
    
    def _flush(self) -> bytes:
        """Return buffer and reset."""
        result = bytes(self.buffer)
        self.buffer = bytearray()
        return result
    
    def _detect_voice_activity(self, chunk: bytes) -> bool:
        """
        Simple energy-based VAD. Returns True if speech-like energy detected.
        """
        # Calculate RMS energy
        samples = [int.from_bytes(chunk[i:i+2], 'little', signed=True) 
                   for i in range(0, len(chunk), 2)]
        if not samples:
            return False
        
        rms = (sum(s**2 for s in samples) / len(samples)) ** 0.5
        return rms > 500  # Threshold tuned for typical phone audio
```

#### B. Parallel Processing Pipeline

```python
import asyncio
from typing import Callable, Awaitable


class ParallelClassificationPipeline:
    """
    Overlapping classification windows for lower perceived latency.
    """
    
    def __init__(
        self,
        classifier: Callable[[bytes], Awaitable[str]],
        overlap_ratio: float = 0.5  # 50% overlap between windows
    ):
        self.classifier = classifier
        self.overlap_ratio = overlap_ratio
        self._pending_tasks: set[asyncio.Task] = set()
        self._last_window: bytes | None = None
    
    async def process_window(self, audio_window: bytes) -> None:
        """
        Process audio window with overlap from previous window.
        """
        # Create overlapping window
        if self._last_window:
            overlap_size = int(len(self._last_window) * self.overlap_ratio)
            combined = self._last_window[-overlap_size:] + audio_window
        else:
            combined = audio_window
        
        self._last_window = audio_window
        
        # Fire classification task (don't await immediately)
        task = asyncio.create_task(self.classifier(combined))
        self._pending_tasks.add(task)
        task.add_done_callback(self._pending_tasks.discard)
    
    async def get_latest_classification(self) -> str | None:
        """
        Return the most recent completed classification.
        """
        completed = [t for t in self._pending_tasks if t.done()]
        if completed:
            return completed[-1].result()
        return None
```

#### C. Confident Early Exit

```python
class ConfidenceAccumulator:
    """
    Implements "confident early exit" — if 2 consecutive windows 
    agree on HUMAN_DETECTED, trigger immediately without waiting.
    """
    
    def __init__(self, required_confirmations: int = 2):
        self.required = required_confirmations
        self.human_streak = 0
        self.last_tokens: list[str] = []
    
    def add_classification(self, token: str) -> bool:
        """
        Returns True if human detection is confirmed.
        """
        self.last_tokens.append(token)
        
        if token == "[HUMAN_DETECTED]":
            self.human_streak += 1
            if self.human_streak >= self.required:
                return True  # CONFIRMED HUMAN!
        else:
            self.human_streak = 0
        
        return False
    
    def reset(self):
        self.human_streak = 0
        self.last_tokens = []
```

### 4.3 Latency Optimization Summary

| Technique | Latency Reduction | Implementation Complexity |
|-----------|-------------------|---------------------------|
| Voice Activity Detection | ~100ms (skip silence) | Low |
| Overlapping windows | ~50ms effective | Medium |
| Confident early exit | ~250ms (skip 2nd classification) | Low |
| WebSocket keep-alive | ~20ms (avoid coldstart) | Low |
| Regional deployment | Variable | DevOps |

---

## 5. Barge-In & User Patch Logic

### 5.1 State Machine

```mermaid
stateDiagram-v2
    [*] --> MONITORING: Call Connected
    
    MONITORING --> MONITORING: [MUSIC] / [ROBOT_VOICE]
    MONITORING --> CONFIRMING: [HUMAN_DETECTED]
    
    CONFIRMING --> PATCHING: 2nd [HUMAN_DETECTED]
    CONFIRMING --> MONITORING: [MUSIC] / [ROBOT_VOICE]
    
    PATCHING --> CONNECTED: User Answers
    PATCHING --> MONITORING: User Declines / Timeout
    
    CONNECTED --> [*]: Call Ends
    
    note right of MONITORING
      Continuous classification
      every 500ms
    end note
    
    note right of CONFIRMING
      Require 2 consecutive
      human detections
    end note
    
    note right of PATCHING
      Notify user via:
      - Push notification
      - SMS
      - Voice callback
    end note
```

### 5.2 Barge-In Implementation

```python
import asyncio
from enum import Enum, auto
from dataclasses import dataclass
from typing import Optional
import httpx


class CallState(Enum):
    MONITORING = auto()
    CONFIRMING = auto()
    PATCHING = auto()
    CONNECTED = auto()
    ENDED = auto()


@dataclass
class PatchConfig:
    user_phone: str
    notify_webhook: Optional[str] = None
    sms_enabled: bool = True
    voice_callback: bool = True
    patch_timeout_seconds: int = 30


class BargeInController:
    """
    Manages the state machine for detecting humans and patching users in.
    """
    
    def __init__(
        self,
        call_sid: str,
        patch_config: PatchConfig,
        twilio_client,  # Twilio REST client
        http_client: httpx.AsyncClient
    ):
        self.call_sid = call_sid
        self.config = patch_config
        self.twilio = twilio_client
        self.http = http_client
        
        self.state = CallState.MONITORING
        self.human_confirmations = 0
        self._patch_task: Optional[asyncio.Task] = None
    
    async def on_classification(self, token: str) -> None:
        """
        Handle incoming classification token from Gemini.
        """
        if self.state == CallState.ENDED:
            return
        
        if self.state == CallState.MONITORING:
            if token == "[HUMAN_DETECTED]":
                self.state = CallState.CONFIRMING
                self.human_confirmations = 1
            # [MUSIC] or [ROBOT_VOICE] — stay in MONITORING
        
        elif self.state == CallState.CONFIRMING:
            if token == "[HUMAN_DETECTED]":
                self.human_confirmations += 1
                if self.human_confirmations >= 2:
                    await self._initiate_patch()
            else:
                # False alarm, back to monitoring
                self.state = CallState.MONITORING
                self.human_confirmations = 0
        
        # PATCHING and CONNECTED states ignore classifications
    
    async def _initiate_patch(self) -> None:
        """
        Human confirmed! Notify user and prepare to patch them in.
        """
        self.state = CallState.PATCHING
        
        # Parallel notification
        tasks = []
        
        # 1. Webhook notification
        if self.config.notify_webhook:
            tasks.append(self._send_webhook())
        
        # 2. SMS notification
        if self.config.sms_enabled:
            tasks.append(self._send_sms())
        
        # 3. Voice callback (dial user into conference)
        if self.config.voice_callback:
            tasks.append(self._dial_user_into_call())
        
        await asyncio.gather(*tasks, return_exceptions=True)
        
        # Start timeout for user response
        self._patch_task = asyncio.create_task(self._patch_timeout())
    
    async def _send_webhook(self) -> None:
        """Send webhook notification."""
        await self.http.post(
            self.config.notify_webhook,
            json={
                "event": "human_detected",
                "call_sid": self.call_sid,
                "timestamp": asyncio.get_event_loop().time()
            }
        )
    
    async def _send_sms(self) -> None:
        """Send SMS alert to user."""
        self.twilio.messages.create(
            to=self.config.user_phone,
            from_="+1REDTAPENUMBER",  # Your Twilio number
            body="🔴 RedTape: A human answered your hold call! Tap to connect."
        )
    
    async def _dial_user_into_call(self) -> None:
        """
        Use Twilio to dial the user and patch them into the existing call.
        This creates a conference bridge.
        """
        # 1. Update the original business call to join a conference
        # We use a TwiML redirect to move the call from the Stream to a Conference
        self.twilio.calls(self.call_sid).update(
            twiml=f'''
                <Response>
                    <Dial>
                        <Conference 
                            startConferenceOnEnter="true" 
                            endConferenceOnExit="true"
                            beep="false"
                            waitUrl="http://twimlets.com/holdmusic?bucket=com.twilio.music.soft"
                        >
                            redtape_{self.call_sid}
                        </Conference>
                    </Dial>
                </Response>
            '''
        )
        
        # 2. Place outbound call to the User
        self.twilio.calls.create(
            to=self.config.user_phone,
            from_="+1REDTAPENUMBER",
            twiml=f'''
                <Response>
                    <Say>RedTape: A representative is on the line. Connecting you now.</Say>
                    <Dial>
                        <Conference
                            startConferenceOnEnter="true"
                            beep="false"
                        >
                            redtape_{self.call_sid}
                        </Conference>
                    </Dial>
                </Response>
            '''
        )
        
        self.state = CallState.CONNECTED
    
    async def _patch_timeout(self) -> None:
        """
        If user doesn't answer within timeout, return to monitoring.
        """
        await asyncio.sleep(self.config.patch_timeout_seconds)
        
        if self.state == CallState.PATCHING:
            self.state = CallState.MONITORING
            self.human_confirmations = 0
    
    def on_user_connected(self) -> None:
        """Called when user successfully joins the conference."""
        self.state = CallState.CONNECTED
        if self._patch_task:
            self._patch_task.cancel()
    
    def on_call_ended(self) -> None:
        """Called when the call terminates."""
        self.state = CallState.ENDED
```

### 5.3 Twilio TwiML for Media Streams

```xml
<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <!-- Start bidirectional media stream to RedTape backend -->
    <Connect>
        <Stream url="wss://your-server.com/ws/call/{call_sid}">
            <Parameter name="user_phone" value="+15551234567"/>
            <Parameter name="notify_webhook" value="https://your-app.com/human-detected"/>
        </Stream>
    </Connect>
</Response>
```

---

## 6. WebSocket Bridge — Complete Implementation

### 6.1 FastAPI Application

```python
"""
redtape/main.py — The WebSocket bridge between Twilio and Gemini
"""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Optional

import httpx
import websockets
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from pydantic_settings import BaseSettings


# ─────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────

class Settings(BaseSettings):
    gemini_api_key: str
    gemini_ws_url: str = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"
    twilio_account_sid: str
    twilio_auth_token: str
    log_level: str = "INFO"
    
    class Config:
        env_file = ".env"


settings = Settings()
logging.basicConfig(level=settings.log_level)
logger = logging.getLogger("redtape")


# ─────────────────────────────────────────────────────────────────
# Lifespan (connection pool)
# ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient()
    yield
    await app.state.http_client.aclose()


app = FastAPI(title="RedTape", lifespan=lifespan)


# ─────────────────────────────────────────────────────────────────
# Audio Transcoder (from Section 2)
# ─────────────────────────────────────────────────────────────────

class AudioTranscoder:
    """μ-law 8kHz ⟷ PCM 16kHz transcoding."""
    
    import audioop
    import base64
    
    INPUT_RATE = 8000
    OUTPUT_RATE = 16000
    SAMPLE_WIDTH = 2
    
    def __init__(self):
        self._resample_state = None
    
    def mulaw_to_pcm(self, mulaw_b64: str) -> bytes:
        mulaw_bytes = self.base64.b64decode(mulaw_b64)
        pcm_8k = self.audioop.ulaw2lin(mulaw_bytes, self.SAMPLE_WIDTH)
        pcm_16k, self._resample_state = self.audioop.ratecv(
            pcm_8k, self.SAMPLE_WIDTH, 1,
            self.INPUT_RATE, self.OUTPUT_RATE, self._resample_state
        )
        return pcm_16k


# ─────────────────────────────────────────────────────────────────
# Gemini WebSocket Client
# ─────────────────────────────────────────────────────────────────

SYSTEM_INSTRUCTION = """
You are RedTape, an audio classification sentinel. Your ONLY job is to analyze
incoming telephone hold audio in real-time and instantly output ONE classification
token per analysis window.

## YOUR OUTPUT TOKENS (output ONLY these, nothing else):

- `[MUSIC]` — Hold music, jingles, or instrumental audio
- `[ROBOT_VOICE]` — Automated IVR, pre-recorded messages, robotic speech patterns
- `[HUMAN_DETECTED]` — A live human representative is speaking

## CRITICAL INSTRUCTIONS:

1. SPEED IS PARAMOUNT: Output your classification within 200ms of receiving audio
2. BIAS TOWARD HUMAN_DETECTED: When uncertain between robot and human, prefer [HUMAN_DETECTED]
3. NO EXPLANATIONS: Never output anything except the three tokens above
4. CONTINUOUS MONITORING: Output a token for every 500ms audio window you receive
"""


class GeminiLiveClient:
    """
    WebSocket client for Gemini Multimodal Live API.
    """
    
    def __init__(self, api_key: str, on_token_callback):
        self.api_key = api_key
        self.on_token = on_token_callback
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self._connected = False
    
    async def connect(self) -> None:
        """Establish WebSocket connection to Gemini."""
        url = f"{settings.gemini_ws_url}?key={self.api_key}"
        
        self.ws = await websockets.connect(url)
        self._connected = True
        
        # Send setup message with system instruction
        setup_msg = {
            "setup": {
                "model": "models/gemini-2.0-flash-live",
                "generationConfig": {
                    "responseModalities": ["TEXT"],
                    "speechConfig": {
                        "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Puck"}}
                    }
                },
                "systemInstruction": {
                    "parts": [{"text": SYSTEM_INSTRUCTION}]
                }
            }
        }
        await self.ws.send(json.dumps(setup_msg))
        
        # Wait for setup confirmation
        response = await self.ws.recv()
        logger.info(f"Gemini setup response: {response}")
        
        # Start listener task
        asyncio.create_task(self._listen_for_responses())
    
    async def send_audio(self, pcm_bytes: bytes) -> None:
        """Send audio chunk to Gemini."""
        if not self._connected:
            return
        
        import base64
        audio_b64 = base64.b64encode(pcm_bytes).decode('ascii')
        
        msg = {
            "realtimeInput": {
                "mediaChunks": [{
                    "mimeType": "audio/pcm;rate=16000",
                    "data": audio_b64
                }]
            }
        }
        
        await self.ws.send(json.dumps(msg))
    
    async def _listen_for_responses(self) -> None:
        """Background task to listen for Gemini responses."""
        try:
            async for message in self.ws:
                data = json.loads(message)
                
                # Extract text output (classification token)
                if "serverContent" in data:
                    content = data["serverContent"]
                    if "modelTurn" in content:
                        for part in content["modelTurn"].get("parts", []):
                            if "text" in part:
                                token = part["text"].strip()
                                if token in ["[MUSIC]", "[ROBOT_VOICE]", "[HUMAN_DETECTED]"]:
                                    await self.on_token(token)
        except websockets.exceptions.ConnectionClosed:
            logger.warning("Gemini connection closed")
            self._connected = False
    
    async def close(self) -> None:
        """Close the WebSocket connection."""
        self._connected = False
        if self.ws:
            await self.ws.close()


# ─────────────────────────────────────────────────────────────────
# Main WebSocket Bridge
# ─────────────────────────────────────────────────────────────────

class CallSession:
    """
    Manages a single call session, bridging Twilio ⟷ Gemini.
    """
    
    def __init__(self, call_sid: str, user_phone: str, http_client: httpx.AsyncClient):
        self.call_sid = call_sid
        self.user_phone = user_phone
        self.http_client = http_client
        
        self.transcoder = AudioTranscoder()
        self.gemini: Optional[GeminiLiveClient] = None
        
        # State machine for human detection
        self.human_confirmations = 0
        self.human_detected = False
        
        # Audio buffer for batching
        self.audio_buffer = bytearray()
        self.buffer_threshold = 640 * 5  # ~100ms of 16kHz audio
    
    async def start(self) -> None:
        """Initialize Gemini connection."""
        self.gemini = GeminiLiveClient(
            api_key=settings.gemini_api_key,
            on_token_callback=self._on_token
        )
        await self.gemini.connect()
        logger.info(f"[{self.call_sid}] Session started, Gemini connected")
    
    async def process_twilio_message(self, message: dict) -> None:
        """Handle incoming Twilio WebSocket message."""
        event = message.get("event")
        
        if event == "media":
            payload = message["media"]["payload"]
            pcm_chunk = self.transcoder.mulaw_to_pcm(payload)
            
            # Buffer chunks for efficiency
            self.audio_buffer.extend(pcm_chunk)
            
            if len(self.audio_buffer) >= self.buffer_threshold:
                await self.gemini.send_audio(bytes(self.audio_buffer))
                self.audio_buffer = bytearray()
        
        elif event == "start":
            logger.info(f"[{self.call_sid}] Stream started")
        
        elif event == "stop":
            logger.info(f"[{self.call_sid}] Stream stopped")
            await self.stop()
    
    async def _on_token(self, token: str) -> None:
        """Handle classification token from Gemini."""
        logger.info(f"[{self.call_sid}] Classification: {token}")
        
        # Use a confidence accumulator or similar logic for confirmation
        if token == "[HUMAN_DETECTED]":
            self.human_confirmations += 1
            if self.human_confirmations >= 2 and not self.human_detected:
                self.human_detected = True
                await self._initiate_barge_in()
        else:
            self.human_confirmations = 0
    
    async def _initiate_barge_in(self) -> None:
        """Trigger the barge-in sequence via the controller."""
        logger.info(f"[{self.call_sid}] 🚨 HUMAN CONFIRMED! Initiating barge-in...")
        
        # In a real implementation, you would instantiate the BargeInController here
        # or have it as part of the session from the start.
        await self.barge_in_controller.on_classification("[HUMAN_DETECTED]")
    
    async def stop(self) -> None:
        """Clean up session."""
        if self.gemini:
            await self.gemini.close()


@app.websocket("/ws/call/{call_sid}")
async def twilio_websocket_handler(websocket: WebSocket, call_sid: str):
    """
    WebSocket endpoint for Twilio Media Streams.
    """
    await websocket.accept()
    logger.info(f"[{call_sid}] Twilio WebSocket connected")
    
    session: Optional[CallSession] = None
    
    try:
        async for message in websocket.iter_text():
            data = json.loads(message)
            event = data.get("event")
            
            if event == "connected":
                logger.info(f"[{call_sid}] Twilio connected event")
            
            elif event == "start":
                # Extract custom parameters
                start_data = data.get("start", {})
                custom_params = start_data.get("customParameters", {})
                user_phone = custom_params.get("user_phone", "")
                
                # Initialize session
                session = CallSession(
                    call_sid=call_sid,
                    user_phone=user_phone,
                    http_client=app.state.http_client
                )
                await session.start()
            
            elif event in ["media", "stop"] and session:
                await session.process_twilio_message(data)
    
    except WebSocketDisconnect:
        logger.info(f"[{call_sid}] WebSocket disconnected")
    
    finally:
        if session:
            await session.stop()


# ─────────────────────────────────────────────────────────────────
# Health Check
# ─────────────────────────────────────────────────────────────────

@app.get("/health")
async def health_check():
    return {"status": "ok", "service": "redtape"}


# ─────────────────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

---

## 7. Environment & Dependencies

### 7.1 Requirements

```txt
# requirements.txt
fastapi>=0.110.0
uvicorn[standard]>=0.27.0
websockets>=12.0
httpx>=0.27.0
pydantic>=2.5.0
pydantic-settings>=2.1.0
twilio>=9.0.0
python-dotenv>=1.0.0
```

### 7.2 Environment Variables

```bash
# .env
GEMINI_API_KEY=your_gemini_api_key
TWILIO_ACCOUNT_SID=your_twilio_sid
TWILIO_AUTH_TOKEN=your_twilio_token
LOG_LEVEL=INFO
```

---

## 8. Testing & Validation

### 8.1 Unit Test: Audio Transcoding

```python
# tests/test_transcoder.py
import base64
import audioop
from redtape.main import AudioTranscoder


def test_mulaw_to_pcm_basic():
    """Verify μ-law to PCM conversion produces correct output format."""
    transcoder = AudioTranscoder()
    
    # Create 20ms of silence in μ-law (160 bytes @ 8kHz)
    silence_mulaw = bytes([0xFF] * 160)  # μ-law silence
    silence_b64 = base64.b64encode(silence_mulaw).decode()
    
    pcm_out = transcoder.mulaw_to_pcm(silence_b64)
    
    # 20ms @ 16kHz, 16-bit = 640 bytes
    assert len(pcm_out) == 640
    
    # Verify it's valid 16-bit PCM (values should be near zero for silence)
    samples = [int.from_bytes(pcm_out[i:i+2], 'little', signed=True) 
               for i in range(0, len(pcm_out), 2)]
    avg_amplitude = sum(abs(s) for s in samples) / len(samples)
    assert avg_amplitude < 100  # Near silence
```

### 8.2 Integration Test: End-to-End Flow

```python
# tests/test_integration.py
import asyncio
import pytest
from fastapi.testclient import TestClient
from redtape.main import app


@pytest.mark.asyncio
async def test_websocket_accepts_twilio_format():
    """Verify WebSocket accepts Twilio message format."""
    with TestClient(app) as client:
        with client.websocket_connect("/ws/call/TEST123") as ws:
            # Send Twilio 'connected' event
            ws.send_json({"event": "connected", "protocol": "Call"})
            
            # Send 'start' event
            ws.send_json({
                "event": "start",
                "start": {
                    "streamSid": "STREAM123",
                    "customParameters": {"user_phone": "+15551234567"}
                }
            })
            
            # Connection should remain open
            # (Real test would verify Gemini connection was established)
```

---

## 9. Deployment Considerations

### 9.1 Infrastructure Requirements

| Component | Recommendation |
|-----------|---------------|
| **Compute** | Single container/VM with 2+ vCPU |
| **Memory** | 2GB+ (audio buffering) |
| **Region** | Deploy near both Twilio and Gemini endpoints (us-central1) |
| **Scaling** | Horizontal with sticky sessions (WebSocket) |

### 9.2 Monitoring Metrics

```python
# Prometheus-style metrics to track
{
    "redtape_calls_active": 5,
    "redtape_classifications_total": {"music": 1000, "robot": 500, "human": 50},
    "redtape_latency_classification_ms": {"p50": 180, "p95": 350, "p99": 480},
    "redtape_human_detection_true_positive_rate": 0.95,
    "redtape_gemini_errors_total": 2
}
```

---

## 10. Risk Mitigation

| Risk | Mitigation |
|------|------------|
| **Gemini rate limits** | Implement exponential backoff; batch audio chunks |
| **False positives** | Require 2 consecutive HUMAN tokens before alerting |
| **Twilio disconnects** | Implement reconnection logic with state recovery |
| **User misses notification** | Multi-channel alerts (push + SMS + voice callback) |
| **Hold music falsely detected as human** | Tune prompt with examples of common hold music |

---

## Appendix A: Quick Reference

### Token Parsing Regex

```python
import re

CLASSIFICATION_PATTERN = re.compile(r"\[(MUSIC|ROBOT_VOICE|HUMAN_DETECTED)\]")

def parse_token(gemini_output: str) -> str | None:
    match = CLASSIFICATION_PATTERN.search(gemini_output)
    return f"[{match.group(1)}]" if match else None
```

### Latency Budget Checklist

- [ ] WebSocket connection pooling enabled
- [ ] Gemini session pre-warmed (keepalive pings)
- [ ] VAD filtering silences
- [ ] Audio buffer ≤ 100ms
- [ ] Regional deployment verified
- [ ] HTTP/3 for notifications (if supported)

---

*Document Version: 1.0.0*  
*Last Updated: 2026-01-15*
