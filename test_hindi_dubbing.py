import os
import sys
import time
from pathlib import Path

if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from app import create_app
from database.db import get_job, get_segments, get_output_files

def test_hindi():
    video_path = os.path.abspath("demo_multi_speaker_dialogue.mp4")
    assert os.path.exists(video_path)

    app = create_app()
    with app.test_client() as client:
        print("[1] Uploading video for HINDI ('hi') dubbing...")
        with open(video_path, "rb") as f:
            res = client.post("/api/upload", data={"video": (f, "demo_multi_speaker_dialogue.mp4"), "target_language": "hi", "enable_lip_sync": "1", "pause_for_review": "0"}, content_type="multipart/form-data")
        job_id = res.get_json()["job_id"]
        print(f"    Job ID: {job_id}")

        print("[2] Triggering /api/dubbing/start...")
        client.post("/api/dubbing/start", json={"job_id": job_id})

        print("[3] Waiting for completion...")
        for _ in range(120):
            st = client.get(f"/api/dubbing/status/{job_id}").get_json()
            if st["status"] == "completed":
                print(f"    Dubbing completed in {st['processing_time']}s!")
                break
            elif st["status"] == "failed":
                raise RuntimeError(f"Failed: {st['error_message']}")
            time.sleep(1.0)
        else:
            raise TimeoutError("Timed out")

        segments = get_segments(job_id)
        print(f"\n[4] Verified {len(segments)} segments in Hindi:")
        for idx, s in enumerate(segments, 1):
            print(f"    #{idx} [{s['speaker']}, {s['gender'].upper()}]: '{s['source_text']}' -> '{s['translated_text']}'")
            assert len(s["translated_text"]) > 0

        outputs = get_output_files(job_id)
        dubbed = next((o for o in outputs if o["file_type"] == "dubbed_video"), None)
        assert dubbed and os.path.exists(dubbed["file_path"])
        print(f"\n[5] Hindi dubbed video output: {dubbed['file_path']} ({os.path.getsize(dubbed['file_path'])} bytes)")
        print("✓ HINDI DUBBING VERIFIED SUCCESSFULLY!")

if __name__ == "__main__":
    test_hindi()
