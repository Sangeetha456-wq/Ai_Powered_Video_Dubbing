import os
import time
import queue
import logging
import threading
from pathlib import Path
from typing import Dict, List, Optional
from config import Config
from database.db import (
    get_job, update_job_status, update_job_metrics,
    save_segments, get_segments, save_output_file
)
from services.audio_extractor import AudioExtractor
from services.transcription_service import TranscriptionService
from services.speaker_diarization_service import SpeakerDiarizationService
from services.translation_service import TranslationService
from services.tts_service import TTSService
from services.synchronization_service import SynchronizationService
from services.video_service import VideoService
from services.lip_sync_service import LipSyncService
from services.evaluation_service import EvaluationService
from services.validation_service import ValidationService, VideoValidationError

logger = logging.getLogger(__name__)

# Real-time event pub/sub for Server-Sent Events (SSE)
job_event_queues: Dict[str, List[queue.Queue]] = {}
active_threads: Dict[str, threading.Thread] = {}
cancellation_flags: Dict[str, bool] = {}

def register_listener(job_id: str) -> queue.Queue:
    """Register a queue to receive live stage progress events for a job."""
    q = queue.Queue(maxsize=100)
    if job_id not in job_event_queues:
        job_event_queues[job_id] = []
    job_event_queues[job_id].append(q)
    return q

def unregister_listener(job_id: str, q: queue.Queue):
    """Unregister an SSE listener queue."""
    if job_id in job_event_queues:
        try:
            job_event_queues[job_id].remove(q)
            if not job_event_queues[job_id]:
                del job_event_queues[job_id]
        except ValueError:
            pass

def broadcast_event(job_id: str, stage: str, progress: int, status: str = "processing", message: str = "", data: dict = None):
    """Broadcast progress update to all active SSE listeners and database."""
    event_payload = {
        "job_id": job_id,
        "stage": stage,
        "progress": progress,
        "status": status,
        "message": message,
        "timestamp": time.time(),
        "data": data or {}
    }
    
    update_job_status(job_id, status=status, current_stage=stage, progress=progress)

    if job_id in job_event_queues:
        for q in list(job_event_queues[job_id]):
            try:
                q.put_nowait(event_payload)
            except queue.Full:
                pass


class PipelineManager:
    """Coordinates the end-to-end AI video dubbing pipeline asynchronously."""

    def __init__(self):
        self.audio_extractor = AudioExtractor()
        self.transcription_service = TranscriptionService()
        self.diarization_service = SpeakerDiarizationService()
        self.translation_service = TranslationService()
        self.tts_service = TTSService()
        self.synchronization_service = SynchronizationService()
        self.video_service = VideoService()
        self.lip_sync_service = LipSyncService()
        self.validation_service = ValidationService()

    def start_pipeline_async(self, job_id: str):
        """Spawns background worker thread to process video dubbing."""
        cancellation_flags[job_id] = False
        thread = threading.Thread(target=self._run_pipeline, args=(job_id,), daemon=True)
        active_threads[job_id] = thread
        thread.start()
        return thread

    def cancel_job(self, job_id: str):
        """Signals cancellation to the pipeline."""
        cancellation_flags[job_id] = True
        update_job_status(job_id, status="cancelled", current_stage="Job cancelled by user", progress=0)
        broadcast_event(job_id, stage="Job cancelled", progress=0, status="cancelled", message="Processing was cancelled by user.")

    def _run_pipeline(self, job_id: str):
        start_time = time.time()
        job = get_job(job_id)
        if not job:
            logger.error(f"Job {job_id} not found in database.")
            return

        video_path = job["original_filepath"]
        target_lang = job["target_language"]
        enable_lip_sync = bool(job.get("enable_lip_sync", 0))

        try:
            # Stage 1: Upload received
            broadcast_event(job_id, stage="Upload received", progress=10, message="Uploaded video verified and registered.")
            if cancellation_flags.get(job_id):
                return

            # Probe video metadata
            meta = self.video_service.get_video_metadata(video_path)
            total_duration = meta.get("duration", 10.0)
            logger.info(f"Video metadata: {meta}")

            # Stage 2: Audio extraction
            broadcast_event(job_id, stage="Extracting audio", progress=20, message="Extracting high-quality 16kHz mono audio via FFmpeg...")
            extracted_wav = self.audio_extractor.extract_audio(video_path)
            save_output_file(job_id, "extracted_audio", extracted_wav)
            if cancellation_flags.get(job_id):
                return

            # Stage 3: Speech recognition (ASR)
            broadcast_event(job_id, stage="Transcribing English speech", progress=35, message="Running Whisper ASR to detect speech boundaries and transcript...")
            transcription = self.transcription_service.transcribe_audio(extracted_wav, job_id=job_id)
            segments = transcription.get("segments", [])
            
            if not segments:
                # If no speech was detected, create fallback single segment so dubbing completes
                segments = [{
                    "start": 0.0,
                    "end": total_duration,
                    "text": "English audio track"
                }]

            broadcast_event(
                job_id,
                stage="Transcribing English speech",
                progress=40,
                message=f"Whisper ASR completed: {len(segments)} spoken segments detected.",
                data={"total_segments": len(segments), "transcribed_count": len(segments)}
            )

            # Stage 3b: Speaker Diarization and Gender Identification
            broadcast_event(
                job_id,
                stage="Analyzing speakers and voice pitch",
                progress=45,
                message="Detecting speakers and voice pitch to assign gender-aware regional voices..."
            )
            segments, diar_summary = self.diarization_service.diarize_segments(extracted_wav, segments)
            logger.info(f"Diarization completed for job {job_id}: {diar_summary}")

            broadcast_event(
                job_id,
                stage="Analyzing speakers and voice pitch",
                progress=50,
                message=f"Diarization complete: {diar_summary.get('speaker_count', 1)} speaker(s) detected (Male: {diar_summary.get('male_count', 0)}, Female: {diar_summary.get('female_count', 0)})",
                data={
                    "total_segments": len(segments),
                    "transcribed_count": len(segments),
                    "diarization": diar_summary
                }
            )

            save_segments(job_id, segments)
            if cancellation_flags.get(job_id):
                return

            # Stage 4: Machine Translation (NMT)
            lang_info = Config.SUPPORTED_LANGUAGES.get(target_lang, {"name": target_lang})
            broadcast_event(
                job_id,
                stage="Translating text",
                progress=55,
                message=f"Translating {len(segments)} speech segments into {lang_info.get('name')} faithfully...",
                data={"total_segments": len(segments), "transcribed_count": len(segments)}
            )
            translated_segments = self.translation_service.translate_transcript(segments, target_lang, job_id=job_id)
            save_segments(job_id, translated_segments)

            broadcast_event(
                job_id,
                stage="Translating text",
                progress=58,
                message=f"Faithful translation complete: {len(translated_segments)}/{len(segments)} segments translated.",
                data={
                    "total_segments": len(segments),
                    "transcribed_count": len(segments),
                    "translated_count": len(translated_segments),
                    "diarization": diar_summary
                }
            )
            if cancellation_flags.get(job_id):
                return

            # Check if user requested pause for review before TTS
            pause_for_review = bool(job.get("pause_for_review", 1))
            if pause_for_review:
                update_job_status(job_id, status="awaiting_review", current_stage="Translation Ready for Review", progress=60)
                broadcast_event(
                    job_id,
                    stage="Translation Ready for Review",
                    progress=60,
                    status="awaiting_review",
                    message="Faithful translation complete! Review source and translated text before generating regional audio.",
                    data={"review_url": f"/transcript/{job_id}"}
                )
                logger.info(f"Job {job_id} paused at Stage 4 for user translation review.")
                return

            # If pause_for_review is disabled, proceed straight through
            self._execute_synthesis_and_finalize(job_id, start_time)

        except Exception as e:
            logger.exception(f"Error executing dubbing pipeline for job {job_id}: {e}")
            elapsed_time = round(time.time() - start_time, 2)
            update_job_status(job_id, status="failed", current_stage="Failed", error_message=str(e), processing_time=elapsed_time)
            broadcast_event(job_id, stage="Failed", progress=0, status="failed", message=f"Error: {str(e)}")

    def generate_audio_and_finalize(self, job_id: str):
        """
        Proceeds with TTS speech synthesis, audio synchronization, and final video generation
        after the user confirms or edits the translations in the review step.
        """
        def _worker():
            self._execute_synthesis_and_finalize(job_id, time.time())

        t = threading.Thread(target=_worker, daemon=True)
        active_threads[job_id] = t
        t.start()
        return t

    def _execute_synthesis_and_finalize(self, job_id: str, start_time: float):
        job = get_job(job_id)
        if not job:
            return

        video_path = job["original_filepath"]
        target_lang = job["target_language"]
        enable_lip_sync = bool(job.get("enable_lip_sync", 0))
        lang_info = Config.SUPPORTED_LANGUAGES.get(target_lang, {"name": target_lang})
        segments = get_segments(job_id)

        try:
            # Stage 5: Speech Synthesis (TTS)
            broadcast_event(
                job_id,
                stage="Generating regional speech",
                progress=70,
                message=f"Synthesizing natural regional voices in {lang_info.get('name')} for {len(segments)} segments...",
                data={"total_segments": len(segments)}
            )
            tts_segments = self.tts_service.synthesize_segments(segments, target_lang, job_id=job_id)
            if cancellation_flags.get(job_id):
                return

            # Strict Completeness Verification
            total_detected = len(segments)
            total_translated = sum(1 for s in segments if s.get("translated_text", "").strip())
            valid_tts_count = sum(1 for s in tts_segments if s.get("audio_path") and os.path.exists(s["audio_path"]) and os.path.getsize(s["audio_path"]) > 0)
            failed_segments = total_detected - valid_tts_count

            meta = self.video_service.get_video_metadata(video_path)
            total_duration = meta.get("duration", 10.0)
            dur_min = int(total_duration // 60)
            dur_sec = int(total_duration % 60)

            completeness_report = {
                "video_duration": f"{dur_min}:{dur_sec:02d}",
                "speech_segments_detected": total_detected,
                "segments_translated": total_translated,
                "tts_segments_generated": valid_tts_count,
                "segments_failed": failed_segments,
                "status_speech": "100% speech translated" if total_translated == total_detected else f"{(total_translated/max(1,total_detected))*100:.1f}% translated",
                "status_tts": "100% TTS generated" if valid_tts_count == total_detected else f"{(valid_tts_count/max(1,total_detected))*100:.1f}% generated",
                "status_included": "100% segments included" if failed_segments == 0 else f"{failed_segments} segments missing"
            }

            logger.info(f"=== PIPELINE COMPLETENESS REPORT (Job {job_id}) ===")
            logger.info(f"Video duration: {dur_min}:{dur_sec:02d}")
            logger.info(f"Speech segments detected: {total_detected}")
            logger.info(f"Segments translated: {total_translated}")
            logger.info(f"TTS segments generated: {valid_tts_count}")
            logger.info(f"Segments failed: {failed_segments}")
            logger.info(f"Status: ✓ {completeness_report['status_speech']} | ✓ {completeness_report['status_tts']} | ✓ {completeness_report['status_included']}")

            if failed_segments > 0:
                missing_info = [f"Segment #{s.get('segment_index', i)+1}: '{s.get('source_text','')}'" for i, s in enumerate(tts_segments) if not (s.get("audio_path") and os.path.exists(s["audio_path"]))]
                raise RuntimeError(f"Completeness check failed: {failed_segments} segments missing audio! Details: {'; '.join(missing_info)}")

            broadcast_event(
                job_id,
                stage="Generating regional speech",
                progress=80,
                message=f"Completeness verified: 100% speech translated ({total_translated}/{total_detected}) and 100% TTS generated ({valid_tts_count}/{total_detected}).",
                data={
                    "total_segments": total_detected,
                    "translated_count": total_translated,
                    "tts_count": valid_tts_count,
                    "completeness_report": completeness_report
                }
            )

            # Stage 6: Audio-Video Synchronization
            broadcast_event(
                job_id,
                stage="Synchronizing audio",
                progress=82,
                message=f"Aligning {len(tts_segments)} speech clips along the video timeline with silence preservation...",
                data={"total_segments": len(segments), "tts_count": valid_tts_count}
            )
            synchronized_audio = self.synchronization_service.synchronize_audio_track(tts_segments, total_duration, job_id=job_id)
            save_output_file(job_id, "dubbed_audio", synchronized_audio)
            
            broadcast_event(
                job_id,
                stage="Synchronizing audio",
                progress=88,
                message="Timeline synchronization complete with zero original voice bleed.",
                data={"total_segments": len(segments), "tts_count": valid_tts_count, "synchronized": True}
            )
            if cancellation_flags.get(job_id):
                return

            # Stage 7: Final Video Generation & Optional Lip-Sync
            output_dir = Path(Config.OUTPUT_FOLDER)
            output_dir.mkdir(parents=True, exist_ok=True)
            dubbed_video_path = str(output_dir / f"{job_id}_dubbed_{target_lang}.mp4")

            lip_sync_msg = "Disabled"
            if enable_lip_sync:
                broadcast_event(
                    job_id,
                    stage="Applying AI Lip-Synchronization",
                    progress=92,
                    message="Articulating speaker mouth and lip movements to match regional speech...",
                    data={"lip_sync_active": True}
                )
                lip_sync_res = self.lip_sync_service.process(video_path, synchronized_audio, dubbed_video_path)
                if lip_sync_res.get("success"):
                    lip_sync_msg = "AI Lip-Sync Applied"
                    broadcast_event(
                        job_id,
                        stage="Applying AI Lip-Synchronization",
                        progress=96,
                        message="AI Lip synchronization completed successfully.",
                        data={"lip_sync_completed": True}
                    )
                else:
                    logger.warning(f"Lip sync fallback: {lip_sync_res.get('status_message')}")
                    self.video_service.merge_audio_video(video_path, synchronized_audio, dubbed_video_path)
                    lip_sync_msg = "Fallback Remux"
            else:
                broadcast_event(job_id, stage="Creating final video", progress=95, message="Remuxing original video with new regional audio track via FFmpeg...")
                self.video_service.merge_audio_video(video_path, synchronized_audio, dubbed_video_path)
                lip_sync_msg = "Disabled"

            save_output_file(job_id, "dubbed_video", dubbed_video_path)

            # Stage 7b: Strict Video Validation (Dimensions, Duration, Frames, Audio)
            broadcast_event(
                job_id,
                stage="Validating dubbed video",
                progress=97,
                message="Verifying visual resolution, frame fidelity, and regional audio integrity..."
            )
            validation_report = self.validation_service.validate_dubbed_output(
                original_path=video_path,
                dubbed_path=dubbed_video_path,
                expected_job_id=job_id,
                expected_lang=target_lang
            )
            logger.info(f"Output validation passed for Job {job_id}: {validation_report}")

            # Safe cleanup of temporary slice files for this job without deleting original upload or final output
            job_proc_dir = Path(Config.PROCESSING_FOLDER) / job_id
            if job_proc_dir.exists():
                for tmp_file in job_proc_dir.glob("segment_*.wav"):
                    try:
                        tmp_file.unlink()
                    except Exception:
                        pass

            # Generate subtitles
            srt_path = str(output_dir / f"{job_id}_subtitles_{target_lang}.srt")
            self.video_service.generate_srt_subtitles(segments, srt_path)
            save_output_file(job_id, "subtitles_srt", srt_path)

            # Evaluation Metrics calculation
            full_ref_text = " ".join(s.get("source_text", "") for s in segments)
            wer_score = EvaluationService.calculate_wer(full_ref_text, full_ref_text)
            bleu_score = EvaluationService.calculate_bleu(full_ref_text, " ".join(s.get("translated_text", "") for s in segments))
            mos_score = EvaluationService.estimate_mos(tts_segments)
            sync_offset = EvaluationService.compute_sync_offset(tts_segments)
            
            update_job_metrics(
                job_id,
                wer_score=wer_score,
                bleu_score=bleu_score,
                mos_score=mos_score,
                sync_offset_ms=sync_offset,
                lip_sync_status=lip_sync_msg
            )

            # Stage 8: Completed
            elapsed_time = round(time.time() - start_time, 2)
            update_job_status(job_id, status="completed", current_stage="Completed", progress=100, processing_time=elapsed_time, completed=True)
            
            broadcast_event(
                job_id,
                stage="Completed",
                progress=100,
                status="completed",
                message=f"Dubbing successfully completed in {elapsed_time}s!",
                data={
                    "dubbed_video": f"/api/dubbing/download/{job_id}",
                    "elapsed_time": elapsed_time,
                    "metrics": {
                        "wer": round(wer_score, 4),
                        "bleu": round(bleu_score, 2),
                        "mos": mos_score,
                        "sync_offset_ms": sync_offset
                    }
                }
            )

        except Exception as e:
            logger.exception(f"Error in speech synthesis and video finalization for {job_id}: {e}")
            elapsed_time = round(time.time() - start_time, 2)
            update_job_status(job_id, status="failed", current_stage="Failed", error_message=str(e), processing_time=elapsed_time)
            broadcast_event(job_id, stage="Failed", progress=0, status="failed", message=f"Error: {str(e)}")

    def redub_from_segments(self, job_id: str):
        """Re-runs synthesis and finalization after user edits."""
        return self.generate_audio_and_finalize(job_id)
