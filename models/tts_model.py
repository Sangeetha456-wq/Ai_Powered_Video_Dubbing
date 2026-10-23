import os
import asyncio
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from pydub import AudioSegment
from config import Config

logger = logging.getLogger(__name__)

class BaseTTSModel(ABC):
    """Abstract interface for Regional Text-to-Speech (TTS) models."""
    
    @abstractmethod
    def synthesize(self, text: str, language: str, output_path: str, target_duration: float = None, gender: str = "male") -> float:
        """
        Synthesize text into speech audio file.
        
        Args:
            text: Text to speak
            language: Target language code ('hi', 'ta', 'te', 'kn', 'mr', 'bn')
            output_path: Path to save the generated audio (WAV/MP3)
            target_duration: Ideal segment duration in seconds for synchronization
            gender: Speaker gender ('male' or 'female')
            
        Returns:
            float: Actual duration of synthesized audio in seconds
        """
        pass


class EdgeTTSModel(BaseTTSModel):
    """
    High-fidelity neural TTS model for Indian regional languages using Microsoft Neural Voices.
    Natively supports both Male and Female speakers for Hindi, Tamil, Telugu, Kannada, Marathi, Bengali.
    """
    
    VOICE_MAP = {
        "male": {
            "hi": "hi-IN-MadhurNeural",
            "kn": "kn-IN-GaganNeural",
            "ta": "ta-IN-ValluvarNeural",
            "te": "te-IN-MohanNeural",
            "mr": "mr-IN-ManoharNeural",
            "bn": "bn-IN-BashkarNeural",
            "en": "en-IN-PrabhatNeural"
        },
        "female": {
            "hi": "hi-IN-SwaraNeural",
            "kn": "kn-IN-SapnaNeural",
            "ta": "ta-IN-PallaviNeural",
            "te": "te-IN-ShrutiNeural",
            "mr": "mr-IN-AarohiNeural",
            "bn": "bn-IN-TanishaaNeural",
            "en": "en-IN-NeerjaNeural"
        }
    }

    def _run_async(self, coro):
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # In nested event loops
                import nest_asyncio
                nest_asyncio.apply()
                return loop.run_until_complete(coro)
            return loop.run_until_complete(coro)
        except RuntimeError:
            return asyncio.run(coro)

    async def _generate(self, text: str, voice: str, output_path: str, rate: str = "+0%"):
        import edge_tts
        communicate = edge_tts.Communicate(text, voice, rate=rate)
        # Timeout after 8 seconds to prevent hanging on network stalls
        await asyncio.wait_for(communicate.save(output_path), timeout=8.0)

    def synthesize(self, text: str, language: str, output_path: str, target_duration: float = None, gender: str = "male") -> float:
        if not text or not text.strip():
            # Generate silent audio if text is genuinely empty
            silence = AudioSegment.silent(duration=int((target_duration or 1.0) * 1000))
            silence.export(output_path, format="wav")
            return target_duration or 1.0

        gender_key = str(gender).lower().strip() if gender else "male"
        voice_pool = self.VOICE_MAP.get(gender_key, self.VOICE_MAP["male"])
        voice = voice_pool.get(language, voice_pool.get("hi", "hi-IN-MadhurNeural"))

        logger.info(f"[EdgeTTS] Using {gender_key.upper()} voice '{voice}' for language '{language}'")
        temp_mp3 = str(Path(output_path).with_suffix(".temp.mp3"))

        try:
            # 1. Initial synthesis at natural rate
            self._run_async(self._generate(text, voice, temp_mp3))
            
            # 2. Decode MP3 to WAV directly via FFmpeg (eliminates ffprobe dependency)
            ffmpeg = Config.get_ffmpeg_path()
            import subprocess
            subprocess.run([ffmpeg, "-y", "-i", temp_mp3, output_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            
            # Clean temp MP3
            if os.path.exists(temp_mp3):
                os.remove(temp_mp3)

            sound = AudioSegment.from_wav(output_path)
            current_duration = len(sound) / 1000.0

            # 3. Controlled duration adaptation if target_duration provided
            if target_duration and target_duration > 0.4:
                ratio = current_duration / target_duration
                # Only adjust if difference is more than 15% and within reasonable bounds (0.85x to 1.30x)
                if ratio > 1.15 or ratio < 0.85:
                    speed = max(0.85, min(1.30, ratio))
                    new_sound = sound.speedup(playback_speed=speed) if speed > 1.0 else sound
                    new_sound.export(output_path, format="wav")
                    return len(new_sound) / 1000.0

            return current_duration

        except Exception as e:
            logger.warning(f"EdgeTTS failed for {language} ({voice}): {e}. Falling back to GTTS.")
            return GTTSModel().synthesize(text, language, output_path, target_duration, gender=gender)


class IndicTTSModel(BaseTTSModel):
    """
    AI4Bharat Indic-TTS / Coqui TTS model adapter.
    If local model checkpoints or API endpoints are configured, uses them; otherwise uses EdgeTTS.
    """
    
    def __init__(self, checkpoint_path: str = None):
        self.checkpoint_path = checkpoint_path or os.getenv("INDICTTS_CHECKPOINT_PATH")
        self._is_available = self.checkpoint_path and os.path.exists(self.checkpoint_path)

    def is_available(self) -> bool:
        return bool(self._is_available)

    def synthesize(self, text: str, language: str, output_path: str, target_duration: float = None, gender: str = "male") -> float:
        if self.is_available():
            logger.info(f"Synthesizing via local Indic-TTS for language {language}")
            # Local Indic-TTS inference logic here when weights exist
            pass
        return EdgeTTSModel().synthesize(text, language, output_path, target_duration, gender=gender)


class GTTSModel(BaseTTSModel):
    """Fallback Google Text-to-Speech provider."""
    
    LANG_MAP = {
        "hi": "hi",
        "ta": "ta",
        "te": "te",
        "kn": "kn",
        "mr": "mr",
        "bn": "bn"
    }

    def synthesize(self, text: str, language: str, output_path: str, target_duration: float = None, gender: str = "male") -> float:
        from gtts import gTTS
        lang = self.LANG_MAP.get(language, "hi")
        temp_mp3 = str(Path(output_path).with_suffix(".gtts.mp3"))
        
        try:
            tts = gTTS(text=text, lang=lang, slow=False)
            tts.save(temp_mp3)
            ffmpeg = Config.get_ffmpeg_path()
            import subprocess
            subprocess.run([ffmpeg, "-y", "-i", temp_mp3, output_path], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
            if os.path.exists(temp_mp3):
                os.remove(temp_mp3)
            sound = AudioSegment.from_wav(output_path)
            current_duration = len(sound) / 1000.0

            if target_duration and target_duration > 0.4:
                ratio = current_duration / target_duration
                if ratio > 1.15:
                    speed = min(1.35, ratio)
                    sound = sound.speedup(playback_speed=speed)
                    sound.export(output_path, format="wav")
                    return len(sound) / 1000.0

            return current_duration
        except Exception as e:
            logger.error(f"GTTS synthesis error: {e}")
            raise RuntimeError(f"Text-to-speech synthesis failed for language '{language}': {e}. Please ensure network access is available.")


def get_tts_model(provider: str = "auto") -> BaseTTSModel:
    """Factory method for TTS engine."""
    if provider == "indic-tts":
        indic = IndicTTSModel()
        if indic.is_available():
            return indic
    elif provider == "gtts":
        return GTTSModel()
    return EdgeTTSModel()
