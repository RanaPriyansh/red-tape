# RedTape 🔴

**AI agent that waits on hold for you, detecting when a human representative answers.**

RedTape bridges Twilio phone calls to Google Gemini's Multimodal Live API for real-time audio classification. When a human answers, it patches you in automatically.

## Architecture

```
┌─────────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Twilio Voice   │────▶│  RedTape Bridge  │────▶│  Gemini Live    │
│  (G.711 μ-law)  │     │  (FastAPI/WS)    │     │  (Audio AI)     │
└─────────────────┘     └──────────────────┘     └─────────────────┘
        │                       │                        │
        │                       ▼                        │
        │               ┌──────────────┐                 │
        │               │ State Machine│◀────────────────┘
        │               │ [HUMAN?]     │     Tokens: [MUSIC]
        │               └──────────────┘              [ROBOT_VOICE]
        │                       │                     [HUMAN_DETECTED]
        │                       ▼
        │               ┌──────────────┐
        └───────────────│  Conference  │◀── User dialed in
                        │   Bridge     │
                        └──────────────┘
```

## Quick Start

### 1. Install Dependencies

```bash
# Using pip
pip install -e ".[dev]"

# Or with uv
uv sync --dev
```

### 2. Set Environment Variables

```bash
cp .env.example .env
# Edit .env with your credentials:
```

```bash
# Required
export GEMINI_API_KEY=your_google_ai_api_key

# Required for barge-in (Twilio integration)
export TWILIO_ACCOUNT_SID=your_twilio_sid
export TWILIO_AUTH_TOKEN=your_twilio_token
export TWILIO_PHONE_NUMBER=+15551234567  # Your Twilio number

# Optional
export LOG_LEVEL=INFO
```

### 3. Run the Server

```bash
# Development
PYTHONPATH=src python -m uvicorn redtape.main:app --reload --port 8000

# Production
PYTHONPATH=src python -m uvicorn redtape.main:app --host 0.0.0.0 --port 8000
```

### 4. Configure Twilio

Point your Twilio phone number's webhook to:
```
https://your-server.com/incoming
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/incoming` | POST | TwiML webhook for incoming calls |
| `/ws/call/{call_sid}` | WS | Twilio Media Stream connection |
| `/health` | GET | Health check |
| `/metrics` | GET | Active session count |

## How It Works

### Phase 1: Audio Classification
When a call connects, RedTape:
1. Receives μ-law audio from Twilio (8kHz)
2. Transcodes to PCM (16kHz) via NumPy LUTs
3. Streams to Gemini Live API for classification

### Phase 2: Human Detection
Gemini outputs classification tokens:
- `[MUSIC]` — Hold music playing
- `[ROBOT_VOICE]` — IVR/automated message
- `[HUMAN_DETECTED]` — Live human speaking

### Phase 3: Barge-In
After **2 consecutive** `[HUMAN_DETECTED]` tokens:
1. Clears Twilio audio buffer
2. Redirects call to a Conference room
3. Dials your phone into the same Conference
4. Sends SMS notification

## Running Tests

```bash
# All tests
PYTHONPATH=src python -m pytest tests/ -v

# Specific test file
PYTHONPATH=src python -m pytest tests/test_flow.py -v

# Simulate barge-in (no real API calls)
python scripts/simulate_handoff.py
```

## Project Structure

```
red-tape/
├── src/redtape/
│   ├── __init__.py
│   ├── transcoder.py      # μ-law ↔ PCM conversion (NumPy LUTs)
│   ├── gemini_client.py   # Gemini Live API WebSocket client
│   ├── session.py         # CallSession + State Machine
│   ├── barge_in.py        # Twilio conference handoff
│   └── main.py            # FastAPI application
├── tests/
│   ├── test_transcoder.py # Audio processing tests
│   └── test_flow.py       # Integration tests
├── scripts/
│   └── simulate_handoff.py # Mock barge-in simulation
├── pyproject.toml
└── README.md
```

## Configuration Options

| Variable | Default | Description |
|----------|---------|-------------|
| `GEMINI_API_KEY` | (required) | Google AI API key |
| `TWILIO_ACCOUNT_SID` | (required) | Twilio account SID |
| `TWILIO_AUTH_TOKEN` | (required) | Twilio auth token |
| `TWILIO_PHONE_NUMBER` | (required) | Your Twilio phone number |
| `LOG_LEVEL` | `INFO` | Logging level |
| `BUFFER_THRESHOLD_MS` | `100` | Audio buffer before Gemini |
| `HUMAN_CONFIRMATIONS` | `2` | Consecutive tokens for barge-in |

## Latency Budget

Target: **< 500ms** from human speech to user notification

| Stage | Time |
|-------|------|
| Network (Twilio → RedTape) | ~30ms |
| Transcode (μ-law → PCM) | < 1ms |
| Buffer | ~100ms |
| Gemini inference | ~200-300ms |
| Barge-in trigger | < 50ms |
| **Total** | **~400ms** ✅ |

## Development

### Adding New Classification Tokens

Edit `src/redtape/gemini_client.py`:

```python
class ClassificationToken(str, Enum):
    MUSIC = "[MUSIC]"
    ROBOT_VOICE = "[ROBOT_VOICE]"
    HUMAN_DETECTED = "[HUMAN_DETECTED]"
    # Add new tokens here
```

### Adjusting Detection Sensitivity

```python
# In SessionConfig or main.py Settings
human_confirmations_required = 3  # More conservative
buffer_threshold_ms = 50  # Faster response
```

## License

MIT
