import os
import re
import subprocess
import logging
from pathlib import Path
from config import Config

logger = logging.getLogger(__name__)

class VideoProcessingError(Exception):
    """Raised when video operations fail."""
    pass

class VideoService:
    """Handles video metadata inspection and FFmpeg audio-video track merging."""

    def __init__(self, ffmpeg_path: str = None):
        self.ffmpeg_path = ffmpeg_path or Config.get_ffmpeg_path()

    def get_video_metadata(self, video_path: str) -> dict:
        """
        Extract duration, resolution, and fps from video file using FFmpeg banner output.
        """
        cmd = [self.ffmpeg_path, "-i", video_path, "-hide_banner"]
        try:
            result = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors="replace")
            output = result.stderr

            # 1. Parse Duration: Duration: 00:01:23.45
            duration = 10.0
            dur_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", output)
            if dur_match:
                hours, mins, secs = dur_match.groups()
                duration = float(hours) * 3600 + float(mins) * 60 + float(secs)

            # 2. Parse Resolution: e.g. 1920x1080
            res_match = re.search(r",\s*(\d{3,4})x(\d{3,4})", output)
            resolution = f"{res_match.group(1)}x{res_match.group(2)}" if res_match else "1280x720"

            # 3. Parse FPS: e.g. 29.97 fps, 25 fps
            fps_match = re.search(r"(\d+(?:\.\d+)?)\s*fps", output)
            fps = float(fps_match.group(1)) if fps_match else 25.0

            return {
                "duration": round(duration, 2),
                "resolution": resolution,
                "fps": fps,
                "file_size": os.path.getsize(video_path) if os.path.exists(video_path) else 0
            }
        except Exception as e:
            logger.warning(f"Error extracting video metadata: {e}")
            return {"duration": 10.0, "resolution": "1280x720", "fps": 25.0, "file_size": 0}

    def merge_audio_video(self, original_video_path: str, synchronized_audio_path: str, output_video_path: str) -> str:
        """
        Combine the original video visual stream with the new dubbed audio track.
        
        Args:
            original_video_path: Path to user's uploaded video
            synchronized_audio_path: Path to regional language master WAV track
            output_video_path: Target path for the dubbed MP4 file
            
        Returns:
            str: Path to the finalized dubbed video
        """
        if not os.path.exists(original_video_path):
            raise FileNotFoundError(f"Original video not found: {original_video_path}")
        if not os.path.exists(synchronized_audio_path):
            raise FileNotFoundError(f"Synchronized audio not found: {synchronized_audio_path}")

        Path(output_video_path).parent.mkdir(parents=True, exist_ok=True)

        # FFmpeg command:
        # -y : overwrite
        # -i video -i audio
        # -c:v copy : zero re-encoding loss, instant remuxing
        # -c:a aac -b:a 192k : high fidelity universal web audio
        # -map 0:v:0 : take video stream from first input
        # -map 1:a:0 : take audio stream from second input
        # -shortest : truncate to shorter of video or audio
        # -movflags +faststart : enables web streaming before complete download
        logger.info(f"[VideoService] Merging audio & video:")
        logger.info(f"  * Input Video: '{original_video_path}'")
        logger.info(f"  * Input Audio: '{synchronized_audio_path}'")
        logger.info(f"  * Output MP4:  '{output_video_path}'")

        cmd = [
            self.ffmpeg_path,
            "-y",
            "-i", original_video_path,
            "-i", synchronized_audio_path,
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-ar", "44100",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-shortest",
            "-movflags", "+faststart",
            output_video_path
        ]

        logger.info(f"FFmpeg command: {' '.join(cmd)}")
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")

        if result.returncode != 0:
            # If -c:v copy fails due to container incompatibility, fallback to fast libx264 re-encode
            logger.warning(f"Fast remux failed ({result.stderr.splitlines()[-1] if result.stderr else ''}), retrying with fast encoding...")
            cmd_reencode = [
                self.ffmpeg_path,
                "-y",
                "-i", original_video_path,
                "-i", synchronized_audio_path,
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-c:a", "aac",
                "-b:a", "192k",
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-shortest",
                "-movflags", "+faststart",
                output_video_path
            ]
            result = subprocess.run(cmd_reencode, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")
            if result.returncode != 0:
                raise VideoProcessingError(f"Video merge failed: {result.stderr.splitlines()[-1] if result.stderr else 'FFmpeg error'}")

        if not os.path.exists(output_video_path) or os.path.getsize(output_video_path) == 0:
            raise VideoProcessingError("Merged video file was not created or is empty.")

        logger.info(f"Dubbed video successfully generated: {output_video_path} ({os.path.getsize(output_video_path)} bytes)")
        return output_video_path

    def generate_srt_subtitles(self, segments: list, output_srt_path: str):
        """Generate standard SRT subtitle file from translated segments."""
        def format_timestamp(seconds: float) -> str:
            ms = int((seconds - int(seconds)) * 1000)
            s = int(seconds) % 60
            m = (int(seconds) // 60) % 60
            h = int(seconds) // 3600
            return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

        with open(output_srt_path, "w", encoding="utf-8") as f:
            for idx, seg in enumerate(segments, 1):
                start_sec = float(seg.get("start_time", seg.get("start", 0.0)))
                end_sec = float(seg.get("end_time", seg.get("end", start_sec + 1.0)))
                start_str = format_timestamp(start_sec)
                end_str = format_timestamp(end_sec)
                text = seg.get("translated_text", seg.get("source_text", "")).strip()
                f.write(f"{idx}\n{start_str} --> {end_str}\n{text}\n\n")
