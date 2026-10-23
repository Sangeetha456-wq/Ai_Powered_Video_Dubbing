import os
import json
import logging
from pathlib import Path
from typing import List, Dict
from models.translation_model import get_translation_model
from config import Config

logger = logging.getLogger(__name__)

class TranslationService:
    """Manages Machine Translation (NMT) from English to Indian Regional Languages."""

    def __init__(self, provider: str = None):
        self.provider = provider or Config.TRANSLATION_PROVIDER
        self.model = get_translation_model(self.provider)

    def translate_transcript(self, segments: List[Dict], target_language: str, job_id: str = None) -> List[Dict]:
        """
        Translate transcript segments into selected regional language.
        
        Args:
            segments: List of segments with 'start', 'end', and 'text'/'source_text'
            target_language: Code of target language ('hi', 'ta', 'te', 'kn', 'mr', 'bn')
            job_id: Optional job ID for saving output JSON
            
        Returns:
            List[Dict]: Segments with 'start', 'end', 'source_text', and 'translated_text'
        """
        logger.info(f"Translating {len(segments)} segments to {target_language}")
        translated_segments = self.model.translate_segments(segments, target_lang=target_language, source_lang="en")
        
        # Save translated JSON
        if job_id:
            json_path = Path(Config.PROCESSING_FOLDER) / f"{job_id}_translated.json"
            try:
                with open(json_path, "w", encoding="utf-8") as f:
                    json.dump(translated_segments, f, indent=2, ensure_ascii=False)
                logger.info(f"Translated JSON saved to: {json_path}")
            except Exception as e:
                logger.warning(f"Could not write translated JSON file: {e}")

        return translated_segments
