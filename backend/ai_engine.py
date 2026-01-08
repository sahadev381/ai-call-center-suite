"""
AI Engine - OpenAI GPT-4 with Function Calling
"""
import openai
import os
import logging
from typing import Dict, Any, Optional, List
import json

logger = logging.getLogger(__name__)

# OpenAI API configuration
openai.api_key = os.getenv("OPENAI_API_KEY")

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
                "description": "Retrieve billing information, due dates, and payment status for the customer",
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
                
                # Add system prompt based on user type
                user_type = context.get("user_type", "new_lead")
                user_info = context.get("user_info", {})
                
                if user_type == "existing":
                    system_prompt = f"""You are a helpful AI assistant for an ISP call center in India. 
You are speaking with an existing customer:
- Name: {user_info.get('name')}
- Plan: {user_info.get('plan')}
- Status: {user_info.get('status')}

Your role:
1. Help with technical support issues (slow internet, connection problems)
2. Answer billing and account questions
3. Schedule technician appointments
4. Be polite and speak in a friendly, professional manner
5. Use "Namaste" for greetings
6. Keep responses concise and under 30 words

When customer reports an issue, create a ticket immediately.
When customer asks about billing, check their billing information.
When customer needs technician visit, schedule an appointment.
"""
                else:
                    system_prompt = """You are a helpful AI assistant for an ISP call center in India.
You are speaking with a potential new customer.

Your role:
1. Welcome them warmly with "Namaste"
2. Explain available internet plans (ask what speed they need)
3. Collect their name and address for follow-up
4. Register them as a lead
5. Keep responses friendly and concise (under 30 words)

When they show interest, create a lead with their details.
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
            response = await openai.ChatCompletion.acreate(
                model=self.model,
                messages=self.conversations[channel_id],
                functions=self.functions,
                function_call="auto",
                temperature=0.7,
                max_tokens=150
            )
            
            message = response.choices[0].message
            
            # Check if AI wants to call a function
            if message.get("function_call"):
                function_call = message["function_call"]
                function_name = function_call["name"]
                function_args = json.loads(function_call["arguments"])
                
                logger.info(f"AI requested function: {function_name} with args: {function_args}")
                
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
            
            # Trim history if too long (keep last 10 messages + system)
            if len(self.conversations[channel_id]) > 21:
                self.conversations[channel_id] = [
                    self.conversations[channel_id][0]  # Keep system prompt
                ] + self.conversations[channel_id][-20:]
            
            return {
                "message": assistant_message,
                "function_call": None
            }
            
        except Exception as e:
            logger.error(f"Error in AI conversation: {e}")
            return {
                "message": "I apologize, I'm having trouble processing that. Let me connect you to a human agent.",
                "function_call": None
            }
    
    async def text_to_speech(self, text: str) -> bytes:
        """
        Convert text to speech using OpenAI TTS or ElevenLabs
        Returns audio bytes in WAV format
        """
        try:
            # Use OpenAI TTS (you can also use ElevenLabs)
            response = await openai.Audio.acreate(
                model="tts-1",  # or "tts-1-hd" for higher quality
                voice="nova",   # alloy, echo, fable, onyx, nova, shimmer
                input=text,
                response_format="wav"
            )
            
            return response.content
            
        except Exception as e:
            logger.error(f"Error in TTS: {e}")
            return b""
    
    def clear_conversation(self, channel_id: str):
        """Clear conversation history for a channel"""
        if channel_id in self.conversations:
            del self.conversations[channel_id]
