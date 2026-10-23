import os
import pytest
from pathlib import Path
from pydub import AudioSegment
from config import Config
from services.audio_extractor import AudioExtractor, AudioExtractionError

@pytest.fixture
def sample_video_with_audio(tmp_path):
    """Generate a valid test MP4 video with a tone audio track using FFmpeg."""
    ffmpeg = Config.get_ffmpeg_path()
    video_path = str(tmp_path / "test_sample.mp4")
    
    import subprocess
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=25",
        "-f", "lavfi", "-i", "sine=frequency=1000:duration=3",
        "-c:v", "libx264", "-c:a", "aac",
        "-shortest", video_path
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return video_path

@pytest.fixture
def silent_video(tmp_path):
    """Generate a video with NO audio stream."""
    ffmpeg = Config.get_ffmpeg_path()
    video_path = str(tmp_path / "test_silent.mp4")
    
    import subprocess
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=2:size=320x240:rate=25",
        "-c:v", "libx264",
        video_path
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return video_path

def test_audio_extraction_success(sample_video_with_audio, tmp_path):
    extractor = AudioExtractor()
    out_wav = str(tmp_path / "extracted.wav")
    
    result_path = extractor.extract_audio(sample_video_with_audio, out_wav)
    assert os.path.exists(result_path)
    assert os.path.getsize(result_path) > 0
    
    # Verify properties: 16000 Hz, mono
    sound = AudioSegment.from_file(result_path)
    assert sound.frame_rate == 16000
    assert sound.channels == 1
    assert len(sound) >= 2500  # at least ~2.5-3 seconds

def test_has_audio_stream_detection(sample_video_with_audio, silent_video):
    extractor = AudioExtractor()
    assert extractor.has_audio_stream(sample_video_with_audio) is True
    assert extractor.has_audio_stream(silent_video) is False

def test_silent_video_raises_error(silent_video, tmp_path):
    extractor = AudioExtractor()
    out_wav = str(tmp_path / "silent_out.wav")
    with pytest.raises(AudioExtractionError):
        extractor.extract_audio(silent_video, out_wav)
