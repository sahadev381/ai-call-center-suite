"""
Audio Processor - STT using Whisper
"""
from openai import AsyncOpenAI
import logging
from io import BytesIO

logger = logging.getLogger(__name__)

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
            # Keep customer audio in memory rather than leaving files on disk.
            wav_file = BytesIO(self.convert_to_wav(audio_data))
            wav_file.name = "audio.wav"
            async with AsyncOpenAI() as client:
                transcript = await client.audio.transcriptions.create(
                    model=self.whisper_model,
                    file=wav_file,
                    language="en"
                )
            text = transcript.text.strip()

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
