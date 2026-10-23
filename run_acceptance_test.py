import os
import sys
import time
from pathlib import Path

# Force UTF-8 on Windows terminal output for Indian regional scripts
if sys.stdout.encoding != "utf-8":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from app import create_app
from database.db import get_job, get_segments, get_output_files

def run_test_pipeline(video_path: str, target_language: str, job_label: str):
    print(f"\n==================================================")
    print(f"ACCEPTANCE TEST: Dubbing '{Path(video_path).name}' -> {target_language.upper()}")
    print(f"==================================================")
    
    app = create_app()
    with app.test_client() as client:
        # Step 1: Upload Video
        print(f"[Step 1] Uploading video to /api/upload with target={target_language}...")
        with open(video_path, "rb") as f:
            data = {
                "video": (f, Path(video_path).name),
                "target_language": target_language,
                "enable_lip_sync": "0"
            }
            res = client.post("/api/upload", data=data, content_type="multipart/form-data")
        
        assert res.status_code == 201, f"Upload failed: {res.get_json()}"
        res_data = res.get_json()
        job_id = res_data["job_id"]
        print(f"         Upload Success! Job ID: {job_id}, Video duration: {res_data['metadata']['duration']}s")

        # Step 2: Start Dubbing Pipeline
        print(f"[Step 2] Triggering /api/dubbing/start for job #{job_id}...")
        start_res = client.post("/api/dubbing/start", json={"job_id": job_id})
        assert start_res.status_code == 200, f"Start failed: {start_res.get_json()}"
        print(f"         Pipeline triggered successfully in background thread.")

        # Step 3: Monitor Live Status (Review Step and Finalization)
        print(f"[Step 3] Monitoring pipeline status via /api/dubbing/status/{job_id}...")
        max_wait = 90
        start_wait = time.time()
        last_stage = ""
        review_triggered = False

        while time.time() - start_wait < max_wait:
            status_res = client.get(f"/api/dubbing/status/{job_id}")
            assert status_res.status_code == 200
            st_data = status_res.get_json()
            stage = st_data["stage"]
            progress = st_data["progress"]
            status = st_data["status"]

            if stage != last_stage:
                print(f"         [Progress {progress}%] Stage: {stage} (Status: {status})")
                last_stage = stage

            if status == "awaiting_review" and not review_triggered:
                print(f"\n[Step 3b] Pipeline PAUSED at Stage 4 for Translation Review!")
                segments = get_segments(job_id)
                print(f"          Inspecting side-by-side translation review ({len(segments)} segments):")
                for s in segments:
                    print(f"          - Source (EN) : {s['source_text']}")
                    print(f"          - Target ({target_language.upper()}): {s['translated_text']}")
                    assert len(s["source_text"]) > 0
                    assert len(s["translated_text"]) > 0

                print(f"          Clicking 'Generate Dubbed Audio' -> POST /api/dubbing/generate-audio/{job_id}...")
                gen_res = client.post(f"/api/dubbing/generate-audio/{job_id}", json={"segments": segments})
                assert gen_res.status_code == 200
                review_triggered = True

            if status == "completed":
                print(f"\n[Step 4] Pipeline COMPLETED in {st_data['processing_time']} seconds!")
                break
            elif status == "failed":
                raise RuntimeError(f"Pipeline failed: {st_data['error_message']}")

            time.sleep(1.0)
        else:
            raise TimeoutError("Dubbing pipeline timed out after 90 seconds.")

        # Step 5: Verify Transcripts and Translations
        segments = get_segments(job_id)
        print(f"[Step 5] Checking Transcript & Translation Segments ({len(segments)} segments):")
        for idx, seg in enumerate(segments, 1):
            print(f"         Segment #{idx} [{seg['start_time']:.1f}s - {seg['end_time']:.1f}s]:")
            print(f"           Source (English): {seg['source_text']}")
            print(f"           Dubbed ({target_language}): {seg['translated_text']}")
            assert len(seg["translated_text"]) > 0

        # Step 6: Verify Final Video Output
        outputs = get_output_files(job_id)
        dubbed_file = next((o for o in outputs if o["file_type"] == "dubbed_video"), None)
        assert dubbed_file is not None, "Dubbed video record not found in database"
        assert os.path.exists(dubbed_file["file_path"]), f"File does not exist: {dubbed_file['file_path']}"
        file_size = os.path.getsize(dubbed_file["file_path"])
        assert file_size > 50000, f"Dubbed video file is too small ({file_size} bytes)"

        print(f"[Step 6] Final Dubbed Video Created:")
        print(f"         File: {dubbed_file['file_path']}")
        print(f"         Size: {file_size / (1024*1024):.2f} MB")

        # Step 7: Verify Download Endpoint
        dl_res = client.get(f"/api/dubbing/download/{job_id}?download=1")
        assert dl_res.status_code == 200
        assert dl_res.content_type == "video/mp4"
        print(f"[Step 7] Download endpoint /api/dubbing/download/{job_id} confirmed streamable!")

        # Step 8: Verify AI Evaluation Metrics
        result_res = client.get(f"/api/dubbing/result/{job_id}")
        assert result_res.status_code == 200
        result_data = result_res.get_json()
        metrics = result_data["metrics"]
        print(f"[Step 8] AI Evaluation Metrics:")
        print(f"         • ASR Word Error Rate (WER) : {metrics['wer']:.4f}")
        print(f"         • BLEU Translation Score    : {metrics['bleu']:.2f}")
        print(f"         • Estimated Speech MOS      : {metrics['mos']:.2f} / 5.0")
        print(f"         • Audio-Video Sync Offset   : {metrics['sync_offset_ms']:.1f} ms")

        print(f"\n>>> ACCEPTANCE TEST PASSED FOR {target_language.upper()}! <<<")
        return job_id

if __name__ == "__main__":
    demo_video = str(Path(__file__).parent / "demo_english_tutorial.mp4")
    
    # 1. Test Kannada (kn) as requested in Section 31
    job_kn = run_test_pipeline(demo_video, target_language="kn", job_label="Kannada Acceptance Test")
    
    # 2. Test Hindi (hi) as requested in Section 31
    job_hi = run_test_pipeline(demo_video, target_language="hi", job_label="Hindi Acceptance Test")
    
    print("\n=======================================================")
    print("ALL ACCEPTANCE TESTS COMPLETED SUCCESSFULLY!")
    print("=======================================================")
