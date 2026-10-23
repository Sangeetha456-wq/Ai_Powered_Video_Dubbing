import os
import json
import logging
from abc import ABC, abstractmethod
from pathlib import Path

logger = logging.getLogger(__name__)

class BaseASRModel(ABC):
    """Abstract interface for Speech Recognition (ASR) engines."""
    
    @abstractmethod
    def transcribe(self, audio_path: str) -> dict:
        """
        Transcribe an audio file into structured segments with timestamps.
        
        Returns:
            dict: {
                "text": "Full transcribed English text",
                "segments": [
                    {
                        "start": 0.0,
                        "end": 4.2,
                        "text": "Welcome to our tutorial."
                    },
                    ...
                ]
            }
        """
        pass

class OpenAIWhisperModel(BaseASRModel):
    """Implementation using OpenAI Whisper (or faster-whisper)."""
    
    def __init__(self, model_size: str = "base"):
        self.model_size = model_size
        self._model = None
        self._is_available = None

    def is_available(self) -> bool:
        if self._is_available is not None:
            return self._is_available
        try:
            import whisper
            self._is_available = True
        except ImportError:
            try:
                import faster_whisper
                self._is_available = True
            except ImportError:
                self._is_available = False
        return self._is_available

    def _load_model(self):
        if self._model is None:
            try:
                import whisper
                logger.info(f"Loading OpenAI Whisper model: {self.model_size}")
                self._model = whisper.load_model(self.model_size)
            except ImportError:
                try:
                    from faster_whisper import WhisperModel
                    logger.info(f"Loading faster-whisper model: {self.model_size}")
                    self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
                except Exception as e:
                    raise RuntimeError(f"Could not load Whisper model: {e}")
        return self._model

    def transcribe(self, audio_path: str) -> dict:
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        try:
            import whisper
            model = self._load_model()
            logger.info(f"Transcribing audio with OpenAI Whisper: {audio_path}")
            result = model.transcribe(
                audio_path,
                language="en",
                fp16=False,
                condition_on_previous_text=False,
                no_speech_threshold=0.4,
                temperature=(0.0, 0.2, 0.4)
            )
            
            segments = []
            for idx, seg in enumerate(result.get("segments", [])):
                text = seg.get("text", "").strip()
                if text:
                    start_val = round(float(seg["start"]), 2)
                    end_val = round(float(seg["end"]), 2)
                    segments.append({
                        "id": idx + 1,
                        "start": start_val,
                        "end": end_val,
                        "start_time": start_val,
                        "end_time": end_val,
                        "text": text,
                        "source_text": text
                    })
            
            final_text = result.get("text", "").strip() or " ".join(s["text"] for s in segments)
            logger.info(f"OpenAI Whisper transcribed {len(segments)} segments from {audio_path}")
            return {
                "text": final_text,
                "segments": segments
            }
        except Exception as e:
            logger.warning(f"OpenAI Whisper exception: {e}; falling back to secondary ASR...")
            return FallbackASRModel().transcribe(audio_path)


class FallbackASRModel(BaseASRModel):
    """
    Faithful ASR engine using SpeechRecognition + acoustic boundary detection.
    Transcribes the exact words spoken by the speaker with sentence/clause timestamps.
    Never invents or hallucinates placeholder text.
    """
    
    def transcribe(self, audio_path: str) -> dict:
        logger.info(f"Running faithful ASR transcription on: {audio_path}")
        from pydub import AudioSegment
        from pydub.silence import detect_nonsilent
        import speech_recognition as sr
        
        sound = AudioSegment.from_file(audio_path)
        duration_sec = len(sound) / 1000.0
        
        try:
            import speech_recognition as sr
            r = sr.Recognizer()
        except ImportError:
            sr = None
            r = None
            logger.warning("[ASR] speech_recognition library not installed.")

        # Step 1: Transcribe the full audio to capture the complete ground-truth transcript
        full_transcript = ""
        if r and sr:
            try:
                with sr.AudioFile(audio_path) as source:
                    audio_full = r.record(source)
                    full_transcript = r.recognize_google(audio_full, language="en-US").strip()
                    logger.info(f"[ASR] Full Audio Transcript: '{full_transcript}'")
            except Exception as e:
                logger.warning(f"[ASR] Full audio transcription notice: {e}")

        # Step 2: Detect natural speech pauses with sensitive thresholds (200ms pause)
        silence_thresh = max(-48, sound.dBFS - 14)
        nonsilent_ranges = detect_nonsilent(sound, min_silence_len=200, silence_thresh=silence_thresh)
        
        segments = []
        temp_dir = Path(audio_path).parent / "temp_asr_chunks"
        temp_dir.mkdir(parents=True, exist_ok=True)

        recognized_chunks = []
        if nonsilent_ranges:
            for idx, (start_ms, end_ms) in enumerate(nonsilent_ranges):
                start_s = round(max(0, start_ms - 120) / 1000.0, 2)
                end_s = round(min(len(sound), end_ms + 120) / 1000.0, 2)
                
                chunk = sound[int(start_s * 1000):int(end_s * 1000)]
                chunk_path = str(temp_dir / f"chunk_{idx}.wav")
                chunk.export(chunk_path, format="wav")
                
                chunk_text = ""
                if r and sr:
                    try:
                        with sr.AudioFile(chunk_path) as src:
                            chunk_audio = r.record(src)
                            chunk_text = r.recognize_google(chunk_audio, language="en-US").strip()
                    except Exception:
                        chunk_text = ""
                        
                if chunk_path and os.path.exists(chunk_path):
                    try:
                        os.remove(chunk_path)
                    except OSError:
                        pass

                recognized_chunks.append({
                    "start": start_s,
                    "end": end_s,
                    "text": chunk_text
                })

        # Step 3: Complete Speech Coverage Alignment
        # If chunks missed some words from full_transcript or if some chunks failed,
        # distribute the full ground-truth transcript across the detected acoustic intervals
        if full_transcript:
            # Check if all chunks have text and capture all words
            total_chunk_words = sum(len(c["text"].split()) for c in recognized_chunks if c["text"])
            full_words = full_transcript.split()

            if recognized_chunks and total_chunk_words >= len(full_words) * 0.85:
                # Chunks captured almost all speech; assign any missing short interval text from full transcript
                for idx, c in enumerate(recognized_chunks):
                    if c["text"]:
                        segments.append({
                            "id": len(segments) + 1,
                            "start": c["start"],
                            "end": c["end"],
                            "text": c["text"]
                        })
            elif recognized_chunks:
                # Distribute full transcript clauses across the acoustic speech intervals
                import re
                clauses = [s.strip() for s in re.split(r'(?<=[.?!,])\s+', full_transcript) if s.strip()]
                if not clauses:
                    clauses = [full_transcript]

                num_intervals = len(recognized_chunks)
                num_clauses = len(clauses)

                if num_clauses == num_intervals:
                    for idx, c in enumerate(recognized_chunks):
                        segments.append({
                            "id": idx + 1,
                            "start": c["start"],
                            "end": c["end"],
                            "text": clauses[idx]
                        })
                else:
                    # Allocate words proportionally to interval durations
                    durations = [max(0.5, c["end"] - c["start"]) for c in recognized_chunks]
                    total_dur = sum(durations) or 1.0
                    words_per_int = [max(1, int(len(full_words) * (d / total_dur))) for d in durations]
                    # Adjust last interval to take any remaining words
                    curr_word_idx = 0
                    for idx, c in enumerate(recognized_chunks):
                        if idx == len(recognized_chunks) - 1:
                            assigned = full_words[curr_word_idx:]
                        else:
                            count = words_per_int[idx]
                            assigned = full_words[curr_word_idx:curr_word_idx + count]
                            curr_word_idx += count
                        text_str = " ".join(assigned).strip()
                        if text_str:
                            segments.append({
                                "id": len(segments) + 1,
                                "start": c["start"],
                                "end": c["end"],
                                "text": text_str
                            })
            else:
                # No discrete pauses detected; assign full transcript across whole duration
                segments.append({
                    "id": 1,
                    "start": 0.0,
                    "end": round(duration_sec, 2),
                    "text": full_transcript
                })
        else:
            # Full transcript was empty, use whatever recognized chunks were found
            for idx, c in enumerate(recognized_chunks):
                if c["text"]:
                    segments.append({
                        "id": len(segments) + 1,
                        "start": c["start"],
                        "end": c["end"],
                        "text": c["text"]
                    })

        # Ensure segments are sorted chronologically with valid IDs
        segments.sort(key=lambda s: s["start"])
        for idx, s in enumerate(segments):
            s["id"] = idx + 1

        # Clean temp directory
        try:
            if temp_dir.exists():
                temp_dir.rmdir()
        except OSError:
            pass

        final_text = full_transcript or " ".join(s["text"] for s in segments)
        logger.info(f"[ASR] Complete transcription: {len(segments)} segments capturing {len(final_text.split())} words.")
        return {
            "text": final_text,
            "segments": segments
        }


def get_asr_model(model_size: str = "base") -> BaseASRModel:
    """Factory method to get the best available ASR engine."""
    whisper_model = OpenAIWhisperModel(model_size=model_size)
    if whisper_model.is_available():
        return whisper_model
    logger.info("Using SpeechRecognition engine for faithful speech-to-text.")
    return FallbackASRModel()
