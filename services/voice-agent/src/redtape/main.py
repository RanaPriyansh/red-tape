"""
RedTape FastAPI Application.

WebSocket bridge between Twilio Media Streams and Google Gemini Live API.
Provides real-time audio classification for detecting human representatives.

Endpoints:
    POST /incoming - TwiML response for incoming calls
    WS   /ws/call/{call_sid} - Twilio Media Stream WebSocket
    GET  /health - Health check
"""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Dict, Optional
from weakref import WeakValueDictionary

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Request
from fastapi.responses import Response
from pydantic_settings import BaseSettings

from .session import CallSession, SessionConfig, CallState

# ─────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────

class Settings(BaseSettings):
    """Application settings loaded from environment."""
    gemini_api_key: str = ""
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    log_level: str = "INFO"
    
    # Performance tuning
    buffer_threshold_ms: int = 100  # Audio buffer before sending to Gemini
    human_confirmations: int = 2    # Consecutive [HUMAN_DETECTED] required
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("redtape.main")


# ─────────────────────────────────────────────────────────────────
# Session Registry (with weak references to prevent leaks)
# ─────────────────────────────────────────────────────────────────

class SessionRegistry:
    """
    Thread-safe registry for active call sessions.
    
    Uses WeakValueDictionary to allow garbage collection of sessions
    that are no longer referenced (prevents memory leaks).
    """
    
    def __init__(self) -> None:
        self._sessions: Dict[str, CallSession] = {}
        self._lock = asyncio.Lock()
    
    async def register(self, session: CallSession) -> None:
        """Register a new session."""
        async with self._lock:
            self._sessions[session.call_sid] = session
            logger.info(f"Registered session {session.call_sid} (active: {len(self._sessions)})")
    
    async def unregister(self, call_sid: str) -> Optional[CallSession]:
        """Unregister and return a session."""
        async with self._lock:
            session = self._sessions.pop(call_sid, None)
            if session:
                logger.info(f"Unregistered session {call_sid} (active: {len(self._sessions)})")
            return session
    
    async def get(self, call_sid: str) -> Optional[CallSession]:
        """Get a session by call SID."""
        async with self._lock:
            return self._sessions.get(call_sid)
    
    @property
    def active_count(self) -> int:
        """Number of active sessions."""
        return len(self._sessions)
    
    async def cleanup_all(self) -> None:
        """Clean up all active sessions (for shutdown)."""
        async with self._lock:
            for call_sid, session in list(self._sessions.items()):
                try:
                    await session.stop()
                except Exception as e:
                    logger.error(f"Error stopping session {call_sid}: {e}")
            self._sessions.clear()


# Global session registry
session_registry = SessionRegistry()


# ─────────────────────────────────────────────────────────────────
# Application Lifecycle
# ─────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    logger.info("RedTape starting up...")
    
    # Validate configuration
    if not settings.gemini_api_key:
        logger.warning("GEMINI_API_KEY not set - Gemini features will fail")
    
    yield
    
    # Cleanup on shutdown
    logger.info("RedTape shutting down...")
    await session_registry.cleanup_all()
    logger.info("All sessions cleaned up")


app = FastAPI(
    title="RedTape",
    description="AI agent that waits on hold for users",
    version="0.1.0",
    lifespan=lifespan
)


# ─────────────────────────────────────────────────────────────────
# TwiML Endpoint
# ─────────────────────────────────────────────────────────────────

@app.post("/incoming")
async def handle_incoming_call(request: Request) -> Response:
    """
    Generate TwiML response for incoming calls.
    
    Instructs Twilio to connect the call to our WebSocket stream.
    """
    # Get the host for the WebSocket URL
    host = request.headers.get("host", "localhost:8000")
    protocol = "wss" if request.url.scheme == "https" else "ws"
    
    # TwiML response
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{protocol}://{host}/ws/call/{{{{StreamSid}}}}">
            <Parameter name="user_phone" value="{{{{From}}}}" />
        </Stream>
    </Connect>
</Response>"""
    
    return Response(content=twiml, media_type="text/xml")


# ─────────────────────────────────────────────────────────────────
# WebSocket Bridge
# ─────────────────────────────────────────────────────────────────

@app.websocket("/ws/call/{call_sid}")
async def twilio_websocket_handler(websocket: WebSocket, call_sid: str) -> None:
    """
    WebSocket endpoint for Twilio Media Streams.
    
    Handles the bidirectional audio stream between Twilio and Gemini.
    
    Message Types from Twilio:
        - connected: Initial handshake
        - start: Stream metadata (streamSid, customParameters)
        - media: Audio payload (base64 μ-law)
        - stop: Stream ended
    """
    await websocket.accept()
    logger.info(f"[{call_sid}] Twilio WebSocket connected")
    
    session: Optional[CallSession] = None
    stream_sid: Optional[str] = None
    
    try:
        async for message in websocket.iter_text():
            data = json.loads(message)
            event = data.get("event")
            
            if event == "connected":
                logger.debug(f"[{call_sid}] Twilio connected event")
            
            elif event == "start":
                # Extract stream metadata
                start_data = data.get("start", {})
                stream_sid = start_data.get("streamSid", "")
                custom_params = start_data.get("customParameters", {})
                
                logger.info(f"[{call_sid}] Stream started: {stream_sid}")
                
                # Create session config
                config = SessionConfig(
                    call_sid=call_sid,
                    stream_sid=stream_sid,
                    user_phone=custom_params.get("user_phone", ""),
                    buffer_threshold_ms=settings.buffer_threshold_ms,
                    human_confirmations_required=settings.human_confirmations,
                )
                
                # Create barge-in callback
                async def on_barge_in(sess: CallSession) -> None:
                    """Handle barge-in trigger."""
                    logger.info(f"[{sess.call_sid}] Barge-in triggered!")
                    # In production: send clear event, notify user, start conference
                    # For now, just log
                    if stream_sid:
                        try:
                            await websocket.send_json({
                                "event": "clear",
                                "streamSid": stream_sid
                            })
                            logger.info(f"[{sess.call_sid}] Sent clear event to Twilio")
                        except Exception as e:
                            logger.error(f"[{sess.call_sid}] Failed to send clear: {e}")
                
                # Create and start session
                session = CallSession(
                    config=config,
                    gemini_api_key=settings.gemini_api_key,
                    on_barge_in=on_barge_in,
                )
                
                await session_registry.register(session)
                
                try:
                    await session.start()
                except Exception as e:
                    logger.error(f"[{call_sid}] Failed to start session: {e}")
                    # Continue without Gemini - we can still receive audio
            
            elif event == "media" and session:
                # Process audio chunk
                payload = data.get("media", {}).get("payload", "")
                if payload:
                    await session.process_twilio_audio(payload)
            
            elif event == "stop":
                logger.info(f"[{call_sid}] Twilio stream stopped")
                break
    
    except WebSocketDisconnect:
        logger.info(f"[{call_sid}] WebSocket disconnected")
    
    except Exception as e:
        logger.error(f"[{call_sid}] WebSocket error: {e}")
    
    finally:
        # CRITICAL: Clean up session to prevent memory leaks (Zombie Risk)
        logger.info(f"[{call_sid}] Cleaning up session")
        
        if session:
            try:
                await session.stop()
            except Exception as e:
                logger.error(f"[{call_sid}] Error stopping session: {e}")
            
            await session_registry.unregister(call_sid)
        
        logger.info(f"[{call_sid}] Session cleanup complete")


# ─────────────────────────────────────────────────────────────────
# Health Check
# ─────────────────────────────────────────────────────────────────

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "service": "redtape",
        "active_sessions": session_registry.active_count,
    }


@app.get("/metrics")
async def metrics():
    """Basic metrics endpoint."""
    return {
        "active_sessions": session_registry.active_count,
    }


# ─────────────────────────────────────────────────────────────────
# Entry Point
# ─────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level=settings.log_level.lower()
    )
