import os
import time
import subprocess
import pytest
from pathlib import Path
from pydub import AudioSegment
from config import Config
from database.db import init_db, create_job, get_job, get_output_files, get_segments
from services.pipeline_manager import PipelineManager

@pytest.fixture
def integrated_test_video(tmp_path):
    """Generate a realistic test video containing spoken-tone audio."""
    ffmpeg = Config.get_ffmpeg_path()
    v_path = str(tmp_path / "english_tutorial.mp4")
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", "testsrc=duration=5:size=640x360:rate=25",
        "-f", "lavfi", "-i", "sine=frequency=440:duration=5",
        "-c:v", "libx264", "-c:a", "aac",
        "-shortest", v_path
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return v_path

def test_full_dubbing_pipeline_kannada(integrated_test_video, tmp_path):
    """
    Verifies full end-to-end pipeline:
    Input Video -> Audio Extraction -> ASR -> NMT (Kannada) -> TTS -> Sync -> Output Video
    """
    init_db()
    import uuid
    job_id = f"test_{uuid.uuid4().hex[:8]}"
    
    # 1. Register job in database
    job = create_job(
        job_id=job_id,
        original_filename="english_tutorial.mp4",
        original_filepath=integrated_test_video,
        target_language="kn",
        enable_lip_sync=False,
        pause_for_review=False
    )
    assert job is not None
    assert job["target_language"] == "kn"

    # 2. Run dubbing pipeline synchronously in worker
    mgr = PipelineManager()
    mgr._run_pipeline(job_id)

    # 3. Verify final job state
    completed_job = get_job(job_id)
    assert completed_job["status"] == "completed"
    assert completed_job["progress"] == 100
    assert completed_job["processing_time"] > 0

    # 4. Verify transcript and translation segments exist
    segments = get_segments(job_id)
    assert len(segments) > 0
    assert segments[0]["start_time"] >= 0.0
    assert segments[0]["end_time"] > segments[0]["start_time"]
    assert len(segments[0]["translated_text"]) > 0

    # 5. Verify output artifacts
    outputs = get_output_files(job_id)
    types = [o["file_type"] for o in outputs]
    assert "extracted_audio" in types
    assert "dubbed_audio" in types
    assert "dubbed_video" in types
    assert "subtitles_srt" in types

    dubbed_video = next(o for o in outputs if o["file_type"] == "dubbed_video")
    assert os.path.exists(dubbed_video["file_path"])
    assert os.path.getsize(dubbed_video["file_path"]) > 0

    # 6. Verify evaluation metrics were computed
    assert completed_job["mos_score"] is not None
    assert completed_job["bleu_score"] is not None
    assert completed_job["sync_offset_ms"] is not None
