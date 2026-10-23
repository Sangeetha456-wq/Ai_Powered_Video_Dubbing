import os
import pytest
import subprocess
from pydub import AudioSegment
from config import Config
from services.video_service import VideoService

@pytest.fixture
def dummy_video(tmp_path):
    ffmpeg = Config.get_ffmpeg_path()
    v_path = str(tmp_path / "dummy_vid.mp4")
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=4:size=640x360:rate=25",
        "-c:v", "libx264",
        v_path
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return v_path

@pytest.fixture
def dummy_audio(tmp_path):
    a_path = str(tmp_path / "dummy_sound.wav")
    sound = AudioSegment.silent(duration=4000)
    sound.export(a_path, format="wav")
    return a_path

def test_get_video_metadata(dummy_video):
    service = VideoService()
    meta = service.get_video_metadata(dummy_video)
    assert meta["duration"] >= 3.8
    assert "640x360" in meta["resolution"]
    assert meta["fps"] == 25.0

def test_merge_audio_video(dummy_video, dummy_audio, tmp_path):
    service = VideoService()
    out_mp4 = str(tmp_path / "merged_output.mp4")
    
    result_path = service.merge_audio_video(dummy_video, dummy_audio, out_mp4)
    assert os.path.exists(result_path)
    assert os.path.getsize(result_path) > 0

def test_generate_srt_subtitles(tmp_path):
    service = VideoService()
    segments = [
        {"start": 0.0, "end": 2.5, "source_text": "Hello", "translated_text": "ನಮಸ್ಕಾರ"},
        {"start": 3.0, "end": 5.0, "source_text": "Welcome", "translated_text": "ಸ್ವಾಗತ"}
    ]
    srt_file = str(tmp_path / "test.srt")
    service.generate_srt_subtitles(segments, srt_file)
    assert os.path.exists(srt_file)
    with open(srt_file, "r", encoding="utf-8") as f:
        content = f.read()
    assert "00:00:00,000 --> 00:00:02,500" in content
    assert "ನಮಸ್ಕಾರ" in content
    assert "ಸ್ವಾಗತ" in content
