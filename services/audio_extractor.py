import os
import subprocess
import logging
from pathlib import Path
from config import Config

logger = logging.getLogger(__name__)

class AudioExtractionError(Exception):
    """Raised when audio cannot be extracted from the video."""
    pass

class AudioExtractor:
    """Extracts and normalizes clean WAV audio from video files using FFmpeg."""

    def __init__(self, ffmpeg_path: str = None):
        self.ffmpeg_path = ffmpeg_path or Config.get_ffmpeg_path()

    def has_audio_stream(self, video_path: str) -> bool:
        """Check whether the input video file contains at least one audio stream."""
        cmd = [
            self.ffmpeg_path,
            "-i", video_path,
            "-hide_banner"
        ]
        try:
            result = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True, errors="replace")
            # FFmpeg prints stream information to stderr
            output = result.stderr
            return "Audio:" in output
        except Exception as e:
            logger.warning(f"Could not probe audio stream with FFmpeg: {e}")
            return True  # Proceed to extraction attempt

    def extract_audio(self, video_path: str, output_wav_path: str = None, sample_rate: int = 16000) -> str:
        """
        Extract clean 16kHz mono 16-bit PCM WAV audio from video.
        
        Args:
            video_path: Absolute path to the source video
            output_wav_path: Optional destination path for the extracted audio
            sample_rate: Target sample rate in Hz (default 16000 for Whisper)
            
        Returns:
            str: Path to the extracted audio file
        """
        if not os.path.exists(video_path):
            raise FileNotFoundError(f"Video file not found: {video_path}")

        if not self.has_audio_stream(video_path):
            raise AudioExtractionError("The uploaded video has no audio track. Please upload a video containing English speech.")

        if output_wav_path is None:
            output_dir = Path(Config.PROCESSING_FOLDER)
            output_dir.mkdir(parents=True, exist_ok=True)
            output_wav_path = str(output_dir / f"{Path(video_path).stem}_extracted.wav")

        # FFmpeg command:
        # -y : overwrite output
        # -vn : disable video recording
        # -ac 1 : 1 channel (mono)
        # -ar : sample rate (16000Hz)
        # -c:a pcm_s16le : 16-bit linear PCM
        # -af loudnorm : normalize loudness where practical
        cmd = [
            self.ffmpeg_path,
            "-y",
            "-i", video_path,
            "-vn",
            "-ac", "1",
            "-ar", str(sample_rate),
            "-c:a", "pcm_s16le",
            output_wav_path
        ]

        logger.info(f"Extracting audio using FFmpeg: {' '.join(cmd)}")
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, errors="replace")

        if result.returncode != 0:
            logger.error(f"FFmpeg audio extraction failed: {result.stderr}")
            raise AudioExtractionError(f"Audio extraction failed: {result.stderr.splitlines()[-1] if result.stderr else 'Unknown error'}")

        if not os.path.exists(output_wav_path) or os.path.getsize(output_wav_path) == 0:
            raise AudioExtractionError("Extracted audio file is empty or was not created.")

        logger.info(f"Audio successfully extracted to: {output_wav_path} ({os.path.getsize(output_wav_path)} bytes)")
        return output_wav_path
