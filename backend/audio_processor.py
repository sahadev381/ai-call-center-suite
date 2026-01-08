"""
Audio Processor - STT using Whisper
"""
import openai
import os
import logging
from io import BytesIO
import tempfile

logger = logging.getLogger(__name__)

openai.api_key = os.getenv("OPENAI_API_KEY")

class AudioProcessor:
    def __init__(self):
        self.whisper_model = "whisper-1"
    
    async def speech_to_text(self, audio_data: bytes) -> str:
        """
        Convert speech to text using OpenAI Whisper
        
        Args:
            audio_data: Raw audio bytes in PCM format (16kHz, 16-bit)
        
        Returns:
            Transcribed text
        """
        try:
            # Whisper expects audio file, so we need to save temporarily
            # In production, consider using a more efficient approach
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_audio:
                # Write WAV header for 16kHz, 16-bit mono PCM
                import wave
                with wave.open(temp_audio.name, 'wb') as wav_file:
                    wav_file.setnchannels(1)  # Mono
                    wav_file.setsampwidth(2)  # 16-bit
                    wav_file.setframerate(16000)  # 16kHz
                    wav_file.writeframes(audio_data)
                
                # Transcribe with Whisper
                with open(temp_audio.name, 'rb') as audio_file:
                    transcript = await openai.Audio.atranscribe(
                        model=self.whisper_model,
                        file=audio_file,
                        language="en"  # or "hi" for Hindi, "auto" for detection
                    )
                
                # Clean up
                os.unlink(temp_audio.name)
                
                text = transcript.get("text", "").strip()
                
                # Filter out silence/noise
                if len(text) < 2:
                    return ""
                
                return text
                
        except Exception as e:
            logger.error(f"Error in speech-to-text: {e}")
            return ""
    
    def convert_to_wav(self, raw_audio: bytes, sample_rate: int = 16000) -> bytes:
        """
        Convert raw PCM audio to WAV format
        """
        import wave
        from io import BytesIO
        
        wav_buffer = BytesIO()
        with wave.open(wav_buffer, 'wb') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(sample_rate)
            wav_file.writeframes(raw_audio)
        
        return wav_buffer.getvalue()
