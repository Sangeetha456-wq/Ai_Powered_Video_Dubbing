import os
import json
import logging
from pathlib import Path
from models.whisper_model import get_asr_model
from config import Config

logger = logging.getLogger(__name__)

class TranscriptionService:
    """Manages English Speech-to-Text (ASR) transcription using Whisper."""

    def __init__(self, model_size: str = None):
        self.model_size = model_size or Config.WHISPER_MODEL_SIZE
        self.model = get_asr_model(self.model_size)

    def transcribe_audio(self, audio_path: str, job_id: str = None) -> dict:
        """
        Transcribe English speech and generate timestamped segments.
        
        Args:
            audio_path: Path to extracted WAV audio
            job_id: Optional job identifier for saving transcript JSON
            
        Returns:
            dict: {
                "text": "Full transcript",
                "segments": [
                    {"start": 0.0, "end": 4.2, "text": "Welcome to our tutorial."}
                ]
            }
        """
        logger.info(f"Starting ASR transcription for {audio_path}")
        result = self.model.transcribe(audio_path)
        
        # Save structured JSON transcript
        if job_id:
            json_path = Path(Config.PROCESSING_FOLDER) / f"{job_id}_transcript.json"
            try:
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(result, f, indent=2, ensure_ascii=False)
                logger.info(f"Transcript JSON saved to: {json_path}")
            except Exception as e:
                logger.warning(f"Could not write transcript JSON file: {e}")

        return result
