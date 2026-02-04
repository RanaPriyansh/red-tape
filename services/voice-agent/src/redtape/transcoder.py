"""
Audio Transcoder for RedTape.

Handles bidirectional audio conversion between:
- Twilio Media Streams: G.711 μ-law @ 8kHz, base64-encoded
- Google Gemini Live API: Linear PCM 16-bit @ 16kHz

Uses pre-computed Lookup Tables (LUTs) for O(1) per-sample conversion,
replacing the deprecated audioop module (removed in Python 3.13).
"""

import base64
from typing import Final

import numpy as np
from numpy.typing import NDArray


class AudioTranscoder:
    """
    Converts Twilio μ-law 8kHz audio to Gemini-compatible PCM 16kHz.
    
    Uses NumPy vectorized operations with pre-computed lookup tables
    for low-latency transcoding (<1ms per 20ms chunk).
    """
    
    INPUT_RATE: Final[int] = 8000   # Twilio sample rate (Hz)
    OUTPUT_RATE: Final[int] = 16000  # Gemini sample rate (Hz)
    SAMPLE_WIDTH: Final[int] = 2     # 16-bit = 2 bytes per sample
    
    # Pre-computed μ-law to Linear PCM16 lookup table (256 entries)
    # μ-law uses logarithmic companding: 14-bit dynamic range in 8 bits
    MULAW_TO_PCM16: NDArray[np.int16] = np.array([
        -32124, -31100, -30076, -29052, -28028, -27004, -25980, -24956,
        -23932, -22908, -21884, -20860, -19836, -18812, -17788, -16764,
        -15996, -15484, -14972, -14460, -13948, -13436, -12924, -12412,
        -11900, -11388, -10876, -10364,  -9852,  -9340,  -8828,  -8316,
         -7932,  -7676,  -7420,  -7164,  -6908,  -6652,  -6396,  -6140,
         -5884,  -5628,  -5372,  -5116,  -4860,  -4604,  -4348,  -4092,
         -3900,  -3772,  -3644,  -3516,  -3388,  -3260,  -3132,  -3004,
         -2876,  -2748,  -2620,  -2492,  -2364,  -2236,  -2108,  -1980,
         -1884,  -1820,  -1756,  -1692,  -1628,  -1564,  -1500,  -1436,
         -1372,  -1308,  -1244,  -1180,  -1116,  -1052,   -988,   -924,
          -876,   -844,   -812,   -780,   -748,   -716,   -684,   -652,
          -620,   -588,   -556,   -524,   -492,   -460,   -428,   -396,
          -372,   -356,   -340,   -324,   -308,   -292,   -276,   -260,
          -244,   -228,   -212,   -196,   -180,   -164,   -148,   -132,
          -120,   -112,   -104,    -96,    -88,    -80,    -72,    -64,
           -56,    -48,    -40,    -32,    -24,    -16,     -8,      0,
         32124,  31100,  30076,  29052,  28028,  27004,  25980,  24956,
         23932,  22908,  21884,  20860,  19836,  18812,  17788,  16764,
         15996,  15484,  14972,  14460,  13948,  13436,  12924,  12412,
         11900,  11388,  10876,  10364,   9852,   9340,   8828,   8316,
          7932,   7676,   7420,   7164,   6908,   6652,   6396,   6140,
          5884,   5628,   5372,   5116,   4860,   4604,   4348,   4092,
          3900,   3772,   3644,   3516,   3388,   3260,   3132,   3004,
          2876,   2748,   2620,   2492,   2364,   2236,   2108,   1980,
          1884,   1820,   1756,   1692,   1628,   1564,   1500,   1436,
          1372,   1308,   1244,   1180,   1116,   1052,    988,    924,
           876,    844,    812,    780,    748,    716,    684,    652,
           620,    588,    556,    524,    492,    460,    428,    396,
           372,    356,    340,    324,    308,    292,    276,    260,
           244,    228,    212,    196,    180,    164,    148,    132,
           120,    112,    104,     96,     88,     80,     72,     64,
            56,     48,     40,     32,     24,     16,      8,      0,
    ], dtype=np.int16)
    
    def __init__(self) -> None:
        """Initialize transcoder with pre-computed LUTs."""
        # PCM16 to μ-law LUT (65536 entries for full 16-bit range)
        # Maps signed int16 [-32768, 32767] to unsigned uint8 [0, 255]
        self._pcm16_to_mulaw: NDArray[np.uint8] = self._build_pcm_to_mulaw_lut()
    
    @staticmethod
    def _build_pcm_to_mulaw_lut() -> NDArray[np.uint8]:
        """
        Build PCM16 → μ-law lookup table (65536 entries).
        
        Uses the standard companding formula:
        F(x) = sgn(x) * ln(1 + μ|x|) / ln(1 + μ)
        where μ = 255 for the standard μ-law.
        """
        BIAS = 0x84  # 132 - bias for μ-law encoding
        CLIP = 32635  # Max value before clipping
        
        lut = np.zeros(65536, dtype=np.uint8)
        
        for i in range(65536):
            # Convert index to signed 16-bit value
            pcm_val = np.int16(i - 32768).item()
            
            # Determine sign bit
            sign = 0x00 if pcm_val >= 0 else 0x80
            pcm_val = abs(pcm_val)
            
            # Clip to maximum
            if pcm_val > CLIP:
                pcm_val = CLIP
            
            # Add bias
            pcm_val += BIAS
            
            # Find exponent and mantissa
            exponent = 7
            for exp in range(7, -1, -1):
                if pcm_val & (1 << (exp + 7)):
                    exponent = exp
                    break
            
            mantissa = (pcm_val >> (exponent + 3)) & 0x0F
            
            # Combine into μ-law byte (inverted for transmission)
            mulaw_byte = ~(sign | (exponent << 4) | mantissa) & 0xFF
            lut[i] = mulaw_byte
        
        return lut
    
    def mulaw_to_pcm(self, mulaw_b64: str) -> bytes:
        """
        Convert base64-encoded μ-law audio to PCM 16kHz.
        
        Args:
            mulaw_b64: Base64-encoded μ-law audio from Twilio (8kHz, 8-bit)
        
        Returns:
            bytes: Linear PCM 16-bit audio at 16kHz
        
        Example:
            >>> transcoder = AudioTranscoder()
            >>> pcm = transcoder.mulaw_to_pcm(twilio_payload)
            >>> # pcm is now ready for Gemini Live API
        """
        # Decode base64 to bytes
        mulaw_bytes = base64.b64decode(mulaw_b64)
        
        # Convert μ-law to PCM using LUT (vectorized)
        mulaw_array = np.frombuffer(mulaw_bytes, dtype=np.uint8)
        pcm_8k = self.MULAW_TO_PCM16[mulaw_array]
        
        # Upsample 8kHz → 16kHz using linear interpolation
        # Create interpolation indices: 0, 0.5, 1, 1.5, 2, ...
        original_indices = np.arange(len(pcm_8k))
        target_indices = np.arange(0, len(pcm_8k), 0.5)
        
        pcm_16k = np.interp(target_indices, original_indices, pcm_8k.astype(np.float64))
        pcm_16k = pcm_16k.astype(np.int16)
        
        return pcm_16k.tobytes()
    
    def mulaw_bytes_to_pcm(self, mulaw_bytes: bytes) -> bytes:
        """
        Convert raw μ-law bytes to PCM 16kHz (no base64 decoding).
        
        Args:
            mulaw_bytes: Raw μ-law audio bytes (8kHz, 8-bit)
        
        Returns:
            bytes: Linear PCM 16-bit audio at 16kHz
        """
        # Convert μ-law to PCM using LUT (vectorized)
        mulaw_array = np.frombuffer(mulaw_bytes, dtype=np.uint8)
        pcm_8k = self.MULAW_TO_PCM16[mulaw_array]
        
        # Upsample 8kHz → 16kHz using linear interpolation
        original_indices = np.arange(len(pcm_8k))
        target_indices = np.arange(0, len(pcm_8k), 0.5)
        
        pcm_16k = np.interp(target_indices, original_indices, pcm_8k.astype(np.float64))
        pcm_16k = pcm_16k.astype(np.int16)
        
        return pcm_16k.tobytes()
    
    def pcm_to_mulaw(self, pcm_bytes: bytes, input_rate: int = 24000) -> bytes:
        """
        Convert PCM audio to μ-law for Twilio output.
        
        Args:
            pcm_bytes: Linear PCM 16-bit audio
            input_rate: Input sample rate (default 24kHz for Gemini output)
        
        Returns:
            bytes: μ-law encoded audio at 8kHz
        """
        pcm_array = np.frombuffer(pcm_bytes, dtype=np.int16)
        
        # Downsample to 8kHz
        if input_rate != 8000:
            downsample_factor = input_rate // 8000
            # Apply simple moving average anti-aliasing filter
            if downsample_factor > 1:
                kernel = np.ones(downsample_factor) / downsample_factor
                pcm_filtered = np.convolve(pcm_array.astype(np.float64), kernel, mode='same')
                pcm_8k = pcm_filtered[::downsample_factor].astype(np.int16)
            else:
                pcm_8k = pcm_array
        else:
            pcm_8k = pcm_array
        
        # Convert to μ-law using LUT
        # Shift from signed to unsigned index: [-32768, 32767] → [0, 65535]
        indices = (pcm_8k.astype(np.int32) + 32768).astype(np.uint16)
        mulaw_bytes = self._pcm16_to_mulaw[indices]
        
        return mulaw_bytes.tobytes()


def encode_mulaw_sample(pcm_val: int) -> int:
    """
    Encode a single PCM sample to μ-law.
    
    Useful for testing and understanding the algorithm.
    Uses the standard G.711 μ-law algorithm.
    
    Args:
        pcm_val: Signed 16-bit PCM value (-32768 to 32767)
    
    Returns:
        int: μ-law encoded byte (0-255)
    """
    BIAS = 0x84  # 132
    CLIP = 32635
    
    # Segment lookup table for encoding
    seg_uend = [0x3F, 0x7F, 0xFF, 0x1FF, 0x3FF, 0x7FF, 0xFFF, 0x1FFF]
    
    # Determine sign and make positive
    if pcm_val < 0:
        sign = 0x80
        pcm_val = -pcm_val
    else:
        sign = 0x00
    
    # Clip to maximum
    if pcm_val > CLIP:
        pcm_val = CLIP
    
    # Add bias
    pcm_val += BIAS
    
    # Find segment (exponent)
    segment = 8
    for i, threshold in enumerate(seg_uend):
        if pcm_val <= threshold:
            segment = i
            break
    
    # Extract mantissa and build μ-law byte
    if segment >= 8:
        # Maximum value
        return ~(sign | 0x7F) & 0xFF
    else:
        # Normal case: extract 4-bit mantissa from the segment
        mantissa = (pcm_val >> (segment + 3)) & 0x0F
        mulaw_byte = sign | (segment << 4) | mantissa
        return ~mulaw_byte & 0xFF


def decode_mulaw_sample(mulaw_byte: int) -> int:
    """
    Decode a single μ-law byte to PCM.
    
    Useful for testing and understanding the algorithm.
    Uses the standard G.711 μ-law algorithm.
    
    Args:
        mulaw_byte: μ-law encoded byte (0-255)
    
    Returns:
        int: Signed 16-bit PCM value
    """
    BIAS = 0x84
    
    # Invert the byte (μ-law is transmitted inverted)
    mulaw_byte = ~mulaw_byte & 0xFF
    
    # Extract components
    sign = mulaw_byte & 0x80
    exponent = (mulaw_byte >> 4) & 0x07
    mantissa = mulaw_byte & 0x0F
    
    # Reconstruct linear value
    # Add implicit 1 to mantissa and shift by exponent
    sample = ((mantissa << 1) + 33) << exponent
    sample -= BIAS
    
    # Apply sign
    if sign:
        sample = -sample
    
    return sample
