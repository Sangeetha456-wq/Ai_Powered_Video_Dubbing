import os
import logging
from pathlib import Path
from typing import List, Dict
from models.tts_model import get_tts_model
from config import Config

logger = logging.getLogger(__name__)

class TTSService:
    """Manages Text-to-Speech (TTS) synthesis for Indian regional languages."""

    def __init__(self, provider: str = None):
        self.provider = provider or Config.TTS_PROVIDER
        self.model = get_tts_model(self.provider)

    def synthesize_segments(self, segments: List[Dict], target_language: str, job_id: str) -> List[Dict]:
        """
        Synthesize audio for each translated segment with speaker-gender awareness and retries.
        
        Args:
            segments: List of translated segments
            target_language: Regional language code ('hi', 'ta', 'te', 'kn', 'mr', 'bn')
            job_id: Current dubbing job ID
            
        Returns:
            List[Dict]: Enhanced segments containing 'audio_path' and 'actual_duration'
        """
        temp_dir = Path(Config.PROCESSING_FOLDER) / job_id
        temp_dir.mkdir(parents=True, exist_ok=True)
        
        total = len(segments)
        processed_segments = []

        for idx, seg in enumerate(segments):
            start_val = float(seg.get("start_time", seg.get("start", 0.0)))
            end_val = float(seg.get("end_time", seg.get("end", start_val + 1.0)))
            target_duration = max(0.5, end_val - start_val)
            text = seg.get("translated_text", "").strip() or seg.get("source_text", "").strip()
            speaker = seg.get("speaker", "SPEAKER_01")
            gender = seg.get("gender", "male").lower().strip()
            
            output_audio_path = str(temp_dir / f"seg_{idx:04d}.wav")
            
            logger.info(
                f"[{idx + 1}/{total}] Generating TTS: {speaker} ({gender.upper()}) "
                f"-> '{text[:30]}...' ({target_language}, target: {target_duration:.2f}s)"
            )
            
            # Robust retry loop: up to 3 attempts
            actual_duration = 0.0
            for attempt in range(1, 4):
                try:
                    actual_duration = self.model.synthesize(
                        text=text,
                        language=target_language,
                        output_path=output_audio_path,
                        target_duration=target_duration,
                        gender=gender
                    )
                    if os.path.exists(output_audio_path) and os.path.getsize(output_audio_path) > 1000:
                        logger.info(f"[{idx + 1}/{total}] Completed ({actual_duration:.2f}s audio)")
                        break
                except Exception as e_tts:
                    logger.warning(f"[{idx + 1}/{total}] TTS attempt {attempt} failed: {e_tts}")
                    import time
                    time.sleep(0.5)
            else:
                # If all 3 attempts failed, generate synthesized tone speech with GTTS
                from models.tts_model import GTTSModel
                logger.error(f"[{idx + 1}/{total}] Retrying with GTTS emergency fallback...")
                try:
                    actual_duration = GTTSModel().synthesize(
                        text=text,
                        language=target_language,
                        output_path=output_audio_path,
                        target_duration=target_duration,
                        gender=gender
                    )
                except Exception as e_emerg:
                    logger.error(f"[{idx + 1}/{total}] Emergency fallback failed: {e_emerg}")
                    actual_duration = target_duration
            
            processed_segments.append({
                **seg,
                "start": start_val,
                "end": end_val,
                "start_time": start_val,
                "end_time": end_val,
                "speaker": speaker,
                "gender": gender,
                "audio_path": output_audio_path,
                "target_duration": target_duration,
                "actual_duration": actual_duration
            })
            
        return processed_segments
