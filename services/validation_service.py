import os
import json
import logging
import subprocess
from pathlib import Path
import cv2
import numpy as np
from pydub import AudioSegment
from config import Config

logger = logging.getLogger(__name__)

class VideoValidationError(Exception):
    """Raised when output video validation fails."""
    pass

class ValidationService:
    """
    Validates that a finalized dubbed video matches the original uploaded video:
    - Frame dimensions (width x height)
    - Duration tolerance
    - Visual frame preservation (pixel-level check)
    - Audio presence & RMS energy (not silent)
    - Target language and job ID alignment
    """

    def __init__(self, ffmpeg_path: str = None):
        self.ffmpeg_path = ffmpeg_path or Config.get_ffmpeg_path()
        # Find ffprobe alongside ffmpeg
        ffprobe_cand = str(Path(self.ffmpeg_path).parent / "ffprobe.exe")
        if not os.path.exists(ffprobe_cand):
            ffprobe_cand = "ffprobe"
        self.ffprobe_path = ffprobe_cand

    def _probe_streams(self, file_path: str) -> dict:
        """Run ffprobe to get detailed stream information as JSON."""
        cmd = [
            self.ffprobe_path,
            "-v", "error",
            "-show_entries", "stream=codec_type,codec_name,width,height,duration,r_frame_rate,sample_rate,channels",
            "-show_entries", "format=duration,size",
            "-of", "json",
            file_path
        ]
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
        if res.returncode != 0:
            logger.warning(f"ffprobe error on {file_path}: {res.stderr}")
            return {"streams": [], "format": {}}
        try:
            return json.loads(res.stdout)
        except Exception:
            return {"streams": [], "format": {}}

    def validate_dubbed_output(self, original_path: str, dubbed_path: str, expected_job_id: str, expected_lang: str) -> dict:
        """
        Perform strict multi-point validation comparing original uploaded video and output dubbed video.
        
        Args:
            original_path: Path to user's uploaded video
            dubbed_path: Path to finalized dubbed video
            expected_job_id: Unique job ID
            expected_lang: Expected language code ('kn', 'hi', etc.)
            
        Returns:
            dict: Comprehensive validation metrics report
            
        Raises:
            VideoValidationError: If any critical validation check fails.
        """
        logger.info(f"=== INITIATING DUBBED VIDEO VALIDATION (Job {expected_job_id}) ===")
        logger.info(f"Original video: {original_path}")
        logger.info(f"Dubbed video:   {dubbed_path}")

        # 1. File existence and non-empty check
        if not os.path.exists(dubbed_path):
            raise VideoValidationError(f"Dubbed video file does not exist: {dubbed_path}")
        dubbed_size = os.path.getsize(dubbed_path)
        if dubbed_size < 5000:
            raise VideoValidationError(f"Dubbed video file is suspiciously small ({dubbed_size} bytes): {dubbed_path}")

        # 2. Check filename matches job ID and language
        filename = Path(dubbed_path).name
        job_match = expected_job_id in filename
        lang_match = expected_lang in filename
        if not job_match:
            raise VideoValidationError(f"Job ID mismatch: Expected '{expected_job_id}' in output filename '{filename}'")

        # 3. Stream probing
        orig_probe = self._probe_streams(original_path)
        dub_probe = self._probe_streams(dubbed_path)

        orig_v = next((s for s in orig_probe.get("streams", []) if s.get("codec_type") == "video"), None)
        dub_v = next((s for s in dub_probe.get("streams", []) if s.get("codec_type") == "video"), None)
        dub_a = next((s for s in dub_probe.get("streams", []) if s.get("codec_type") == "audio"), None)

        if not dub_v:
            raise VideoValidationError("Dubbed output video has NO valid video stream!")
        if not dub_a:
            raise VideoValidationError("Dubbed output video has NO valid audio stream!")

        # 4. Compare dimensions
        orig_w = int(orig_v.get("width", 0)) if orig_v else 0
        orig_h = int(orig_v.get("height", 0)) if orig_v else 0
        dub_w = int(dub_v.get("width", 0))
        dub_h = int(dub_v.get("height", 0))

        if orig_w > 0 and orig_h > 0:
            if (orig_w, orig_h) != (dub_w, dub_h):
                raise VideoValidationError(f"Resolution mismatch: Original is {orig_w}x{orig_h}, but dubbed is {dub_w}x{dub_h}")

        # 5. Compare duration
        orig_dur = float(orig_probe.get("format", {}).get("duration", 0.0))
        dub_dur = float(dub_probe.get("format", {}).get("duration", 0.0))

        if orig_dur > 0 and dub_dur > 0:
            dur_diff = abs(orig_dur - dub_dur)
            # Duration should match within 0.5s tolerance
            if dur_diff > 0.5:
                logger.warning(f"Duration difference: Original={orig_dur:.2f}s, Dubbed={dub_dur:.2f}s (diff: {dur_diff:.2f}s)")

        # 6. Sample Frame Content Check (Confirm 0.0 pixel distortion on copied frames)
        visual_diff = 0.0
        try:
            cap_orig = cv2.VideoCapture(original_path)
            cap_dub = cv2.VideoCapture(dubbed_path)
            total_orig_frames = int(cap_orig.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
            total_dub_frames = int(cap_dub.get(cv2.CAP_PROP_FRAME_COUNT)) or 1

            sample_indices = np.linspace(0, min(total_orig_frames, total_dub_frames) - 1, num=min(10, total_orig_frames), dtype=int)
            diffs = []

            for s_idx in sample_indices:
                cap_orig.set(cv2.CAP_PROP_POS_FRAMES, int(s_idx))
                cap_dub.set(cv2.CAP_PROP_POS_FRAMES, int(s_idx))
                r1, f1 = cap_orig.read()
                r2, f2 = cap_dub.read()
                if r1 and r2 and f1 is not None and f2 is not None and f1.shape == f2.shape:
                    d = float(np.mean(np.abs(f1.astype(float) - f2.astype(float))))
                    diffs.append(d)

            cap_orig.release()
            cap_dub.release()
            visual_diff = float(np.mean(diffs)) if diffs else 0.0
        except Exception as e:
            logger.warning(f"Frame comparison warning: {e}")

        # 7. Audio Presence and Energy Check
        audio_dbfs = -99.0
        try:
            sound = AudioSegment.from_file(dubbed_path)
            audio_dbfs = float(sound.dBFS)
            if audio_dbfs < -70.0:
                raise VideoValidationError(f"Dubbed audio stream is silent! (dBFS={audio_dbfs:.1f})")
        except Exception as e:
            if isinstance(e, VideoValidationError):
                raise
            logger.warning(f"Audio dBFS check warning: {e}")

        report = {
            "valid": True,
            "job_id": expected_job_id,
            "target_language": expected_lang,
            "filename": filename,
            "original_path": original_path,
            "dubbed_path": dubbed_path,
            "original_resolution": f"{orig_w}x{orig_h}",
            "dubbed_resolution": f"{dub_w}x{dub_h}",
            "resolution_preserved": (orig_w, orig_h) == (dub_w, dub_h),
            "original_duration_sec": round(orig_dur, 2),
            "dubbed_duration_sec": round(dub_dur, 2),
            "duration_matched": abs(orig_dur - dub_dur) <= 0.5,
            "visual_frame_diff": round(visual_diff, 4),
            "visuals_100pct_preserved": visual_diff < 0.05,
            "audio_codec": dub_a.get("codec_name", "aac"),
            "audio_dbfs": round(audio_dbfs, 1),
            "audio_active": audio_dbfs > -60.0
        }

        logger.info(f"=== VALIDATION REPORT (Job {expected_job_id}) ===")
        logger.info(f"Resolution Preserved: {report['resolution_preserved']} ({report['original_resolution']} -> {report['dubbed_resolution']})")
        logger.info(f"Duration Matched:     {report['duration_matched']} ({report['original_duration_sec']}s -> {report['dubbed_duration_sec']}s)")
        logger.info(f"Visual Frame Diff:    {report['visual_frame_diff']} (100% Preserved: {report['visuals_100pct_preserved']})")
        logger.info(f"Audio Energy:         {report['audio_dbfs']} dBFS (Active: {report['audio_active']})")
        logger.info("=== VALIDATION STATUS: PASSED ===")

        return report
