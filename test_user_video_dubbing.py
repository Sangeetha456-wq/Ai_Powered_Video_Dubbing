import os
import time
import pytest
from pathlib import Path
from app import create_app
from database.db import get_job, get_output_files, get_segments
from services.validation_service import ValidationService

def test_user_uploaded_video_pipeline():
    user_video = os.path.abspath("uploads/6e427ab2_WhatsApp_Video_2026-10-22_at_12.20.17_PM.mp4")
    assert os.path.exists(user_video), f"User video not found at {user_video}"

    app = create_app()
    with app.test_client() as client:
        # Step 1: Upload the user's video with a new job
        with open(user_video, "rb") as f:
            upload_res = client.post(
                "/api/upload",
                data={
                    "video": (f, "WhatsApp_Video_Test.mp4"),
                    "target_language": "kn",
                    "enable_lip_sync": "0",
                    "pause_for_review": "0"
                },
                content_type="multipart/form-data"
            )

        assert upload_res.status_code == 201
        data = upload_res.get_json()
        assert data["success"] is True
        job_id = data["job_id"]
        print(f"\n[Test] Uploaded user video successfully. Created Job ID: {job_id}")

        # Step 2: Start Dubbing
        start_res = client.post("/api/dubbing/start", json={"job_id": job_id})
        assert start_res.status_code == 200

        # Step 3: Monitor until completion
        max_wait = 120
        start_t = time.time()
        final_job = None
        while time.time() - start_t < max_wait:
            time.sleep(2)
            job = get_job(job_id)
            if job["status"] in ("completed", "failed"):
                final_job = job
                break

        assert final_job is not None, "Pipeline timed out"
        assert final_job["status"] == "completed", f"Pipeline failed: {final_job.get('error_message')}"

        # Step 4: Verify output artifacts
        outputs = get_output_files(job_id)
        dubbed_file = next((o for o in outputs if o["file_type"] == "dubbed_video"), None)
        assert dubbed_file is not None, "Dubbed video file missing from output_files table"
        assert os.path.exists(dubbed_file["file_path"]), f"File does not exist on disk: {dubbed_file['file_path']}"

        # Step 5: Run strict validation service
        val_service = ValidationService()
        val_report = val_service.validate_dubbed_output(
            original_path=final_job["original_filepath"],
            dubbed_path=dubbed_file["file_path"],
            expected_job_id=job_id,
            expected_lang="kn"
        )

        print(f"\n[Test] Validation Report: {val_report}")
        assert val_report["valid"] is True
        assert val_report["resolution_preserved"] is True
        assert val_report["visuals_100pct_preserved"] is True
        assert val_report["visual_frame_diff"] < 0.05
        assert val_report["audio_active"] is True
        assert val_report["audio_dbfs"] > -50.0
        assert val_report["duration_matched"] is True

        # Step 6: Verify streaming and range response
        download_res = client.get(f"/api/dubbing/download/{job_id}")
        assert download_res.status_code in (200, 206)
        assert download_res.headers.get("Accept-Ranges") == "bytes"
        assert "no-cache" in download_res.headers.get("Cache-Control", "")

        print(f"[Test] Complete verification PASSED for user video with Job {job_id}!")

if __name__ == "__main__":
    test_user_uploaded_video_pipeline()
