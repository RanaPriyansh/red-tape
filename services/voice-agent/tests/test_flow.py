"""
Integration tests for RedTape flow.

Tests the full pipeline with mocked Gemini WebSocket:
1. Audio flows in from Twilio mock
2. Transcoded and sent to Gemini mock
3. Gemini mock sends classification tokens
4. State machine transitions correctly
5. Barge-in triggers on 2 consecutive [HUMAN_DETECTED]
"""

import asyncio
import base64
import json
from typing import List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from redtape.transcoder import AudioTranscoder
from redtape.gemini_client import GeminiLiveClient, ClassificationToken, parse_classification_token
from redtape.session import CallSession, SessionConfig, CallState


class TestTokenParsing:
    """Tests for the token parsing utility."""
    
    def test_parse_human_detected(self):
        """Parse [HUMAN_DETECTED] token."""
        result = parse_classification_token("[HUMAN_DETECTED]")
        assert result == ClassificationToken.HUMAN_DETECTED
    
    def test_parse_music(self):
        """Parse [MUSIC] token."""
        result = parse_classification_token("[MUSIC]")
        assert result == ClassificationToken.MUSIC
    
    def test_parse_robot_voice(self):
        """Parse [ROBOT_VOICE] token."""
        result = parse_classification_token("[ROBOT_VOICE]")
        assert result == ClassificationToken.ROBOT_VOICE
    
    def test_parse_with_surrounding_text(self):
        """Parse token from text with noise."""
        result = parse_classification_token("I detect [HUMAN_DETECTED] in the audio")
        assert result == ClassificationToken.HUMAN_DETECTED
    
    def test_parse_no_token(self):
        """Return None when no token found."""
        result = parse_classification_token("No tokens here")
        assert result is None
    
    def test_parse_invalid_token(self):
        """Return None for invalid token format."""
        result = parse_classification_token("[INVALID]")
        assert result is None


class TestCallStateTransitions:
    """Tests for the CallSession state machine."""
    
    @pytest.fixture
    def mock_gemini(self):
        """Create a mock GeminiLiveClient."""
        with patch.object(GeminiLiveClient, 'connect', new_callable=AsyncMock) as mock_connect:
            with patch.object(GeminiLiveClient, 'send_audio', new_callable=AsyncMock) as mock_send:
                with patch.object(GeminiLiveClient, 'close', new_callable=AsyncMock) as mock_close:
                    yield {
                        'connect': mock_connect,
                        'send_audio': mock_send,
                        'close': mock_close,
                    }
    
    @pytest.fixture
    def session_config(self):
        """Create a test session config."""
        return SessionConfig(
            call_sid="TEST123",
            stream_sid="STREAM456",
            user_phone="+15551234567",
            buffer_threshold_ms=100,
            human_confirmations_required=2,
        )
    
    @pytest.mark.asyncio
    async def test_initial_state_is_monitoring(self, session_config, mock_gemini):
        """Session starts in MONITORING state."""
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
        )
        
        assert session.state == CallState.MONITORING
    
    @pytest.mark.asyncio
    async def test_single_human_detected_moves_to_confirming(self, session_config, mock_gemini):
        """One [HUMAN_DETECTED] moves from MONITORING to CONFIRMING."""
        state_changes: List[tuple] = []
        
        async def on_state_change(old: CallState, new: CallState):
            state_changes.append((old, new))
        
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
            on_state_change=on_state_change,
        )
        
        # Manually trigger classification
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        
        assert session.state == CallState.CONFIRMING
        assert len(state_changes) == 1
        assert state_changes[0] == (CallState.MONITORING, CallState.CONFIRMING)
    
    @pytest.mark.asyncio
    async def test_two_consecutive_human_detected_triggers_barge_in(self, session_config, mock_gemini):
        """Two consecutive [HUMAN_DETECTED] triggers BARGE_IN."""
        barge_in_triggered = asyncio.Event()
        
        async def on_barge_in(sess: CallSession):
            barge_in_triggered.set()
        
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
            on_barge_in=on_barge_in,
        )
        
        # First detection
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        assert session.state == CallState.CONFIRMING
        assert not barge_in_triggered.is_set()
        
        # Second detection - should trigger barge-in
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        assert session.state == CallState.BARGE_IN
        assert barge_in_triggered.is_set()
    
    @pytest.mark.asyncio
    async def test_non_human_token_resets_to_monitoring(self, session_config, mock_gemini):
        """Non-human token after CONFIRMING resets to MONITORING."""
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
        )
        
        # Move to CONFIRMING
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        assert session.state == CallState.CONFIRMING
        
        # Non-human token resets
        await session._on_classification(ClassificationToken.MUSIC)
        assert session.state == CallState.MONITORING
        
        # Streak should be reset
        assert session._human_streak == 0
    
    @pytest.mark.asyncio
    async def test_robot_voice_also_resets(self, session_config, mock_gemini):
        """[ROBOT_VOICE] also resets from CONFIRMING to MONITORING."""
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
        )
        
        # Move to CONFIRMING
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        assert session.state == CallState.CONFIRMING
        
        # Robot voice resets
        await session._on_classification(ClassificationToken.ROBOT_VOICE)
        assert session.state == CallState.MONITORING
    
    @pytest.mark.asyncio
    async def test_three_confirmations_required_config(self, mock_gemini):
        """Test with custom confirmation requirement."""
        config = SessionConfig(
            call_sid="TEST123",
            human_confirmations_required=3,  # Need 3 consecutive
        )
        
        barge_in_triggered = asyncio.Event()
        
        async def on_barge_in(sess):
            barge_in_triggered.set()
        
        session = CallSession(
            config=config,
            gemini_api_key="test_key",
            on_barge_in=on_barge_in,
        )
        
        # First detection
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        assert not barge_in_triggered.is_set()
        
        # Second detection
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        assert not barge_in_triggered.is_set()
        
        # Third detection - now should trigger
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        assert barge_in_triggered.is_set()
        assert session.state == CallState.BARGE_IN


class TestAudioFlowIntegration:
    """Tests for the audio transcoding pipeline."""
    
    @pytest.fixture
    def session_config(self):
        return SessionConfig(
            call_sid="TEST123",
            buffer_threshold_ms=20,  # Small buffer for quick testing
        )
    
    @pytest.mark.asyncio
    async def test_twilio_audio_gets_transcoded(self, session_config):
        """Verify audio from Twilio gets transcoded correctly."""
        with patch.object(GeminiLiveClient, 'connect', new_callable=AsyncMock):
            with patch.object(GeminiLiveClient, 'send_audio', new_callable=AsyncMock) as mock_send:
                with patch.object(GeminiLiveClient, 'close', new_callable=AsyncMock):
                    session = CallSession(
                        config=session_config,
                        gemini_api_key="test_key",
                    )
                    
                    # Simulate Gemini being connected
                    session.gemini = MagicMock()
                    session.gemini.send_audio = AsyncMock()
                    session.gemini.is_connected = True
                    session._running = True
                    
                    # Create fake Twilio audio (20ms @ 8kHz = 160 bytes μ-law)
                    mulaw_bytes = bytes([0xFF] * 160)  # Silence
                    mulaw_b64 = base64.b64encode(mulaw_bytes).decode('ascii')
                    
                    # Process multiple chunks to fill buffer
                    # 20ms config means ~640 bytes buffer (20ms @ 16kHz, 16-bit)
                    for _ in range(3):
                        await session.process_twilio_audio(mulaw_b64)
                    
                    # Verify audio was sent to Gemini
                    assert session.gemini.send_audio.called
                    
                    # Verify the sent data is the right format (PCM 16kHz)
                    call_args = session.gemini.send_audio.call_args
                    sent_audio = call_args[0][0]  # First positional arg
                    
                    # Should be bytes
                    assert isinstance(sent_audio, bytes)
                    
                    # Should be multiple of 2 (16-bit samples)
                    assert len(sent_audio) % 2 == 0


class TestMetricsTracking:
    """Tests for session metrics."""
    
    @pytest.fixture
    def session_config(self):
        return SessionConfig(call_sid="TEST123")
    
    @pytest.mark.asyncio
    async def test_classification_metrics_tracked(self, session_config):
        """Verify classification counts are tracked."""
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
        )
        
        # Send various classifications
        await session._on_classification(ClassificationToken.MUSIC)
        await session._on_classification(ClassificationToken.MUSIC)
        await session._on_classification(ClassificationToken.ROBOT_VOICE)
        await session._on_classification(ClassificationToken.HUMAN_DETECTED)
        
        assert session.metrics.classifications["MUSIC"] == 2
        assert session.metrics.classifications["ROBOT_VOICE"] == 1
        assert session.metrics.classifications["HUMAN_DETECTED"] == 1
    
    @pytest.mark.asyncio
    async def test_chunk_counting(self, session_config):
        """Verify chunk counts are tracked."""
        with patch.object(GeminiLiveClient, 'connect', new_callable=AsyncMock):
            with patch.object(GeminiLiveClient, 'send_audio', new_callable=AsyncMock):
                with patch.object(GeminiLiveClient, 'close', new_callable=AsyncMock):
                    session = CallSession(
                        config=session_config,
                        gemini_api_key="test_key",
                    )
                    
                    session.gemini = MagicMock()
                    session.gemini.send_audio = AsyncMock()
                    session.gemini.is_connected = True
                    session._running = True
                    
                    # Create audio chunks
                    mulaw_b64 = base64.b64encode(bytes([0xFF] * 160)).decode('ascii')
                    
                    for _ in range(5):
                        await session.process_twilio_audio(mulaw_b64)
                    
                    assert session.metrics.chunks_received == 5


class TestSessionCleanup:
    """Tests for session lifecycle and cleanup."""
    
    @pytest.fixture
    def session_config(self):
        return SessionConfig(call_sid="TEST123")
    
    @pytest.mark.asyncio
    async def test_stop_sets_ended_state(self, session_config):
        """Stopping session sets ENDED state."""
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
        )
        
        session._running = True
        session.gemini = MagicMock()
        session.gemini.close = AsyncMock()
        
        await session.stop()
        
        assert session.state == CallState.ENDED
        assert not session._running
    
    @pytest.mark.asyncio
    async def test_stop_closes_gemini(self, session_config):
        """Stopping session closes Gemini connection."""
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
        )
        
        session._running = True
        mock_gemini = MagicMock()
        mock_gemini.close = AsyncMock()
        session.gemini = mock_gemini
        
        await session.stop()
        
        # Verify close was called (gemini is set to None after close)
        mock_gemini.close.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_stop_clears_buffer(self, session_config):
        """Stopping session clears audio buffer."""
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
        )
        
        session._running = True
        session._audio_buffer.extend(b"some audio data")
        session.gemini = MagicMock()
        session.gemini.close = AsyncMock()
        
        await session.stop()
        
        assert len(session._audio_buffer) == 0
    
    @pytest.mark.asyncio
    async def test_process_audio_ignored_after_stop(self, session_config):
        """Audio processing is ignored after stop."""
        session = CallSession(
            config=session_config,
            gemini_api_key="test_key",
        )
        
        session._running = False  # Stopped
        
        initial_count = session.metrics.chunks_received
        mulaw_b64 = base64.b64encode(bytes([0xFF] * 160)).decode('ascii')
        
        await session.process_twilio_audio(mulaw_b64)
        
        # Should not have processed
        assert session.metrics.chunks_received == initial_count
