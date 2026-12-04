"""
AI Engine - OpenAI GPT-4 with Function Calling
"""
from openai import AsyncOpenAI
import logging
from typing import Dict, Any, Optional, List
import json

logger = logging.getLogger(__name__)

class AIEngine:
    def __init__(self):
        self.model = "gpt-4o"
        self.conversations = {}  # Store conversation history per channel
        
        # Define available functions for AI
        self.functions = [
            {
                "name": "create_ticket",
                "description": "Create a support ticket when customer reports an issue like slow internet, connection problems, or service outage",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "issue": {
                            "type": "string",
                            "description": "Brief title of the issue (e.g., 'Slow Internet', 'No Connection')"
                        },
                        "description": {
                            "type": "string",
                            "description": "Detailed description of the problem"
                        },
                        "priority": {
                            "type": "string",
                            "enum": ["low", "medium", "high", "critical"],
                            "description": "Priority level based on issue severity"
                        }
                    },
                    "required": ["issue", "description"]
                }
            },
            {
                "name": "create_lead",
                "description": "Register a new potential customer who wants to know about plans or get a new connection",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Customer's full name"
                        },
                        "address": {
                            "type": "string",
                            "description": "Full installation address"
                        },
                        "plan": {
                            "type": "string",
                            "description": "Interested plan or speed requirement"
                        }
                    },
                    "required": ["name", "address"]
                }
            },
            {
                "name": "check_billing",
                "description": "Direct the caller to the accounts team for identity verification before discussing billing",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query_type": {
                            "type": "string",
                            "enum": ["last_bill", "due_date", "payment_history"],
                            "description": "Type of billing information requested"
                        }
                    }
                }
            },
            {
                "name": "schedule_appointment",
                "description": "Schedule a technician visit for installation, repair, or maintenance",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "date": {
                            "type": "string",
                            "description": "Preferred date in YYYY-MM-DD format"
                        },
                        "time_slot": {
                            "type": "string",
                            "enum": ["morning", "afternoon", "evening"],
                            "description": "Preferred time slot"
                        },
                        "purpose": {
                            "type": "string",
                            "description": "Purpose of visit (installation, repair, etc.)"
                        }
                    },
                    "required": ["date", "time_slot", "purpose"]
                }
            }
        ]
    
    async def process_conversation(
        self, 
        channel_id: str, 
        user_message: str, 
        context: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Process user message with GPT-4 and return response with potential function calls
        """
        try:
            # Initialize conversation history if new
            if channel_id not in self.conversations:
                self.conversations[channel_id] = []
                
                # Caller ID is unverified: do not inject customer records or
                # disclose whether the caller matched an account.
                system_prompt = """You are a helpful AI assistant for an ISP call center.
The caller's identity is not verified. Do not assume whether they are an existing customer.
Do not disclose customer account information or infer identity from caller ID.
Help with technical support and explain general services without inventing plan details.
For billing and account questions, direct callers to the accounts team for identity verification.
Never invent or disclose billing details. Keep responses friendly and concise.
When the caller requests support, create a ticket with their details.
When the caller asks to be contacted about a new service, create a lead with their details.
When the caller requests a technician visit, schedule an appointment.
"""

                self.conversations[channel_id].append({
                    "role": "system",
                    "content": system_prompt
                })
            
            # Add user message to history
            self.conversations[channel_id].append({
                "role": "user",
                "content": user_message
            })
            
            # Call OpenAI API with function calling
            async with AsyncOpenAI() as client:
                response = await client.chat.completions.create(
                    model=self.model,
                    messages=self.conversations[channel_id],
                    functions=self.functions,
                    function_call="auto",
                    temperature=0.7,
                    max_tokens=150
                )

            message = response.choices[0].message.model_dump(exclude_none=True)
            
            # Check if AI wants to call a function
            if message.get("function_call"):
                function_call = message["function_call"]
                function_name = function_call["name"]
                function_args = json.loads(function_call["arguments"])
                
                logger.info("AI requested function: %s", function_name)
                
                # Add function call to history
                self.conversations[channel_id].append({
                    "role": "assistant",
                    "content": None,
                    "function_call": {
                        "name": function_name,
                        "arguments": function_call["arguments"]
                    }
                })
                
                return {
                    "message": None,
                    "function_call": {
                        "name": function_name,
                        "arguments": function_args
                    }
                }
            
            # Regular text response
            assistant_message = message["content"]
            
            # Add to history
            self.conversations[channel_id].append({
                "role": "assistant",
                "content": assistant_message
            })
            
            self._trim_conversation(channel_id)
            
            return {
                "message": assistant_message,
                "function_call": None
            }
            
        except Exception as e:
            logger.error(f"Error in AI conversation: {e}")
            return {
                "message": "I apologize, I'm having trouble processing that. Please contact support for help.",
                "function_call": None
            }
    
    async def text_to_speech(self, text: str) -> bytes:
        """
        Convert text to speech using OpenAI TTS or ElevenLabs
        Returns audio bytes in WAV format
        """
        try:
            # Use OpenAI TTS (you can also use ElevenLabs)
            async with AsyncOpenAI() as client:
                response = await client.audio.speech.create(
                    model="tts-1",
                    voice="nova",
                    input=text,
                    response_format="wav"
                )
            
            return response.content
            
        except Exception as e:
            logger.error(f"Error in TTS: {e}")
            return b""
    
    def _trim_conversation(self, channel_id: str):
        history = self.conversations.get(channel_id)
        if history and len(history) > 21:
            recent = history[-20:]
            # Never leave a function result without its preceding function call.
            if recent[0].get("role") == "function":
                recent = recent[1:]
            self.conversations[channel_id] = [history[0]] + recent

    def record_function_result(self, channel_id: str, function_name: str, result: str):
        """Complete a pending function call without recreating ended sessions."""
        history = self.conversations.get(channel_id)
        if not history:
            return
        last = history[-1]
        if last.get("role") != "assistant" or last.get("function_call", {}).get("name") != function_name:
            return
        history.append({"role": "function", "name": function_name, "content": result})
        self._trim_conversation(channel_id)

    def clear_conversation(self, channel_id: str):
        """Clear conversation history for a channel"""
        if channel_id in self.conversations:
            del self.conversations[channel_id]
