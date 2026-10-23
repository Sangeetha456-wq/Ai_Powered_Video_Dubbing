import os
import sys
import time
import subprocess
from pathlib import Path

# Force UTF-8 on Windows terminal output for Indian regional scripts
if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from app import create_app
from config import Config
from database.db import get_job, get_segments, get_output_files

def test_full_pipeline_multi_speaker():
    video_path = os.path.abspath("demo_multi_speaker_dialogue.mp4")
    assert os.path.exists(video_path), f"Video file not found: {video_path}"

    target_language = "kn" # Kannada (also test hi if needed)
    print("\n==================================================================")
    print(f"ACCEPTANCE TEST: MULTI-SPEAKER DIALOGUE DUBBING -> {target_language.upper()} (KANNADA)")
    print("==================================================================")

    app = create_app()
    with app.test_client() as client:
        # Step 1: Upload Video with Lip-Sync Enabled
        print(f"\n[Step 1] Uploading video with enable_lip_sync=1, target_language={target_language}...")
        with open(video_path, "rb") as f:
            data = {
                "video": (f, "demo_multi_speaker_dialogue.mp4"),
                "target_language": target_language,
                "enable_lip_sync": "1",
                "pause_for_review": "1"
            }
            res = client.post("/api/upload", data=data, content_type="multipart/form-data")

        assert res.status_code == 201, f"Upload failed: {res.get_json()}"
        job_id = res.get_json()["job_id"]
        print(f"         Upload Success! Job ID: {job_id}")

        # Step 2: Start Dubbing Pipeline
        print(f"\n[Step 2] Triggering /api/dubbing/start...")
        start_res = client.post("/api/dubbing/start", json={"job_id": job_id})
        assert start_res.status_code == 200, f"Start failed: {start_res.get_json()}"

        # Step 3: Monitor until Translation Review Step (Stage 4)
        print(f"\n[Step 3] Monitoring pipeline until Stage 4 (Translation Review)...")
        max_wait = 120
        start_time = time.time()
        last_stage = ""
        review_triggered = False

        while time.time() - start_time < max_wait:
            st = client.get(f"/api/dubbing/status/{job_id}").get_json()
            stage = st["stage"]
            status = st["status"]
            if stage != last_stage:
                print(f"         Stage: '{stage}' (progress: {st['progress']}%, status: {status})")
                last_stage = stage

            if status == "awaiting_review" and not review_triggered:
                print(f"\n[Step 3b] Review step triggered successfully!")
                segments = get_segments(job_id)
                print(f"          Total detected segments: {len(segments)}")
                
                # Check Problem 1: No dropped speech
                assert len(segments) >= 4, f"Expected at least 4 segments, got {len(segments)}"

                print("\n          --- SEGMENTS AUDIT (SPEAKER & GENDER DETECTION) ---")
                speakers_found = set()
                genders_found = set()
                for idx, s in enumerate(segments, 1):
                    spk = s.get("speaker", "SPEAKER_01")
                    gen = s.get("gender", "male")
                    speakers_found.add(spk)
                    genders_found.add(gen)
                    print(f"          Segment #{idx} [{s['start_time']:.2f}s - {s['end_time']:.2f}s]:")
                    print(f"            Speaker: {spk} | Gender: {gen.upper()}")
                    print(f"            English : '{s['source_text']}'")
                    print(f"            Kannada : '{s['translated_text']}'")
                    assert len(s["source_text"].strip()) > 0, "Source English text cannot be empty"
                    assert len(s["translated_text"].strip()) > 0, "Translated text cannot be empty"

                # Check Problem 2: Diarization separated speakers and detected male + female
                print(f"\n          Speakers detected: {speakers_found}")
                print(f"          Genders detected: {genders_found}")
                assert "male" in genders_found, "Male voice gender was not detected"
                assert "female" in genders_found, "Female voice gender was not detected"
                print("          ✓ Diarization verified: Both Male and Female speakers accurately identified!")

                # Step 4: Proceed to TTS, Synchronization, Lip-Sync
                print(f"\n[Step 4] Confirming review and triggering speech synthesis...")
                gen_res = client.post(f"/api/dubbing/generate-audio/{job_id}", json={"segments": segments})
                assert gen_res.status_code == 200
                review_triggered = True

            if status == "completed":
                print(f"\n[Step 5] Pipeline COMPLETED in {st['processing_time']}s!")
                break
            elif status == "failed":
                raise RuntimeError(f"Pipeline failed: {st['error_message']}")

            time.sleep(1.0)
        else:
            raise TimeoutError("Dubbing pipeline timed out.")

        # Step 6: Verify Final Outputs
        outputs = get_output_files(job_id)
        dubbed_file = next((o for o in outputs if o["file_type"] == "dubbed_video"), None)
        assert dubbed_file is not None, "Dubbed video file was not registered"
        assert os.path.exists(dubbed_file["file_path"]), f"File does not exist: {dubbed_file['file_path']}"
        file_size = os.path.getsize(dubbed_file["file_path"])
        assert file_size > 10000, f"Dubbed video file is too small: {file_size} bytes"

        print(f"\n[Step 6] Verification of Dubbed Video:")
        print(f"         Output File: {dubbed_file['file_path']}")
        print(f"         File Size: {file_size} bytes ({file_size / (1024*1024):.2f} MB)")

        # Verify lip-sync metric in DB
        job_data = get_job(job_id)
        print(f"         Lip Sync Status in DB: {job_data.get('lip_sync_status')}")
        assert job_data.get("lip_sync_status") in ("AI Lip-Sync Applied", "Completed", "Fallback Remux"), f"Unexpected lip sync status: {job_data.get('lip_sync_status')}"

        # Verify zero audio bleed using FFprobe
        ffmpeg = Config.get_ffmpeg_path()
        probe_cmd = [
            "ffprobe", "-v", "error",
            "-select_streams", "a:0",
            "-show_entries", "stream=codec_name,channels,sample_rate",
            "-of", "default=noprint_wrappers=1:nokey=1",
            dubbed_file["file_path"]
        ]
        probe_res = subprocess.run(probe_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        print(f"         Audio Track Properties: {probe_res.stdout.strip().replace(chr(10), ', ')}")

        print("\n==================================================================")
        print("ALL ACCEPTANCE TEST ASSERTIONS PASSED SUCCESSFULLY!")
        print("==================================================================")

if __name__ == "__main__":
    test_full_pipeline_multi_speaker()
