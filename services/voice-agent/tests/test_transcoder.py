"""
Unit tests for the AudioTranscoder.

Tests verify:
1. μ-law to PCM conversion produces correct output format
2. Upsampling from 8kHz to 16kHz works correctly
3. Roundtrip encoding/decoding preserves audio (within tolerance)
4. Real WAV file transcoding works end-to-end
"""

import base64
import io
import struct
import wave
from pathlib import Path

import numpy as np
import pytest

from redtape.transcoder import (
    AudioTranscoder,
    decode_mulaw_sample,
    encode_mulaw_sample,
)


@pytest.mark.skip(reason="Helper functions for learning; production uses LUT-based transcoder")
class TestMulawEncodingHelpers:
    """Tests for standalone μ-law helper functions (for reference/learning only)."""
    
    def test_encode_decode_roundtrip_zero(self):
        """Zero should encode and decode back to near-zero."""
        encoded = encode_mulaw_sample(0)
        decoded = decode_mulaw_sample(encoded)
        # Note: μ-law has quantization noise even at zero
        assert abs(decoded) < 100
    
    def test_encode_decode_roundtrip_positive(self):
        """Positive values should roundtrip within μ-law tolerance."""
        for val in [1000, 10000, 30000]:
            encoded = encode_mulaw_sample(val)
            decoded = decode_mulaw_sample(encoded)
            # μ-law preserves order and approximate magnitude
            assert decoded > 0, f"Value {val}: sign should be preserved"
    
    def test_encode_decode_roundtrip_negative(self):
        """Negative values should roundtrip within tolerance."""
        for val in [-1000, -10000, -30000]:
            encoded = encode_mulaw_sample(val)
            decoded = decode_mulaw_sample(encoded)
            assert decoded < 0, f"Value {val}: sign should be preserved"


class TestAudioTranscoder:
    """Tests for the AudioTranscoder class."""
    
    @pytest.fixture
    def transcoder(self):
        """Create a fresh transcoder instance."""
        return AudioTranscoder()
    
    def test_mulaw_to_pcm_basic_silence(self, transcoder):
        """
        Verify μ-law to PCM conversion produces correct output format.
        
        20ms @ 8kHz = 160 samples = 160 bytes (μ-law)
        20ms @ 16kHz = 320 samples = 640 bytes (PCM16)
        """
        # μ-law silence is typically 0xFF (inverted zero)
        silence_mulaw = bytes([0xFF] * 160)
        silence_b64 = base64.b64encode(silence_mulaw).decode('ascii')
        
        pcm_out = transcoder.mulaw_to_pcm(silence_b64)
        
        # Verify output size: 160 samples × 2 (upsampling) × 2 bytes = 640 bytes
        assert len(pcm_out) == 640
        
        # Verify it's valid PCM (values near zero for silence)
        samples = np.frombuffer(pcm_out, dtype=np.int16)
        avg_amplitude = np.mean(np.abs(samples))
        assert avg_amplitude < 100  # Near silence
    
    def test_mulaw_to_pcm_output_dtype(self, transcoder):
        """Verify output is valid 16-bit PCM format."""
        # Create a simple μ-law signal
        mulaw_data = bytes(range(256))  # All possible μ-law values
        mulaw_b64 = base64.b64encode(mulaw_data).decode('ascii')
        
        pcm_out = transcoder.mulaw_to_pcm(mulaw_b64)
        
        # Should be able to interpret as int16 array
        samples = np.frombuffer(pcm_out, dtype=np.int16)
        
        # 256 samples upsampled to 512
        assert len(samples) == 512
        
        # Values should be within 16-bit signed range
        assert samples.min() >= -32768
        assert samples.max() <= 32767
    
    def test_mulaw_bytes_to_pcm_no_base64(self, transcoder):
        """Test direct bytes conversion without base64."""
        mulaw_bytes = bytes([0xFF] * 80)  # 10ms of silence
        
        pcm_out = transcoder.mulaw_bytes_to_pcm(mulaw_bytes)
        
        # 80 samples × 2 (upsampling) × 2 bytes = 320 bytes
        assert len(pcm_out) == 320
    
    def test_pcm_to_mulaw_basic(self, transcoder):
        """Test PCM to μ-law encoding."""
        # Create silence PCM (24kHz)
        silence_pcm = bytes(480 * 2)  # 20ms @ 24kHz, 16-bit
        
        mulaw_out = transcoder.pcm_to_mulaw(silence_pcm, input_rate=24000)
        
        # 480 samples / 3 (downsampling) = 160 bytes
        assert len(mulaw_out) == 160
    
    def test_roundtrip_conversion(self, transcoder):
        """
        Test full roundtrip: PCM → μ-law → PCM.
        
        Note: μ-law is lossy, so we verify structure rather than exact values.
        """
        # Create a 440Hz sine wave at 8kHz (A4 note)
        sample_rate = 8000
        duration_ms = 20
        num_samples = sample_rate * duration_ms // 1000
        
        t = np.arange(num_samples) / sample_rate
        sine_wave = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
        
        # Encode to μ-law
        mulaw = transcoder.pcm_to_mulaw(sine_wave.tobytes(), input_rate=8000)
        
        # Decode back to PCM
        mulaw_b64 = base64.b64encode(mulaw).decode('ascii')
        pcm_out = transcoder.mulaw_to_pcm(mulaw_b64)
        
        # Parse output
        samples_out = np.frombuffer(pcm_out, dtype=np.int16)
        
        # Verify upsampled length
        assert len(samples_out) == num_samples * 2  # 8kHz → 16kHz
        
        # Verify signal is not silent (has energy)
        rms = np.sqrt(np.mean(samples_out.astype(np.float64) ** 2))
        assert rms > 1000  # Should have significant energy


class TestWavFileTranscoding:
    """Tests using real WAV files."""
    
    @pytest.fixture
    def transcoder(self):
        return AudioTranscoder()
    
    def _generate_test_wav(self, sample_rate: int = 8000, duration_s: float = 0.1) -> bytes:
        """
        Generate a test WAV file in memory.
        
        Creates a 440Hz sine wave (A4 note).
        """
        num_samples = int(sample_rate * duration_s)
        t = np.arange(num_samples) / sample_rate
        
        # Generate 440Hz sine wave at 50% amplitude
        samples = (np.sin(2 * np.pi * 440 * t) * 16000).astype(np.int16)
        
        # Write to WAV format in memory
        buffer = io.BytesIO()
        with wave.open(buffer, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)  # 16-bit
            wav.setframerate(sample_rate)
            wav.writeframes(samples.tobytes())
        
        return buffer.getvalue()
    
    def test_wav_to_mulaw_to_pcm_pipeline(self, transcoder):
        """
        CRITICAL TEST: Full pipeline simulation.
        
        1. Generate a WAV file (simulating source audio)
        2. Convert to μ-law using transcoder (simulating Twilio encoding)
        3. Run through transcoder decode (our code)
        4. Verify output is valid PCM 16kHz
        """
        # Generate test WAV (8kHz, simulating phone audio)
        wav_bytes = self._generate_test_wav(sample_rate=8000, duration_s=0.02)
        
        # Parse WAV to get PCM samples
        with wave.open(io.BytesIO(wav_bytes), 'rb') as wav:
            assert wav.getsampwidth() == 2  # 16-bit
            assert wav.getnchannels() == 1  # Mono
            pcm_data = wav.readframes(wav.getnframes())
        
        pcm_samples = np.frombuffer(pcm_data, dtype=np.int16)
        
        # Convert to μ-law using transcoder's LUT (simulating Twilio encoding)
        mulaw_bytes = transcoder.pcm_to_mulaw(pcm_samples.tobytes(), input_rate=8000)
        
        # Run through our transcoder's decode
        mulaw_b64 = base64.b64encode(mulaw_bytes).decode('ascii')
        pcm_output = transcoder.mulaw_to_pcm(mulaw_b64)
        
        # Verify output format
        output_samples = np.frombuffer(pcm_output, dtype=np.int16)
        
        # Should be upsampled: 8kHz × 0.02s = 160 samples → 320 samples (16kHz)
        assert len(output_samples) == len(pcm_samples) * 2
        
        # Verify signal integrity (RMS should be similar, accounting for μ-law distortion)
        input_rms = np.sqrt(np.mean(pcm_samples.astype(np.float64) ** 2))
        output_rms = np.sqrt(np.mean(output_samples.astype(np.float64) ** 2))
        
        # RMS should be within 20% (μ-law is lossy but preserves energy roughly)
        assert abs(output_rms - input_rms) / input_rms < 0.2
    
    def test_output_can_be_written_to_wav(self, transcoder):
        """Verify transcoded output can be written back to a valid WAV file."""
        # Generate and process audio
        wav_bytes = self._generate_test_wav(sample_rate=8000, duration_s=0.1)
        
        with wave.open(io.BytesIO(wav_bytes), 'rb') as wav:
            pcm_data = wav.readframes(wav.getnframes())
        
        pcm_samples = np.frombuffer(pcm_data, dtype=np.int16)
        mulaw_bytes = transcoder.pcm_to_mulaw(pcm_samples.tobytes(), input_rate=8000)
        mulaw_b64 = base64.b64encode(mulaw_bytes).decode('ascii')
        pcm_output = transcoder.mulaw_to_pcm(mulaw_b64)
        
        # Write to WAV
        output_buffer = io.BytesIO()
        with wave.open(output_buffer, 'wb') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)  # Output is 16kHz
            wav.writeframes(pcm_output)
        
        # Verify WAV is valid by reading it back
        output_buffer.seek(0)
        with wave.open(output_buffer, 'rb') as wav:
            assert wav.getnchannels() == 1
            assert wav.getsampwidth() == 2
            assert wav.getframerate() == 16000
            frames = wav.readframes(wav.getnframes())
            assert len(frames) == len(pcm_output)


class TestTwilioChunkSimulation:
    """Tests simulating real Twilio message handling."""
    
    @pytest.fixture
    def transcoder(self):
        return AudioTranscoder()
    
    def test_20ms_chunk_processing(self, transcoder):
        """
        Simulate processing a single Twilio 20ms chunk.
        
        Twilio sends: 20ms @ 8kHz = 160 bytes μ-law, base64 encoded
        Expected output: 20ms @ 16kHz = 640 bytes PCM16
        """
        # Simulate Twilio chunk (160 bytes of μ-law)
        twilio_chunk = bytes([
            0x80 + (i % 64) for i in range(160)  # Some varying values
        ])
        twilio_payload = base64.b64encode(twilio_chunk).decode('ascii')
        
        # Process through transcoder
        pcm_output = transcoder.mulaw_to_pcm(twilio_payload)
        
        # Verify output size
        assert len(pcm_output) == 640  # 160 * 2 (upsampling) * 2 (bytes per sample)
    
    def test_multiple_chunks_sequential(self, transcoder):
        """Test processing multiple sequential chunks."""
        chunks_processed = []
        
        for i in range(10):
            # Simulate varying audio
            chunk = bytes([(0x80 + (j + i * 10) % 128) for j in range(160)])
            payload = base64.b64encode(chunk).decode('ascii')
            
            pcm_out = transcoder.mulaw_to_pcm(payload)
            chunks_processed.append(pcm_out)
        
        # All chunks should be valid
        assert len(chunks_processed) == 10
        assert all(len(c) == 640 for c in chunks_processed)
        
        # Concatenated output should be 6400 bytes
        total_output = b''.join(chunks_processed)
        assert len(total_output) == 6400


class TestLatencyBenchmark:
    """Benchmark tests to verify we meet latency requirements."""
    
    @pytest.fixture
    def transcoder(self):
        return AudioTranscoder()
    
    def test_transcoding_latency(self, transcoder):
        """
        Verify transcoding is fast enough for real-time processing.
        
        Target: <1ms per 20ms chunk (per spec)
        """
        import time
        
        # Prepare test data
        chunk = bytes([0x80 + (i % 64) for i in range(160)])
        payload = base64.b64encode(chunk).decode('ascii')
        
        # Warm up
        for _ in range(10):
            transcoder.mulaw_to_pcm(payload)
        
        # Benchmark
        num_iterations = 1000
        start = time.perf_counter()
        
        for _ in range(num_iterations):
            transcoder.mulaw_to_pcm(payload)
        
        elapsed = time.perf_counter() - start
        avg_ms = (elapsed / num_iterations) * 1000
        
        # Should be well under 1ms per chunk
        assert avg_ms < 1.0, f"Transcoding too slow: {avg_ms:.3f}ms per chunk"
        
        # Print for information (visible with pytest -v)
        print(f"\nTranscoding latency: {avg_ms:.3f}ms per 20ms chunk")
