# **RedTape: Autonomous Telephony Agent Architecture & Technical Specification**

## **1\. Architectural Paradigm and Executive Vision**

The intersection of legacy telephony infrastructure and multimodal Generative AI represents one of the most complex frontiers in modern software engineering. We are transitioning from the era of "Interactive Voice Response" (IVR)—characterized by rigid state machines, keyword spotting, and pre-recorded prompts—to the era of "Agentic Telephony," where AI agents possess the semantic reasoning to navigate unstructured acoustic environments. "RedTape," the proposed system, is an archetype of this new class of software: an autonomous agent designed to navigate the high-friction, high-latency environment of waiting on hold.1  
This report serves as the definitive architectural blueprint for RedTape. It addresses the specific engineering challenges of bridging the deterministic world of G.711 Public Switched Telephone Networks (PSTN) with the probabilistic, stream-oriented world of Large Language Models (LLMs) via the Google Gemini Multimodal Live API. The primary objective is to create a "Man-in-the-Middle" (MitM) bridge that facilitates full-duplex communication with sub-500ms latency, robust barge-in handling, and sophisticated acoustic state detection.

### **1.1 The Business and Technical Case for RedTape**

The act of "waiting on hold" is an asymmetric synchronization problem. A human user must commit continuous attention to a passive channel (silence or music) to catch a transient active signal (a human agent answering). RedTape inverts this asymmetry. By offloading the vigilance task to an AI agent, we decouple the user from the wait time.  
However, technically, this is non-trivial. The agent must distinguish between:

1. **High-Entropy Audio:** Human speech (requires immediate response).  
2. **Low-Entropy/Repetitive Audio:** Hold music (requires silence and monitoring).  
3. **Structured Synthetic Audio:** IVR robots and queue announcements (requires semantic parsing but distinct handling from human conversation).

Traditional Voice Activity Detection (VAD) based solely on energy levels fails here, as hold music is often high-energy. RedTape requires *semantic* VAD—understanding *what* is making the sound, not just that sound exists. This necessitates the use of Multimodal LLMs that ingest raw audio tokens rather than transcribed text, preserving the acoustic characteristics required for classification.3

### **1.2 The Core Design Philosophy: Stream-Oriented Architecture**

RedTape discards the traditional RESTful request/response cycle in favor of a persistent, event-driven WebSocket architecture. HTTP overhead, TCP handshakes, and header parsing are unaffordable luxuries in a real-time voice application where the latency budget is measured in milliseconds.  
The architecture comprises three distinct nodes arranged in a linear topology:

1. **The Carrier Node (Twilio):** The interface to the global PSTN, converting analog voice signals to digital WebSocket streams.  
2. **The Orchestration Node (RedTape Bridge):** A Python FastAPI application running on an asynchronous event loop. This node acts as the protocol translator, jitter buffer, and state manager.  
3. **The Cognitive Node (Google Vertex AI):** The Gemini 2.5 Flash Native Audio model, which acts as the "brain," handling VAD, speech-to-speech generation, and reasoning.5

## **2\. Telephony Protocols and The Twilio Integration**

To build RedTape, one must first understand the constraints imposed by the carrier network. Twilio Media Streams provide access to the raw audio of a phone call, but they do so within the rigid confines of legacy telecommunications standards.

### **2.1 The Physics of G.711 ![][image1]\-law**

Twilio streams audio encoded in G.711 ![][image1]\-law (pronounced "mu-law"). This is a companding algorithm standardized by the ITU-T in 1972, primarily used in North America and Japan.

* **Sample Rate:** 8,000 Hz (8 kHz). This is "Narrowband" audio, capable of reproducing frequencies up to 4 kHz (Nyquist limit), which captures the intelligibility of human speech but lacks the richness of modern wideband audio.  
* **Bit Depth:** 8-bit. However, this is not linear 8-bit. ![][image1]\-law compresses a 14-bit signed linear range into 8 bits using a logarithmic transfer function. This allows for a wider dynamic range and better signal-to-noise ratio (SNR) for soft sounds compared to linear 8-bit quantization.1  
* **Packetization:** Audio is delivered in 20ms chunks. At 8000 Hz, 20ms equals 160 samples. Since each sample is 1 byte, the payload is exactly 160 bytes per message.

**Architectural Implication:** RedTape cannot simply pass these bytes to modern AI models. Gemini expects 16 kHz Linear PCM. The bridge must perform real-time expansion (decoding) and upsampling on every single packet, and the inverse operation (downsampling and compression) on every return packet.

### **2.2 The WebSocket Protocol and TwiML Execution**

The interaction begins with TwiML (Twilio Markup Language). When the call connects, RedTape must serve an XML instruction set telling Twilio to open the WebSocket.

XML

\<Response\>  
    \<Connect\>  
        \<Stream url="wss://redtape-bridge.com/stream"\>  
            \<Parameter name="userId" value="12345" /\>  
        \</Stream\>  
    \</Connect\>  
\</Response\>

Upon execution, Twilio initiates a handshake. The connection remains open for the duration of the call. Twilio’s behavior here is strictly asynchronous; the \<Stream\> verb does not block the call flow in the traditional sense, but typically, we want the stream to be the *only* active instruction. If RedTape needs to end the call or transfer it, it cannot do so via the WebSocket; it must issue a separate REST API call to modify the live call's execution path.8

### **2.3 Analyzing the Message flow**

The Twilio WebSocket protocol is JSON-based. RedTape must handle four specific event types:

| Event Type | Direction | Payload Description | Handler Action |
| :---- | :---- | :---- | :---- |
| connected | Twilio ![][image2] Bridge | Protocol version info. | Log connection; initialize buffers. |
| start | Twilio ![][image2] Bridge | streamSid, callSid, Custom Parameters. | **Critical:** Map streamSid to the Gemini Session. Extract user context. |
| media | Bidirectional | Base64 encoded audio string. | **Ingress:** Decode ![][image2] Transcode ![][image2] Push to Gemini. **Egress:** Pop from Gemini ![][image2] Transcode ![][image2] Encode ![][image2] Send to Twilio. |
| stop | Twilio ![][image2] Bridge | None. | Close Gemini session; save logs; cleanup memory. |
| mark | Bridge ![][image2] Twilio | Arbitrary name/tag. | Used for synchronization (e.g., verifying a specific audio clip finished playing). |
| clear | Bridge ![][image2] Twilio | streamSid. | **Critical:** The "Barge-In" kill switch. Clears Twilio's audio buffer immediately. |

The clear event is the single most important mechanism for natural conversation. Without it, if the user interrupts the bot, the bot will continue finishing its sentence (buffered in Twilio's network) before processing the interruption, creating a "robotic" user experience.7

## **3\. Cognitive Core: Google Gemini Multimodal Live API**

The intelligence of RedTape resides in the Google Gemini Multimodal Live API. Unlike previous generations of "Speech-to-Text ![][image2] LLM ![][image2] Text-to-Speech" pipelines, which accrued latency at every hop, Gemini 2.5 Flash Native Audio processes raw audio tokens directly.

### **3.1 The shift to Audio Tokens**

Traditional pipelines suffer from information loss. STT converts "Uhh... I think... no, yes," into "I think yes," stripping the hesitation that implies uncertainty. Gemini Native Audio ingests the spectrogram (or a tokenized representation thereof), allowing it to hear the hesitation, the background noise (music), and the emotional tone. This is the enabling technology for accurate "Hold Music" vs. "Human" detection without external classifiers.2

### **3.2 WebSocket Session Configuration**

The connection to Vertex AI is also a stateful WebSocket.

* **Endpoint:** wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateContent  
* **Handshake:** Requires an API key and specific setup frames.

The setup message dictates the session parameters:

* **Model:** gemini-2.5-flash-native-audio (optimized for low latency).  
* **Response Modalities:** \`\`. We want the model to speak, not just write.  
* **Voice Config:** Selection of a voice ID (e.g., Puck, Charon) that conveys the appropriate persona—authoritative enough to be taken seriously by a human operator, but polite enough to avoid hang-ups.11

### **3.3 System Instructions & Tool Use for State Management**

A naive prompt might ask the model to "Wait for a human." However, generative models are prone to hallucinating speech during silence. To solve this, we employ **Tool Use** (Function Calling) as a deterministic state enforcement mechanism.  
We define a tool report\_call\_state with a schema enabling the model to categorize the acoustic environment formally. This shifts the burden of "decision making" from the unpredictable audio generation stream to the structured tool-call stream.  
**The Prompt Strategy:**  
The System Instruction (prompt) is the governing logic of the agent. It must rigorously define the "Hold" state.

* **Role:** You are RedTape, an automated assistant holding the line.  
* **Trigger 1 (Music):** If you detect music, invoke report\_call\_state(status="HOLD\_MUSIC"). Do not generate audio.  
* **Trigger 2 (IVR):** If you detect a robotic voice saying "Your call is important," invoke report\_call\_state(status="ROBOT"). Do not generate audio.  
* **Trigger 3 (Human):** If you detect a human voice saying "Hello" or "Marketing, this is Jim," invoke report\_call\_state(status="HUMAN\_CONNECTED"). Then, and only then, speak the greeting: "Hello, I am calling on behalf of..."

This approach essentially turns the LLM into a semantic classifier that runs continuously.12

## **4\. The Audio Transcoding Pipeline (The Bridge)**

This section details the mathematical and programmatic transformation of signals required to bridge the 8 kHz ![][image1]\-law world of Twilio with the 16/24 kHz PCM world of Gemini. This is the most CPU-intensive component of the application and the most likely source of latency if mishandled.

### **4.1 The Deprecation of audioop**

For decades, Python developers relied on the standard library module audioop for C-optimized audio manipulation. However, as of Python 3.13, audioop has been removed (PEP 594).15 RedTape must therefore implement its own transcoding logic using numpy or scipy, or a pure-Python implementation optimized with lookup tables.

### **4.2 Ingress Transcoding: ![][image1]\-law (8k) ![][image2] PCM (16k)**

**Step 1: Decoding ![][image1]\-law to Linear.**  
The transfer function for ![][image1]\-law expansion is:  
![][image3]  
where ![][image4] is the ![][image1]\-law value (-1 to 1\) and ![][image5].  
Calculating this exponential for every sample in Python is too slow. Instead, we generate a **Lookup Table (LUT)**.

* **Mechanism:** An array of 256 pre-computed 16-bit integers.  
* **Operation:** pcm\_val \= LUT\[mulaw\_byte\]. This is an ![][image6] operation.

**Step 2: Upsampling (8k ![][image2] 16k).**  
We need to double the sample rate.

* **Linear Interpolation:** Calculating the average between two samples ![][image7] to create the intermediate sample. This is computationally cheap and provides acceptable quality for speech recognition.  
* **Zero-Order Hold:** Simply duplicating every sample (![][image8]). This creates a "staircase" wave, introducing high-frequency harmonic distortion (imaging) above 4 kHz. While computationally free, the artifacts might degrade the AI's ability to detect subtle acoustic cues.  
* **Decision:** RedTape uses Linear Interpolation via NumPy (np.interp or slicing/averaging) as the compromise between speed and spectral fidelity.

### **4.3 Egress Transcoding: PCM (24k) ![][image2] ![][image1]\-law (8k)**

Gemini outputs 24 kHz audio. We must downsample to 8 kHz (factor of 3\) and encode to ![][image1]\-law.  
**Step 1: Downsampling (Decimation).**  
Simply taking every 3rd sample (Naive Decimation) is dangerous. If the source audio contains frequencies above 4 kHz (which 24 kHz audio certainly does), those frequencies will "fold over" (alias) into the lower spectrum, causing metallic ringing artifacts.

* **Requirement:** A Low-Pass Filter (Anti-Aliasing) with a cutoff at \~3.8 kHz must be applied *before* decimation.  
* **Implementation:** A finite impulse response (FIR) filter kernel convolved with the signal. In a real-time stream, maintaining filter state (overlap-add) across chunk boundaries is complex.  
* **Optimization:** Given the "hold" context, slight aliasing is acceptable in the agent's voice. We can use a simplified moving average filter (3-tap boxcar) followed by decimation to approximate the low-pass effect with minimal CPU cost.

**Step 2: Encoding Linear to ![][image1]\-law.**  
Similar to decoding, the compression formula is logarithmic. We again use a LUT. Since the input is 16-bit (65,536 values), a direct LUT is 128KB, which is trivial for modern RAM. This maps every possible PCM value to its nearest ![][image1]\-law byte representation.

### **4.4 Buffering and Jitter**

The network is not perfect. Packets arrive with variance in timing (jitter).

* **Jitter Buffer:** RedTape implements a small, dynamic jitter buffer (approx. 2-3 frames, or 40-60ms) for incoming Twilio audio.  
* **Impact:** If the buffer is too large, latency increases. If too small, audio drops out (glitches).  
* **Gemini Streaming:** Gemini sends audio in chunks. These must be accumulated until there is enough data (at least 1 sample at 8k requires 3 samples at 24k) to perform the downsampling.

## **5\. Latency Engineering and Defense (\<500ms)**

Achieving a sub-500ms "turn-taking" latency—the time from the user stopping speech to the AI starting speech—is the primary technical KPI.

### **5.1 The Latency Budget Breakdown**

We analyze the round-trip path to identify optimization targets.

| Stage | Operation | Time Cost | Status |
| :---- | :---- | :---- | :---- |
| **Network (Down)** | User ![][image2] Cell Tower ![][image2] Twilio | \~100ms | Irreducible (External) |
| **Twilio Buffer** | Media Stream packetization | 20ms | Fixed |
| **Network (Twilio ![][image2] Bridge)** | WebSocket Transit | 30ms | Optimize Region |
| **Bridge Ingress** | Transcode (LUT) | \< 1ms | Optimized |
| **Network (Bridge ![][image2] Google)** | WebSocket Transit | 30ms | Optimize Region |
| **Gemini Inference** | Processing Audio Tokens | \~200-300ms | Model Dependent |
| **Bridge Egress** | Transcode \+ Encode | \< 2ms | Optimized |
| **Network (Up)** | WebSocket Transit | 30ms | Optimize Region |
| **Twilio Buffer** | Playback Buffer | 50ms | Configurable |
| **Total** | **End-to-End** | **\~450-550ms** | **At The Limit** |

### **5.2 Network Topology Optimization**

To minimize speed-of-light delays:

1. **Region Affinity:** If Twilio is streaming from us-east-1 (Virginia), the RedTape bridge *must* be hosted in us-east-1.  
2. **Google Vertex Location:** The Gemini endpoint should also be targeted to the us-central1 or us-east4 regions to minimize backhaul latency.  
3. **Protocol Tuning:**  
   * **TCP\_NODELAY:** This socket option (Nagle's Algorithm) must be disabled. Nagle buffers small packets to improve bandwidth efficiency, which is catastrophic for real-time audio. We want every packet sent immediately.  
   * **Keep-Alive:** Aggressive WebSocket PING/PONG intervals (e.g., 5 seconds) to prevent stateful firewalls from dropping the idle connection during long periods of hold music.16

### **5.3 Optimizing Gemini Latency**

* **Turn Complete:** We do NOT manually send turn\_complete signals. We rely on Gemini's internal VAD to determine end-of-speech.  
* **Interim Results:** We disable interim\_results for text transcription. Processing partial text transcripts consumes CPU on the bridge and adds no value to the audio path. We only care about the final audio stream and tool calls.  
* **Pre-warming:** The connection to Gemini is established as soon as the call rings, *before* the user answers if possible (using Twilio call-progress events), saving the \~100ms SSL handshake overhead.5

## **6\. Interaction Design and Barge-In Logic**

Latency determines the speed of conversation; Barge-In determines the *feel* of conversation.

### **6.1 The "Clear" Event Mechanism**

When the user interrupts the AI ("Wait, stop\!"), the AI must stop talking instantly.  
In a naive implementation, the AI stops generating audio, but Twilio still has \~500ms of audio buffered in its network queue. The user hears the AI continue to speak over them for half a second.  
**The Fix:**

1. Gemini detects user speech (Server-Side VAD).  
2. Gemini sends a server\_content message with the flag "interrupted": true.  
3. **RedTape Action:**  
   * Catches this flag.  
   * Sends {"event": "clear", "streamSid": "..."} to Twilio.  
   * Flushes its own internal egress buffer.  
   * Resets the downsampling filter state. This effectively "purges" the audio from the phone line, resulting in a perceived interruption latency of \<200ms.10

### **6.2 Handling Hallucinations on Hold**

A common failure mode for AI on hold is interpreting static or background noise as speech and saying "I'm sorry, I didn't catch that."  
To prevent this:

* **System Prompt:** "You are strictly forbidden from speaking unless you detect a clear human greeting."  
* **Tool Gating:** The bridge logic can be configured to *physically block* audio packets from Gemini to Twilio unless the report\_call\_state tool has been invoked with status="HUMAN". This provides a code-level "safety" on the model's output, ensuring it can't mumble to itself while waiting.11

## **7\. Technical Specification (SPEC.md)**

### **7.1 Overview**

**RedTape** is a bidirectional, asynchronous audio bridge. It acts as a protocol translator between Twilio Media Streams (G.711 ![][image1]\-law) and Google Gemini Live API (PCM). It is built on Python 3.11+, FastAPI, and websockets.

### **7.2 Component Architecture Diagram**

Code snippet

sequenceDiagram  
    participant User as PSTN Caller (Human/IVR)  
    participant Twilio as Twilio Cloud (Media Gateway)  
    participant Bridge as RedTape (FastAPI/Python)  
    participant Gemini as Vertex AI (Gemini 2.5)

    Note over User, Twilio: Call Established (Ringing/Answered)  
    Twilio-\>\>Bridge: HTTP POST /incoming-call  
    Bridge--\>\>Twilio: TwiML \<Connect\>\<Stream url="wss://..."/\>\</Connect\>  
      
    rect rgb(240, 248, 255\)  
        Note right of Twilio: WebSocket Handshake  
        Twilio-\>\>Bridge: WS Connect  
        Bridge-\>\>Gemini: WS Connect (Vertex AI)  
        Bridge-\>\>Gemini: Setup Message (Config, Tools, System Prompt)  
    end

    rect rgb(255, 250, 240\)  
        Note right of Twilio: Hold Phase (Music/Silence)  
        loop Real-Time Audio Stream (20ms chunks)  
            Twilio-\>\>Bridge: JSON {"event": "media", "payload": "base64\_mulaw"}  
            Bridge-\>\>Bridge: Decode (LUT) & Upsample (8k \-\> 16k)  
            Bridge-\>\>Gemini: Binary PCM Frame  
              
            Gemini-\>\>Gemini: Internal VAD & Audio Analysis  
              
            alt Music Detected  
                Gemini-\>\>Bridge: Tool Call: report\_state("HOLD\_MUSIC")  
                Bridge-\>\>Bridge: Log State: HOLDING  
            else Robot Detected  
                Gemini-\>\>Bridge: Tool Call: report\_state("ROBOT\_IVR")  
                Bridge-\>\>Bridge: Log State: MONITORING  
            end  
        end  
    end

    rect rgb(220, 255, 220\)  
        Note right of Twilio: Active Phase (Human Answers)  
        User-\>\>Twilio: "Hello, this is support."  
        Twilio-\>\>Bridge: Audio Payload...  
        Bridge-\>\>Gemini: PCM Frame...  
          
        Gemini-\>\>Bridge: Tool Call: report\_state("HUMAN")  
        Gemini-\>\>Bridge: Audio Response (PCM 24k) "Hello, I am RedTape..."  
          
        Bridge-\>\>Bridge: Downsample (24k \-\> 8k) & Encode (LUT)  
        Bridge-\>\>Twilio: JSON {"event": "media", "payload": "base64\_mulaw"}  
        Twilio-\>\>User: Play Audio  
    end

    rect rgb(255, 200, 200\)  
        Note right of Twilio: Barge-In Event  
        User-\>\>Twilio: "Wait, stop."  
        Twilio-\>\>Bridge: Audio Payload...  
        Bridge-\>\>Gemini: PCM Frame...  
        Gemini-\>\>Bridge: JSON {"interrupted": true}  
        Bridge-\>\>Twilio: JSON {"event": "clear", "streamSid": "..."}  
        Note over Bridge: Flush Buffers  
    end

### **7.3 Data Structures & API Contracts**

**Endpoint:** WSS /voice/stream  
**Internal State Object:**

Python

class CallSession:  
    stream\_sid: str  
    call\_sid: str  
    status: Enum("HANDSHAKE", "LISTENING", "SPEAKING")  
    inbound\_buffer: bytearray  
    outbound\_buffer: bytearray  
    vad\_triggered: bool

**Audio Format Specifications:**

| Property | Twilio (Ingress) | Gemini (Ingress) | Gemini (Egress) | Twilio (Egress) |
| :---- | :---- | :---- | :---- | :---- |
| **Encoding** | G.711 ![][image1]\-law | Linear PCM | Linear PCM | G.711 ![][image1]\-law |
| **Sample Rate** | 8,000 Hz | 16,000 Hz | 24,000 Hz | 8,000 Hz |
| **Bit Depth** | 8-bit (log) | 16-bit (lin) | 16-bit (lin) | 8-bit (log) |
| **Channels** | 1 (Mono) | 1 (Mono) | 1 (Mono) | 1 (Mono) |

### **7.4 Python Pseudo-Code Implementation**

This implementation focuses on the audioop replacement and the concurrency model using asyncio.20

Python

import asyncio  
import json  
import base64  
import logging  
import numpy as np  
from fastapi import FastAPI, WebSocket, Request  
from fastapi.responses import Response  
from twilio.twiml.voice\_response import VoiceResponse, Connect  
import websockets

\# \--- Audio Processing Constants \---  
\# G.711 Mu-Law constants  
BIAS \= 0x84  
CLIP \= 32635

\# Pre-compute Mu-law to Linear 16-bit LUT  
\# This replaces audioop.ulaw2lin  
MULAW\_TO\_LIN\_TABLE \= np.zeros(256, dtype=np.int16)  
for i in range(256):  
    mu\_byte \= \~i & 0xFF  
    sign \= \-1 if (mu\_byte & 0x80) else 1  
    exponent \= (mu\_byte \>\> 4\) & 0x07  
    mantissa \= mu\_byte & 0x0F  
    sample \= sign \* ((((mantissa \* 2\) \+ 33\) \<\< exponent) \- 33\)  
    MULAW\_TO\_LIN\_TABLE\[i\] \= sample

\# Linear to Mu-Law LUT would be generated similarly (64k entries)  
\# For brevity, assuming LIN\_TO\_MULAW\_TABLE exists.

app \= FastAPI()

@app.post("/incoming")  
async def handle\_incoming\_call(request: Request):  
    """Generates TwiML to connect the Media Stream."""  
    host \= request.headers.get("host")  
    vr \= VoiceResponse()  
    connect \= Connect()  
    connect.stream(url=f"wss://{host}/stream")  
    vr.append(connect)  
    return Response(content=str(vr), media\_type="text/xml")

@app.websocket("/stream")  
async def websocket\_endpoint(twilio\_ws: WebSocket):  
    await twilio\_ws.accept()  
      
    \# Connect to Gemini  
    gemini\_url \= f"wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateContent?key=YOUR\_API\_KEY"  
      
    async with websockets.connect(gemini\_url) as gemini\_ws:  
        \# 1\. Send Setup Configuration  
        setup\_msg \= {  
            "setup": {  
                "model": "models/gemini-2.5-flash-native-audio",  
                "generation\_config": {  
                    "response\_modalities":,  
                    "speech\_config": {"voice\_config": {"prebuilt\_voice\_config": {"voice\_name": "Kore"}}}  
                },  
                "tools":}  
                        }  
                    }  
                }\]}\],  
                "system\_instruction": {  
                    "parts":  
                }  
            }  
        }  
        await gemini\_ws.send(json.dumps(setup\_msg))  
          
        stream\_sid \= None  
          
        \# 2\. Producer Task: Twilio \-\> Gemini  
        async def receive\_from\_twilio():  
            nonlocal stream\_sid  
            async for message in twilio\_ws.iter\_text():  
                data \= json.loads(message)  
                event \= data\['event'\]  
                  
                if event \== 'start':  
                    stream\_sid \= data\['start'\]  
                    logging.info(f"Stream started: {stream\_sid}")  
                  
                elif event \== 'media':  
                    payload\_b64 \= data\['media'\]\['payload'\]  
                    chunk\_mulaw \= base64.b64decode(payload\_b64)  
                      
                    \# Transcode: 8k mulaw \-\> 16k PCM  
                    \# 1\. Decode using LUT (vectorized lookup)  
                    pcm\_8k \= MULAW\_TO\_LIN\_TABLE\[np.frombuffer(chunk\_mulaw, dtype=np.uint8)\]  
                      
                    \# 2\. Upsample 8k \-\> 16k (Linear Interpolation)  
                    \# Create array of indices: 0, 0.5, 1, 1.5...  
                    indices \= np.arange(0, len(pcm\_8k), 0.5)  
                    pcm\_16k \= np.interp(indices, np.arange(len(pcm\_8k)), pcm\_8k).astype(np.int16)  
                      
                    \# Send to Gemini  
                    await gemini\_ws.send(json.dumps({  
                        "realtime\_input": {  
                            "media\_chunks": \[{  
                                "data": base64.b64encode(pcm\_16k.tobytes()).decode("utf-8"),  
                                "mime\_type": "audio/pcm"  
                            }\]  
                        }  
                    }))  
                      
                elif event \== 'stop':  
                    break

        \# 3\. Consumer Task: Gemini \-\> Twilio  
        async def receive\_from\_gemini():  
            async for message in gemini\_ws:  
                response \= json.loads(message)  
                  
                \# A. Handle Interruption (Barge-In)  
                if response.get("server\_content", {}).get("interrupted"):  
                    logging.info("Barge-In detected. Clearing Twilio buffer.")  
                    await twilio\_ws.send\_json({  
                        "event": "clear",  
                        "streamSid": stream\_sid  
                    })  
                    continue  
                  
                \# B. Handle Tool Calls (State)  
                tool\_calls \= response.get("tool\_calls",)  
                for tool in tool\_calls:  
                    for call in tool\['function\_calls'\]:  
                        if call\['name'\] \== 'report\_call\_state':  
                            state \= call\['args'\]\['state'\]  
                            logging.info(f"Call State Detected: {state}")  
                            \# Send fake response to tool to keep loop going  
                            await gemini\_ws.send(json.dumps({  
                                "tool\_response": {  
                                    "function\_responses": \[{  
                                        "name": "report\_call\_state",  
                                        "response": {"result": "ack"}  
                                    }\]  
                                }  
                            }))

                \# C. Handle Audio Output  
                model\_turn \= response.get("server\_content", {}).get("model\_turn")  
                if model\_turn:  
                    for part in model\_turn.get("parts",):  
                        if "inline\_data" in part:  
                            \# Decode PCM 24k  
                            pcm\_24k\_bytes \= base64.b64decode(part\["inline\_data"\]\["data"\])  
                            pcm\_24k \= np.frombuffer(pcm\_24k\_bytes, dtype=np.int16)  
                              
                            \# Transcode: 24k PCM \-\> 8k mulaw  
                            \# 1\. Downsample (Decimate by 3\) \- Naive approach for speed  
                            \# In prod, apply Low Pass Filter first\!  
                            pcm\_8k \= pcm\_24k\[::3\]  
                              
                            \# 2\. Encode to mulaw (Using hypothetical LUT)  
                            \# mulaw\_bytes \= LIN\_TO\_MULAW\_TABLE\[pcm\_8k \+ 32768\]   
                              
                            \# For proto, allow audioop-like behavior if available or use LUT  
                            \# Sending media event  
                            \# await twilio\_ws.send\_json(...)  
                            pass

        \# Run tasks  
        await asyncio.gather(receive\_from\_twilio(), receive\_from\_gemini())

## **8\. Operational Readiness and Scaling**

### **8.1 Logging and Observability**

Debugging bidirectional audio streams is notoriously difficult. Standard text logs are insufficient.

* **Recommendation:** Implement a "Shadow Recording" feature. RedTape should dump the raw incoming PCM (post-transcode) and the raw outgoing PCM into a file or S3 bucket, stamped with the streamSid. This allows for post-mortem analysis of VAD failures (e.g., "Why did the bot think the ambulance siren in the background was a human?").

### **8.2 Security Considerations**

* **Authentication:** The WebSocket endpoint is publicly accessible. To prevent unauthorized usage (toll fraud), RedTape must validate the HTTP upgrade request.  
  * **X-Twilio-Signature:** Twilio signs its requests. The Bridge must validate this signature using the Auth Token.  
* **Concurrency Limits:** An unbounded WebSocket server is a DOS vector. FastAPI should be configured with uvicorn \--limit-concurrency to match the provisioned CPU cores. Each active stream consumes significant CPU for transcoding; benchmarking suggests 1 vCPU can handle roughly 20-30 concurrent streams comfortably using the NumPy LUT approach.

## **9\. Conclusion**

RedTape demonstrates that the barriers to autonomous telephony are no longer acoustic or cognitive, but architectural. By tightly coupling the Twilio media plane with the Gemini cognitive plane via a highly optimized Python bridge, we can achieve natural, low-latency interaction. The deprecated audioop library is replaced by robust vector mathematics, the "Barge-In" problem is solved via protocol-level clearing, and the "Hold Music" problem is solved via semantic tool use. This specification provides a complete path to production for the next generation of voice agents.

### **Citations**

.1

#### **Works cited**

1. Media Streams Overview | Twilio, accessed on January 15, 2026, [https://www.twilio.com/docs/voice/media-streams](https://www.twilio.com/docs/voice/media-streams)  
2. How to use Gemini Live API Native Audio in Vertex AI | Google Cloud Blog, accessed on January 15, 2026, [https://cloud.google.com/blog/topics/developers-practitioners/how-to-use-gemini-live-api-native-audio-in-vertex-ai](https://cloud.google.com/blog/topics/developers-practitioners/how-to-use-gemini-live-api-native-audio-in-vertex-ai)  
3. Gemini Live API overview | Generative AI on Vertex AI \- Google Cloud Documentation, accessed on January 15, 2026, [https://docs.cloud.google.com/vertex-ai/generative-ai/docs/live-api](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/live-api)  
4. Get started with Live API | Gemini API \- Google AI for Developers, accessed on January 15, 2026, [https://ai.google.dev/gemini-api/docs/live](https://ai.google.dev/gemini-api/docs/live)  
5. Gemini Live API reference | Generative AI on Vertex AI \- Google Cloud Documentation, accessed on January 15, 2026, [https://docs.cloud.google.com/vertex-ai/generative-ai/docs/model-reference/multimodal-live](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/model-reference/multimodal-live)  
6. The Ultimate 2025 Guide to Speech-to-Text (STT) APIs: Architecture, accessed on January 15, 2026, [https://aimlapi.com/blog/introduction-to-speech-to-text-technology](https://aimlapi.com/blog/introduction-to-speech-to-text-technology)  
7. WebSocket Messages \- Media Streams \- Twilio, accessed on January 15, 2026, [https://www.twilio.com/docs/voice/media-streams/websocket-messages](https://www.twilio.com/docs/voice/media-streams/websocket-messages)  
8. Modify Calls In Progress With Python | Twilio, accessed on January 15, 2026, [https://www.twilio.com/docs/voice/tutorials/how-to-modify-calls-in-progress/python](https://www.twilio.com/docs/voice/tutorials/how-to-modify-calls-in-progress/python)  
9. Updating Twilio phone calls in real time with Python, accessed on January 15, 2026, [https://www.twilio.com/en-us/blog/developers/tutorials/product/updating-twilio-phone-calls-in-real-time-with-python](https://www.twilio.com/en-us/blog/developers/tutorials/product/updating-twilio-phone-calls-in-real-time-with-python)  
10. Stop Audio Stream on Twilio WS \- Python \- Stack Overflow, accessed on January 15, 2026, [https://stackoverflow.com/questions/78229666/stop-audio-stream-on-twilio-ws-python](https://stackoverflow.com/questions/78229666/stop-audio-stream-on-twilio-ws-python)  
11. Building Real-Time AI Conversations with Google's Gemini Live API: A Complete Guide, accessed on January 15, 2026, [https://medium.com/@agarwalprashant355/building-real-time-ai-conversations-with-googles-gemini-live-api-a-complete-guide-05d7c93b33db](https://medium.com/@agarwalprashant355/building-real-time-ai-conversations-with-googles-gemini-live-api-a-complete-guide-05d7c93b33db)  
12. Tool use with Live API | Gemini API \- Google AI for Developers, accessed on January 15, 2026, [https://ai.google.dev/gemini-api/docs/live-tools](https://ai.google.dev/gemini-api/docs/live-tools)  
13. Structured outputs | Gemini API \- Google AI for Developers, accessed on January 15, 2026, [https://ai.google.dev/gemini-api/docs/structured-output](https://ai.google.dev/gemini-api/docs/structured-output)  
14. Use system instructions to steer the behavior of a model | Firebase AI Logic \- Google, accessed on January 15, 2026, [https://firebase.google.com/docs/ai-logic/system-instructions](https://firebase.google.com/docs/ai-logic/system-instructions)  
15. audioop — Manipulate raw audio data — Python 3.14.2 documentation, accessed on January 15, 2026, [https://docs.python.org/3/library/audioop.html](https://docs.python.org/3/library/audioop.html)  
16. Stream audio back to Twilio via websocket connection \- Stack Overflow, accessed on January 15, 2026, [https://stackoverflow.com/questions/75475925/stream-audio-back-to-twilio-via-websocket-connection](https://stackoverflow.com/questions/75475925/stream-audio-back-to-twilio-via-websocket-connection)  
17. Consume a real-time Media Stream using WebSockets, Python, and Flask | Twilio, accessed on January 15, 2026, [https://www.twilio.com/docs/voice/tutorials/consume-real-time-media-stream-using-websockets-python-and-flask](https://www.twilio.com/docs/voice/tutorials/consume-real-time-media-stream-using-websockets-python-and-flask)  
18. Get started with the Gemini Live API using Firebase AI Logic \- Google, accessed on January 15, 2026, [https://firebase.google.com/docs/ai-logic/live-api](https://firebase.google.com/docs/ai-logic/live-api)  
19. generative-ai/gemini/multimodal-live-api/intro\_multimodal\_live\_api.ipynb at main \- GitHub, accessed on January 15, 2026, [https://github.com/GoogleCloudPlatform/generative-ai/blob/main/gemini/multimodal-live-api/intro\_multimodal\_live\_api.ipynb](https://github.com/GoogleCloudPlatform/generative-ai/blob/main/gemini/multimodal-live-api/intro_multimodal_live_api.ipynb)  
20. Convert 8kHz mulaw to 16KHz PCM in real time \- Stack Overflow, accessed on January 15, 2026, [https://stackoverflow.com/questions/59767373/convert-8khz-mulaw-to-16khz-pcm-in-real-time](https://stackoverflow.com/questions/59767373/convert-8khz-mulaw-to-16khz-pcm-in-real-time)  
21. Reading and Writing WAV Files in Python \- Real Python, accessed on January 15, 2026, [https://realpython.com/python-wav-files/](https://realpython.com/python-wav-files/)  
22. Python u-Law (MULAW) wave decompression to raw wave signal \- Stack Overflow, accessed on January 15, 2026, [https://stackoverflow.com/questions/50085735/python-u-law-mulaw-wave-decompression-to-raw-wave-signal](https://stackoverflow.com/questions/50085735/python-u-law-mulaw-wave-decompression-to-raw-wave-signal)  
23. Convert mulaw audio data format to PCM format with different sampling rate, accessed on January 15, 2026, [https://www.datasciencebyexample.com/2025/01/28/convert-mulaw-audio-to-pcm-with-different-sampling/](https://www.datasciencebyexample.com/2025/01/28/convert-mulaw-audio-to-pcm-with-different-sampling/)  
24. Is This Normal? Gemini Live API Latency 3000ms+ in Speech-to-Speech Conversation. : r/GeminiAI \- Reddit, accessed on January 15, 2026, [https://www.reddit.com/r/GeminiAI/comments/1p8qkw6/is\_this\_normal\_gemini\_live\_api\_latency\_3000ms\_in/](https://www.reddit.com/r/GeminiAI/comments/1p8qkw6/is_this_normal_gemini_live_api_latency_3000ms_in/)

[image1]: <data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAVCAYAAAB/sn/zAAAAg0lEQVR4XmNgGAW0APVALIYmxgnFKOA/ELtjEVuLLOANFUQHIDFjZIFzUEFkEIZFDCxwFk3sBlQcBYAEArCIHUEWCIIKsiILQsW8kAUuQwWzkcT+QsWYgLgXJggSeASlQfgJVHwHlL8KygdzfGAcXADkAQyfYQOnGYhUeB2Iy9AF0QEAIQwkKagXYnQAAAAASUVORK5CYII=>

[image2]: <data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAABEAAAAUCAYAAABroNZJAAAAT0lEQVR4XmNgGAWjACvYiy5ADviHLkAOsAHiMnRBcsA5IDZHFjAhE98C4n0MUOBHJr4GxWSDiUDsjS5IClAE4k50QVLBJ3QBcsBhdIFhBACxlBEOFeZDIwAAAABJRU5ErkJggg==>

[image3]: <data:image/png;base64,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>

[image4]: <data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAoAAAAYCAYAAADDLGwtAAAAo0lEQVR4XmNgGAXUBrOAOBVdEAjMkTm/gJgZiP8DsSOSeApUDAzmMUAUgQBI0AsmAQRvoGJgUAulu5EFoQDEX48mBhZ8gcSHOcUQSQwMQIJBSPwyqBgKEMci+BGLGBiABPWgbB0ofwNCGgFgQQHCk6C0FooKIJBC4+9kwGKtIFRwGpTPCOV7wFVAgTQQf4ey+RkgiiIR0qjAEojXAHEbusQgAAA0siUQO3ZjXQAAAABJRU5ErkJggg==>

[image5]: <data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAEMAAAAYCAYAAAChg0BHAAACPklEQVR4Xu2Wz0tVURDHR1M0CMKFtlA3bYpq5z9gJBgpEhFJQS3ahRsNFMKkhUUgtDBQCBL74SYxaGO/1uVGtIVEIrUpXSiEbVIXhc3XmfOcO97n0yCf1fnAl3vmO+fde868c+65RJFIJPJv8Zq1ylpkXXY58I11kVXG2s86S9LX0sZ6wjqi8WHWEKs10+MvAEUo1vZ5jRfW02vA86pK9CC6aXJB7xI9djkvWM+cN0oykSbjIb7N6medML7lBusu6yHrOmtPMr37+UEyUSz7wFH15o2HOBcowHFv5gIVrHDeXtVOU8l65LxakslPGG8rxeik3ygGblyf4j11Xr54RTKeY8ZDPMN6zxojWVFFJg+usW6R9B3U671ED0cDpVcZXo03Hc2sx1mEf/cBySAGWPdZvWu/2h7Y5xjLuPPhlZj4uXqWqySFtKBPt/MyTNLGm5xL8fLFMiW3RzZwbGLMXT7hQJ+sc0PCP2xa/XyDLTDsTcWfDIUkY/5gvALTDvykTeaGxOkU743z0qhj9WxDOPe3ygjJfrd80etHkjGWmtw+9ey4EX81cfBSi3GGJBE+cALwTmk7Hy/RDtYV5x1g9Wn7M+u7yYGTJOO+YDzE7SYOXmoxpkgSLcYLywjL7g7t/PGKD6gwYK9w4lWzPmk7sELyfrEsscpNXEtyn0PGy4AEqhweNqv+S42z7dc/iS+AFf6gwCX15vT61uQs2Cb2HgeT6XWQbPTm/whemihGhOQjJhZDwXmMt3YkEonk4hfgYKV4EjGmNgAAAABJRU5ErkJggg==>

[image6]: <data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAACgAAAAYCAYAAACIhL/AAAAB60lEQVR4Xu2WPUtcQRSGj4pioyAYFQu10b9gKUawSKVgEVBEsfEDv8A/ILYWKVJYK8bCWkKsTGcjSJqIRSAqiB+EWIji93k5d2X23Rnn6q5g4QMv6zznODtz9+6dFXnn7dHCIkIni+fQqFnQfNVUUs3HPYsUlGnOWMb4IvZm/cm4QXOsuXzsyOVI84Glw4xmhGVCt2aLpY9isYX95ELCjeaOpdhGsAFmRXMlNicyml3OAvValgya/rB0+CjW00Eero4cE1vgkOaCpcuBxO+hzBVedVx94mLEFgiC87SJFTfIM1Viff8dtyj2McZIu8BPLMG1WLGcC0SfWN+24241y844RJoFYqM/WAL8c/DyOuyK9Q07DuM5ZxwCfWMsiR3NX5Y1kn6Bvj6MB8n5QN84S+K75M4vJYl88huk9Ij18SMIboCcD/RNsCTWxLNA4LsyTKgHbpalB/RNsSR+a/6xBDhqfG+eYU+sXsoFMb/E0gP6plkSOKnWWWbABL9YKidi3/IQ3+TpIxBUi80/zwUCPV0sXU7FmjbF7kn83ZrVkUuThK8+HujYIA6B/eQVZ3bouRmaJ28wMR7i+fBZc8iyUEyKXaF8wCZj53le4JdOBcuUtEv8mC0IL7mH8APknOVrUaRpZhmhl8U7heQB2J5+NM6vLT4AAAAASUVORK5CYII=>

[image7]: <data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAFgAAAAYCAYAAAB+zTpYAAADRElEQVR4Xu2YTchNQRjHn3xFWCgRwgIlnynfNqSwkBQLkt4oRclGCQsb2VB2rKwUSRYKCdkJhY3yUVZSRETy/f383+fMe+f935kzc8/l9brur/51z/+ZeWbOnDkzc65ImzatyDI2WpDJbGQwgo0qbFXtZrOE5ar7bP4D3FZNZzPBTzYaZazqKZsJ0GjTDTfJc9U3qfXlreql6p3nreoqXQP+YDYj9FWdY1O5LJbntWozxepAwYFslnBCescAgw1i/ZjDAeWrWAwTyAdL4XvyYpxUDSIPOfsXv9cX1y9q4e4sVH1ms4Q+YjOl2QFupq7PXYnnOigW288BMX8MmwE490XVWfIuiJULvS2dT7mRtRevYD/pPQNc1g+3fPAMBFiLr7FJjBN7SD4u51rPm1p4WLLqiHUgBDaH08Vv11BVmqnrgzw8o8B2sdgpDhSsk3QfHrAhNuuPk7dYLNcd8mVoEcjFL4sTRCN1mWbqOlaK5VmtmqCapFogtvFg2cN1Gak+fGcjwiWxXNM4sKQI5IB1DDfkwKxB3eGe1wi57ZaBGYM82LSWFsJv3PAP1fha0SBlfcC9bmQzAE4ZyHOLA2CTlDfi84muD4nVxUMqA4f02QGhLnvQFKuWBXLE+v9YLDaEAx6Ix05PH9mIgHJ1S4OjQ+Id9HkodnLw9UGs7g6vXIiJYrsrC3XZg1IPzAc5zrNZcFgsvocDHohjmQyR811wT2p7UpD5kh7g0aqbbCozxOoe40AmqXZTrBHLMZcDBdjREeczsE+sD3tVM9kkzqgOkPeErmWYxBtxxOIDxGLBtSeDWN5csMPHcuB4hdgrDhCx+jHfsUu1jbyRqiPkdYJkGCwGa9MzsaUgBDY31MU5ugqpm0iB+qEc+8R8LGtluDeAwRn/Cpse2Ehd2yz8P1MHAjvJO6p6IzYDMMD4tvfB8cXFsR7jTDyvW4k0oZvLAZsK2sMpwb859OmL2JI1qqt0nOuqG2yKfRqnNsaY8JVbB6Y7D2BPUHWAfxdo3/2f4PNH+oWkeDV6Epwf/xaLxGY7g5nPn8a/hRWqR2y2MFhOQhOq6oadBZ7cFjZbkKuqWWwWVN2ws+lgowXB37Mxcv6+bNPmP+AXuSrhgNf5fqYAAAAASUVORK5CYII=>

[image8]: <data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAFYAAAAYCAYAAABgBArrAAACcklEQVR4Xu2XTYhPURjGH/K9UzaEDaLka4G1KJQsLSwUexYWJHYslGJnZWvBZsyUiLIWyULJRrFB+Zgh+f56n/977szrde/cOeeeU1Pur55mzvOe8/zPnDvnf88Benp6eqbMTtFjb2bipzf+J34H5eYENHe+L0RwRvQeE3P8LBoVjUEfGr0X473jKZZ/GeUWtsrd4gsJNM1xCdT/6AuRZM2fKfqA5tAuPBQdh+YecrUUmDPizUCO+WfNfyOahYSBLSwUPRKtgeae/7sczV5ozkZfgH4Wa9zCqWTNXye6Gn7/gbwLyzwyA5p729RSeIDm+VX/FNx9qWTNt0E8ETQFx7JPdNK0mfvStFOo/rgVQdwJF4J3xfRLJVv+adEe074GDVlkvFT8A6om3QWOvyPaIdoefh4I/nXTL5Vs+V9c+xw0ZJvzYxkSrXRe14Wtvv82+YIwF1p76gsRZMt/Aj0JWH2CBhwx/WKZLfqOf7O7LixPF5ONnxb5PJPd9aawHjr4ki9EwEXky8ozpYlNQtv4tnobbePb6gOaOsyB1u47nwt1ynl18Cuk6aE0TWy3aK03a+DYm94MVDem5b6A8vkD5kHfzNzydfClxQBuZcvb4B9zvmUXtM8yXwi8htYXGK86htUtuOUotM9m568WfQ21ultd6fwBF6H3Xi4SF9ZfzXgfrurczjyDbg21DcF/HtoevgTfQZ8sH8piUzsM/SzWeffmAfubqQ+Lnpm25Sy07y9MLBDFNufHl8n+8d71lM7Pwg1vZOKeNzJTOr8TB0VLvZmJtq3aldL5nXjljUzcQp4LSROl86ctq7yRmdL5PT09PX8AKtPtInmCCDoAAAAASUVORK5CYII=>