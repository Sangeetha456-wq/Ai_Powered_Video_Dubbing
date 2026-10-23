import os
import logging
from pathlib import Path
from typing import List, Dict
from pydub import AudioSegment
from config import Config

logger = logging.getLogger(__name__)

class SynchronizationService:
    """
    Synchronizes generated regional speech audio segments with the original video timeline.
    Ensures sequential speech segments never overlap or talk over each other,
    preserves original pause boundaries, and aligns exactly with the video duration.
    """

    def synchronize_audio_track(self, segments: List[Dict], total_duration_seconds: float, job_id: str) -> str:
        """
        Assemble a single synchronized audio track by placing synthesized segment clips 
        at exact timeline timestamps, preventing overlapping monologues and matching video duration.
        
        Args:
            segments: List of segments with 'audio_path', 'start_time' / 'start', 'end_time' / 'end'
            total_duration_seconds: Total duration of the original video
            job_id: Job identifier
            
        Returns:
            str: Path to the merged synchronized WAV audio file
        """
        total_duration_ms = max(1000, int(total_duration_seconds * 1000))
        logger.info(f"Initializing master synchronized track for Job {job_id}: exact target duration {total_duration_seconds:.2f}s ({total_duration_ms} ms)")

        # Create base master silent audio track: 16kHz mono 16-bit
        master_audio = AudioSegment.silent(duration=total_duration_ms, frame_rate=16000)

        # Track sequential playback boundary to prevent overlapping speech
        playback_cursor_ms = 0

        # Place each segment at its target timestamp
        for idx, seg in enumerate(segments):
            audio_path = seg.get("audio_path")
            if not audio_path or not os.path.exists(audio_path):
                logger.warning(f"Audio file for segment {idx} not found: {audio_path}")
                continue

            try:
                clip = AudioSegment.from_file(audio_path).set_frame_rate(16000).set_channels(1)
            except Exception as e:
                logger.error(f"Error loading clip {audio_path}: {e}")
                continue

            start_sec = float(seg.get("start_time", seg.get("start", 0.0)))
            end_sec = float(seg.get("end_time", seg.get("end", start_sec + 1.0)))
            target_start_ms = max(0, int(start_sec * 1000))
            target_end_ms = max(target_start_ms + 200, int(end_sec * 1000))
            slot_ms = max(300, target_end_ms - target_start_ms)

            # Collision avoidance: If previous segment is still speaking, push start to avoid talking over each other
            effective_start_ms = max(target_start_ms, playback_cursor_ms)
            if effective_start_ms > target_start_ms:
                logger.info(f"Segment {idx} shifted from {target_start_ms}ms to {effective_start_ms}ms to prevent overlapping with previous speech.")

            # Compute available timeline window before next segment begins
            if idx + 1 < len(segments):
                next_start_sec = float(segments[idx + 1].get("start_time", segments[idx + 1].get("start", end_sec)))
                next_start_ms = max(effective_start_ms + 300, int(next_start_sec * 1000))
                available_window_ms = max(slot_ms, next_start_ms - effective_start_ms - 40)
            else:
                available_window_ms = max(slot_ms, total_duration_ms - effective_start_ms)

            clip_dur_ms = len(clip)

            # Controlled duration adaptation: speed up if clip exceeds available slot
            if clip_dur_ms > available_window_ms and available_window_ms > 200:
                speedup_ratio = clip_dur_ms / available_window_ms
                if speedup_ratio > 1.05:
                    try:
                        # Speed up up to 1.35x to comfortably fit within speech boundaries
                        target_speed = min(1.35, speedup_ratio)
                        clip = clip.speedup(playback_speed=target_speed)
                        logger.info(f"Segment {idx} adapted with {target_speed:.2f}x speedup ({clip_dur_ms}ms -> {len(clip)}ms) to fit {available_window_ms}ms slot.")
                    except Exception as e:
                        logger.warning(f"Speedup adjustment error on segment {idx}: {e}")

            clip_final_len = len(clip)

            # Ensure master track has capacity
            clip_end_ms = effective_start_ms + clip_final_len
            if clip_end_ms > len(master_audio):
                master_audio += AudioSegment.silent(duration=(clip_end_ms - len(master_audio) + 500), frame_rate=16000)

            # Overlay clip onto master track at effective start timestamp
            master_audio = master_audio.overlay(clip, position=effective_start_ms)
            playback_cursor_ms = effective_start_ms + clip_final_len
            logger.info(f"Placed segment {idx} at timeline offset {effective_start_ms}ms (duration: {clip_final_len}ms, finishes at {playback_cursor_ms}ms)")

        # Exact duration alignment with the video
        if len(master_audio) > total_duration_ms:
            # If speech slightly exceeded video length, fade out last 100ms and trim to exact video duration
            master_audio = master_audio[:total_duration_ms].fade_out(100)
            logger.info(f"Master audio trimmed to exact video duration: {total_duration_ms}ms")
        elif len(master_audio) < total_duration_ms:
            # If master audio is shorter, pad with exact silence to match video
            pad_ms = total_duration_ms - len(master_audio)
            master_audio += AudioSegment.silent(duration=pad_ms, frame_rate=16000)
            logger.info(f"Master audio padded with {pad_ms}ms silence to exact video duration: {total_duration_ms}ms")

        # Save synchronized audio track
        output_dir = Path(Config.PROCESSING_FOLDER) / job_id
        output_dir.mkdir(parents=True, exist_ok=True)
        synchronized_wav = str(output_dir / "dubbed_synchronized_audio.wav")
        
        master_audio.export(synchronized_wav, format="wav")
        logger.info(f"Successfully generated synchronized audio track: {synchronized_wav} ({os.path.getsize(synchronized_wav)} bytes, exact duration: {len(master_audio)/1000.0:.2f}s)")
        return synchronized_wav
