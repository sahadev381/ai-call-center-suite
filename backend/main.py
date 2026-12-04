"""
AI Call Center - FastAPI Backend with ARI Bridge
Handles incoming calls from FreePBX via Asterisk REST Interface
"""
from fastapi import Depends, FastAPI, Request, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import asyncio
import hmac
import aiohttp
import json
import logging
from typing import Optional, Dict, Any
import os
from datetime import datetime

from database import Database
from ai_engine import AIEngine
from audio_processor import AudioProcessor
from action_validation import validate_action

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Configuration
ARI_URL = os.getenv("ARI_URL", "http://localhost:8088/ari")
ARI_USERNAME = os.getenv("ARI_USERNAME", "asterisk")
ARI_PASSWORD = os.getenv("ARI_PASSWORD", "asterisk")
ARI_APP_NAME = os.getenv("ARI_APP_NAME", "ai-call-center")

# Global instances
db = Database()
ai_engine = AIEngine()
audio_processor = AudioProcessor()

# Active calls tracking
active_calls: Dict[str, Dict[str, Any]] = {}
# Tasks are tracked separately from active calls so shutdown can await cancellation.
call_startup_tasks: Dict[str, asyncio.Task] = {}
all_startup_tasks: set[asyncio.Task] = set()
ari_connected = False

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    logger.info("Starting AI Call Center Backend...")
    await db.connect()
    ari_task = None
    try:
        ari_task = await start_ari_websocket()
        yield
    finally:
        logger.info("Shutting down AI Call Center Backend...")
        try:
            if ari_task is not None:
                ari_task.cancel()
                try:
                    await ari_task
                except asyncio.CancelledError:
                    pass
        finally:
            try:
                tasks = list(all_startup_tasks)
                for task in tasks:
                    task.cancel()
                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)
                for channel_id in list(active_calls):
                    ai_engine.clear_conversation(channel_id)
                active_calls.clear()
            finally:
                await db.disconnect()

app = FastAPI(title="AI Call Center", version="1.0.0", lifespan=lifespan)

# Cross-origin access is opt-in. Same-origin requests do not require CORS.
# CORS is not authentication and does not restrict non-browser clients or WebSockets.
def parse_cors_origins(value: str) -> list[str]:
    origins = [origin.strip() for origin in value.split(",") if origin.strip()]
    if "*" in origins:
        raise ValueError("CORS_ORIGINS must contain explicit origins, not '*'")
    return origins

cors_origins = parse_cors_origins(os.getenv("CORS_ORIGINS", ""))
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

async def start_ari_websocket():
    """Start WebSocket connection to Asterisk ARI"""
    return asyncio.create_task(ari_event_handler())

async def ari_event_handler():
    """Handle ARI events from Asterisk"""
    global ari_connected
    while True:
        try:
            auth = aiohttp.BasicAuth(ARI_USERNAME, ARI_PASSWORD)
            ws_url = f"{ARI_URL}/events?app={ARI_APP_NAME}&subscribeAll=true"
            
            async with aiohttp.ClientSession() as session:
                async with session.ws_connect(ws_url, auth=auth) as ws:
                    ari_connected = True
                    logger.info(f"Connected to ARI WebSocket: {ws_url}")
                    
                    async for msg in ws:
                        if msg.type == aiohttp.WSMsgType.TEXT:
                            event = json.loads(msg.data)
                            await handle_ari_event(event)
                        elif msg.type == aiohttp.WSMsgType.ERROR:
                            logger.error(f"WebSocket error: {ws.exception()}")
                            break
                            
        except Exception as e:
            logger.error(f"ARI WebSocket error: {e}")
        finally:
            ari_connected = False
        # Delay after errors and normal disconnects to avoid a tight reconnect loop.
        await asyncio.sleep(5)

async def initialize_call(call_id: str, caller_id: str, session: Dict[str, Any]):
    """Run slow call setup without blocking the ARI event reader."""
    try:
        await answer_call(call_id)
        if active_calls.get(call_id) is session:
            await start_ai_conversation(call_id, caller_id)
    except Exception:
        logger.exception("Call setup failed for channel %s", call_id)


def track_call_startup(call_id: str, caller_id: str, session: Dict[str, Any]):
    task = asyncio.create_task(initialize_call(call_id, caller_id, session))
    call_startup_tasks[call_id] = task
    all_startup_tasks.add(task)

    def remove_task(finished):
        all_startup_tasks.discard(finished)
        if call_startup_tasks.get(call_id) is finished:
            call_startup_tasks.pop(call_id, None)

    task.add_done_callback(remove_task)


async def handle_ari_event(event: Dict[str, Any]):
    """Process ARI events"""
    event_type = event.get("type")
    
    if event_type == "StasisStart":
        # New call arrived
        channel = event["channel"]
        call_id = channel["id"]
        caller_id = channel.get("caller", {}).get("number", "Unknown")
        
        if call_id in active_calls:
            logger.warning("Ignoring duplicate start event for channel %s", call_id)
            return
        logger.info("New call received - Channel: %s", call_id)
        
        # Initialize call session
        active_calls[call_id] = {
            "channel_id": call_id,
            "caller_id": caller_id,
            "start_time": datetime.utcnow().isoformat(),
            "status": "active"
        }
        
        track_call_startup(call_id, caller_id, active_calls[call_id])
        
    elif event_type == "StasisEnd":
        # Call ended
        channel_id = event["channel"]["id"]
        if channel_id in active_calls:
            logger.info(f"Call ended: {channel_id}")
            del active_calls[channel_id]
        ai_engine.clear_conversation(channel_id)
        task = call_startup_tasks.pop(channel_id, None)
        if task is not None:
            task.cancel()
            
    elif event_type == "ChannelDtmfReceived":
        # DTMF tone received
        channel_id = event["channel"]["id"]
        # DTMF can contain PINs or payment information; never log the digit.
        logger.info("DTMF received on %s", channel_id)

async def answer_call(channel_id: str):
    """Answer incoming call via ARI"""
    try:
        auth = aiohttp.BasicAuth(ARI_USERNAME, ARI_PASSWORD)
        url = f"{ARI_URL}/channels/{channel_id}/answer"
        
        async with aiohttp.ClientSession() as session:
            async with session.post(url, auth=auth) as response:
                if response.status == 204:
                    logger.info(f"Call answered: {channel_id}")
                else:
                    logger.error(f"Failed to answer call: {response.status}")
    except Exception as e:
        logger.error(f"Error answering call: {e}")

async def start_ai_conversation(channel_id: str, caller_id: str):
    """Initialize AI conversation for the call"""
    try:
        # A phone number does not verify ownership of a customer account.
        # Do not look up or infer a caller's account before greeting them.
        greeting = "Namaste, welcome to our ISP support. How can I help you today?"

        # Play greeting via TTS
        await play_tts(channel_id, greeting)
        
        # Start listening for user input
        await start_audio_bridge(channel_id)
        
    except Exception as e:
        logger.error("Error starting AI conversation (%s)", type(e).__name__)
        if channel_id in active_calls:
            await play_tts(channel_id, "Sorry, I cannot start your request right now. Please contact support.")

async def play_tts(channel_id: str, text: str):
    """Convert text to speech and play to channel"""
    try:
        # Generate audio using AI engine
        audio_data = await ai_engine.text_to_speech(text)
        
        # Create external media channel for audio playback
        auth = aiohttp.BasicAuth(ARI_USERNAME, ARI_PASSWORD)
        url = f"{ARI_URL}/channels/{channel_id}/play"
        
        # In production, save audio to accessible location and use media URI
        # For now, we'll use a placeholder
        payload = {
            "media": f"sound:custom/ai-response-{channel_id}"
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, auth=auth) as response:
                if response.status in [200, 201]:
                    logger.info(f"Playing TTS on {channel_id}")
                else:
                    logger.error(f"Failed to play TTS: {response.status}")
                    
    except Exception as e:
        logger.error(f"Error playing TTS: {e}")

async def start_audio_bridge(channel_id: str):
    """Create external media channel for real-time audio streaming"""
    try:
        auth = aiohttp.BasicAuth(ARI_USERNAME, ARI_PASSWORD)
        url = f"{ARI_URL}/channels/externalMedia"
        
        # External media connects to our WebSocket endpoint
        external_host = os.getenv("EXTERNAL_HOST", "localhost:8000")
        payload = {
            "app": ARI_APP_NAME,
            "external_host": f"{external_host}/ws/audio/{channel_id}",
            "format": "slin16",  # 16-bit signed linear, 16kHz
            "channelId": channel_id
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload, auth=auth) as response:
                if response.status in [200, 201]:
                    logger.info(f"Audio bridge created for {channel_id}")
                else:
                    logger.error(f"Failed to create audio bridge: {response.status}")
                    
    except Exception as e:
        logger.error(f"Error creating audio bridge: {e}")

MAX_AUDIO_FRAME_BYTES = 32000  # One second of 16 kHz, 16-bit mono PCM.


def authorized_audio_request(websocket: WebSocket, channel_id: str) -> bool:
    """Fail closed unless an active call and a configured bearer token match."""
    expected = os.getenv("AUDIO_WS_TOKEN", "")
    if len(expected.encode("utf-8")) < 32 or channel_id not in active_calls:
        return False
    auth = websocket.headers.get("authorization", "")
    scheme, separator, supplied = auth.partition(" ")
    if not separator or scheme.lower() != "bearer" or not supplied:
        return False
    return hmac.compare_digest(expected.encode("utf-8"), supplied.encode("utf-8"))


@app.websocket("/ws/audio/{channel_id}")
async def websocket_audio_endpoint(websocket: WebSocket, channel_id: str):
    """Receive audio only from an authenticated media adapter for an active call."""
    if not authorized_audio_request(websocket, channel_id):
        await websocket.close(code=1008)
        return
    await websocket.accept()
    logger.info(f"Audio WebSocket connected for channel: {channel_id}")
    close_code = 1000
    
    try:
        # Get call context
        call_context = active_calls.get(channel_id, {})
        
        # Initialize audio buffer
        audio_buffer = []
        buffer_duration = 0.0  # seconds
        target_buffer = 0.5  # 500ms buffer for STT
        
        while True:
            # Receive audio data from Asterisk
            data = await websocket.receive_bytes()
            if channel_id not in active_calls:
                break
            if not data:
                continue
            if len(data) > MAX_AUDIO_FRAME_BYTES:
                logger.warning("Oversized audio frame rejected")
                close_code = 1009
                break
            
            # Add to buffer
            audio_buffer.append(data)
            buffer_duration += len(data) / (16000 * 2)  # 16kHz, 16-bit
            
            # Process when buffer reaches target
            if buffer_duration >= target_buffer:
                # Convert audio to format for STT
                combined_audio = b''.join(audio_buffer)
                
                # Transcribe speech to text
                transcript = await audio_processor.speech_to_text(combined_audio)
                if channel_id not in active_calls:
                    break
                
                if transcript:
                    logger.info("Speech transcribed for channel %s", channel_id)
                    
                    # Process with AI engine
                    response = await ai_engine.process_conversation(
                        channel_id=channel_id,
                        user_message=transcript,
                        context={}  # Caller identity has not been verified.
                    )
                    if channel_id not in active_calls:
                        break
                    
                    # Handle function calls if needed
                    if response.get("function_call"):
                        await handle_function_call(
                            channel_id,
                            response["function_call"],
                            call_context
                        )
                    
                    # Send TTS response back
                    if response.get("message"):
                        await play_tts(channel_id, response["message"])
                
                # Clear buffer
                audio_buffer = []
                buffer_duration = 0.0
                
    except WebSocketDisconnect:
        logger.info(f"Audio WebSocket disconnected: {channel_id}")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
    finally:
        await websocket.close(code=close_code)

async def handle_function_call(channel_id: str, function_call: Dict[str, Any], context: Dict[str, Any]):
    """Execute AI function calls"""
    function_name = function_call.get("name")
    arguments = function_call.get("arguments", {})
    
    logger.info("Executing AI function: %s", function_name)
    
    try:
        arguments = validate_action(function_name, arguments, context.get("caller_id"))
        caller_id = context["caller_id"].strip()
        if function_name == "create_ticket":
            # Create support ticket
            ticket_id = await db.create_ticket(
                caller_id=caller_id,
                issue=arguments.get("issue"),
                description=arguments.get("description"),
                priority=arguments.get("priority", "medium")
            )
            if not ticket_id or ticket_id == "ERROR":
                raise RuntimeError("Ticket creation failed")
            response = f"I've created ticket number {ticket_id} for your issue. Our team will resolve it shortly."
            
        elif function_name == "create_lead":
            # Create new lead
            lead_id = await db.create_lead(
                name=arguments.get("name"),
                phone=caller_id,
                address=arguments.get("address"),
                interested_plan=arguments.get("plan")
            )
            if not lead_id:
                raise RuntimeError("Lead creation failed")
            response = "Thank you! I've registered your interest. Our sales team will contact you soon."
            
        elif function_name == "check_billing":
            # Caller ID can be spoofed and is not proof of account ownership.
            # Do not query or disclose billing information without a verified identity.
            response = "For billing information, please contact our accounts team to verify your identity."
                
        elif function_name == "schedule_appointment":
            # Schedule technician visit
            appointment_id = await db.create_appointment(
                caller_id=caller_id,
                date=arguments.get("date"),
                time_slot=arguments.get("time_slot"),
                purpose=arguments.get("purpose")
            )
            if not appointment_id:
                raise RuntimeError("Appointment creation failed")
            response = f"I've scheduled your appointment for {arguments.get('date')} at {arguments.get('time_slot')}."
            
        else:
            response = "I'm processing your request. Please hold."
        
    except Exception as e:
        # Validation errors can include private customer data; log only the type.
        logger.error("Error executing AI function (%s)", type(e).__name__)
        response = "I encountered an error. Please contact support for help."

    # A call may end while an action is running; do not recreate its history.
    ai_engine.record_function_result(channel_id, function_name, response)
    if channel_id in active_calls:
        await play_tts(channel_id, response)

@app.get("/health/live")
async def liveness():
    """Process liveness only; this does not check dependencies."""
    return {"status": "alive"}


@app.get("/health/ready")
async def readiness():
    """Check database connectivity and this worker's ARI connection."""
    try:
        await asyncio.wait_for(db.check_connections(), timeout=2.0)
        database_ready = True
    except Exception:
        database_ready = False
    ready = database_ready and ari_connected
    return JSONResponse(
        status_code=200 if ready else 503,
        content={"status": "ready" if ready else "not_ready",
                 "database": "ok" if database_ready else "unavailable",
                 "ari": "connected" if ari_connected else "disconnected"},
    )


def require_operator(request: Request):
    """Shared operator credential; fail closed if it is not configured."""
    expected = os.getenv("OPERATOR_API_TOKEN", "")
    if len(expected.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Operator access is not configured")
    authorization = request.headers.get("authorization", "")
    scheme, separator, supplied = authorization.partition(" ")
    if (not separator or scheme.lower() != "bearer" or not supplied or
            not hmac.compare_digest(expected.encode("utf-8"), supplied.encode("utf-8"))):
        raise HTTPException(status_code=401, detail="Unauthorized", headers={"WWW-Authenticate": "Bearer"})


@app.get("/", dependencies=[Depends(require_operator)])
async def root():
    """API health check"""
    return {
        "status": "online",
        "service": "AI Call Center",
        "active_calls": len(active_calls)
    }

@app.get("/calls/active", dependencies=[Depends(require_operator)])
async def get_active_calls():
    """Get list of active calls"""
    # Do not expose internal AI context or customer records to dashboard clients.
    fields = ("channel_id", "caller_id", "start_time", "status")
    return {"active_calls": [{field: call.get(field) for field in fields}
                             for call in active_calls.values()]}

@app.post("/calls/{channel_id}/hangup", dependencies=[Depends(require_operator)])
async def hangup_call(channel_id: str):
    """Manually hangup a call"""
    try:
        auth = aiohttp.BasicAuth(ARI_USERNAME, ARI_PASSWORD)
        url = f"{ARI_URL}/channels/{channel_id}"
        
        async with aiohttp.ClientSession() as session:
            async with session.delete(url, auth=auth) as response:
                if response.status == 204:
                    return {"status": "success", "message": "Call hung up"}
                else:
                    raise HTTPException(status_code=response.status, detail="Failed to hangup")
    except HTTPException:
        raise
    except Exception:
        logger.exception("Failed to hang up call")
        raise HTTPException(status_code=502, detail="Unable to reach telephony service")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
