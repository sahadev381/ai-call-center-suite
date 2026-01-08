"""
AI Call Center - FastAPI Backend with ARI Bridge
Handles incoming calls from FreePBX via Asterisk REST Interface
"""
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import asyncio
import aiohttp
import json
import logging
from typing import Optional, Dict, Any
import os
from datetime import datetime

from database import Database
from ai_engine import AIEngine
from audio_processor import AudioProcessor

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

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown events"""
    # Startup
    logger.info("Starting AI Call Center Backend...")
    await db.connect()
    await start_ari_websocket()
    yield
    # Shutdown
    logger.info("Shutting down AI Call Center Backend...")
    await db.disconnect()

app = FastAPI(title="AI Call Center", version="1.0.0", lifespan=lifespan)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

async def start_ari_websocket():
    """Start WebSocket connection to Asterisk ARI"""
    asyncio.create_task(ari_event_handler())

async def ari_event_handler():
    """Handle ARI events from Asterisk"""
    while True:
        try:
            auth = aiohttp.BasicAuth(ARI_USERNAME, ARI_PASSWORD)
            ws_url = f"{ARI_URL}/events?app={ARI_APP_NAME}&subscribeAll=true"
            
            async with aiohttp.ClientSession() as session:
                async with session.ws_connect(ws_url, auth=auth) as ws:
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
            await asyncio.sleep(5)  # Reconnect after 5 seconds

async def handle_ari_event(event: Dict[str, Any]):
    """Process ARI events"""
    event_type = event.get("type")
    
    if event_type == "StasisStart":
        # New call arrived
        channel = event["channel"]
        call_id = channel["id"]
        caller_id = channel.get("caller", {}).get("number", "Unknown")
        
        logger.info(f"New call from {caller_id} - Channel: {call_id}")
        
        # Initialize call session
        active_calls[call_id] = {
            "channel_id": call_id,
            "caller_id": caller_id,
            "start_time": datetime.utcnow().isoformat(),
            "status": "active"
        }
        
        # Answer the call
        await answer_call(call_id)
        
        # Start AI conversation
        await start_ai_conversation(call_id, caller_id)
        
    elif event_type == "StasisEnd":
        # Call ended
        channel_id = event["channel"]["id"]
        if channel_id in active_calls:
            logger.info(f"Call ended: {channel_id}")
            del active_calls[channel_id]
            
    elif event_type == "ChannelDtmfReceived":
        # DTMF tone received
        channel_id = event["channel"]["id"]
        digit = event.get("digit")
        logger.info(f"DTMF received on {channel_id}: {digit}")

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
        # Query Radius database for user info
        user_info = await db.get_user_by_phone(caller_id)
        
        # Prepare AI context
        if user_info:
            # Existing user
            greeting = (
                f"Namaste {user_info['name']}, I see your {user_info['plan']} "
                f"is {user_info['status']}. How can I help with your support?"
            )
            context = {
                "user_type": "existing",
                "user_info": user_info
            }
        else:
            # New lead
            greeting = (
                "Welcome to our ISP. It seems you are new. "
                "Would you like to check our plans?"
            )
            context = {
                "user_type": "new_lead",
                "user_info": None
            }
        
        # Store context
        active_calls[channel_id]["context"] = context
        
        # Play greeting via TTS
        await play_tts(channel_id, greeting)
        
        # Start listening for user input
        await start_audio_bridge(channel_id)
        
    except Exception as e:
        logger.error(f"Error starting AI conversation: {e}")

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

@app.websocket("/ws/audio/{channel_id}")
async def websocket_audio_endpoint(websocket: WebSocket, channel_id: str):
    """WebSocket endpoint for real-time audio streaming"""
    await websocket.accept()
    logger.info(f"Audio WebSocket connected for channel: {channel_id}")
    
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
            
            # Add to buffer
            audio_buffer.append(data)
            buffer_duration += len(data) / (16000 * 2)  # 16kHz, 16-bit
            
            # Process when buffer reaches target
            if buffer_duration >= target_buffer:
                # Convert audio to format for STT
                combined_audio = b''.join(audio_buffer)
                
                # Transcribe speech to text
                transcript = await audio_processor.speech_to_text(combined_audio)
                
                if transcript:
                    logger.info(f"User said: {transcript}")
                    
                    # Process with AI engine
                    response = await ai_engine.process_conversation(
                        channel_id=channel_id,
                        user_message=transcript,
                        context=call_context.get("context", {})
                    )
                    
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
        await websocket.close()

async def handle_function_call(channel_id: str, function_call: Dict[str, Any], context: Dict[str, Any]):
    """Execute AI function calls"""
    function_name = function_call.get("name")
    arguments = function_call.get("arguments", {})
    
    logger.info(f"Executing function: {function_name} with args: {arguments}")
    
    try:
        if function_name == "create_ticket":
            # Create support ticket
            ticket_id = await db.create_ticket(
                caller_id=context.get("caller_id"),
                issue=arguments.get("issue"),
                description=arguments.get("description"),
                priority=arguments.get("priority", "medium")
            )
            response = f"I've created ticket number {ticket_id} for your issue. Our team will resolve it shortly."
            
        elif function_name == "create_lead":
            # Create new lead
            lead_id = await db.create_lead(
                name=arguments.get("name"),
                phone=context.get("caller_id"),
                address=arguments.get("address"),
                interested_plan=arguments.get("plan")
            )
            response = f"Thank you! I've registered your interest. Our sales team will contact you soon."
            
        elif function_name == "check_billing":
            # Fetch billing information
            billing_info = await db.get_billing_info(context.get("caller_id"))
            if billing_info:
                response = f"Your last bill was {billing_info['amount']} on {billing_info['date']}. Next due date is {billing_info['next_due']}."
            else:
                response = "I couldn't find billing information. Let me connect you to our accounts team."
                
        elif function_name == "schedule_appointment":
            # Schedule technician visit
            appointment_id = await db.create_appointment(
                caller_id=context.get("caller_id"),
                date=arguments.get("date"),
                time_slot=arguments.get("time_slot"),
                purpose=arguments.get("purpose")
            )
            response = f"I've scheduled your appointment for {arguments.get('date')} at {arguments.get('time_slot')}."
            
        else:
            response = "I'm processing your request. Please hold."
        
        # Send response via TTS
        await play_tts(channel_id, response)
        
    except Exception as e:
        logger.error(f"Error executing function {function_name}: {e}")
        await play_tts(channel_id, "I encountered an error. Let me connect you to a human agent.")

@app.get("/")
async def root():
    """API health check"""
    return {
        "status": "online",
        "service": "AI Call Center",
        "active_calls": len(active_calls)
    }

@app.get("/calls/active")
async def get_active_calls():
    """Get list of active calls"""
    return {"active_calls": list(active_calls.values())}

@app.post("/calls/{channel_id}/hangup")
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
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
