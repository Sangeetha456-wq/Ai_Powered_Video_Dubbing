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

def run_comprehensive_dubbing_test(target_language="kn"):
    video_path = os.path.abspath("demo_comprehensive_lecture.mp4")
    assert os.path.exists(video_path), f"Test video not found: {video_path}"

    print("\n==================================================================")
    print(f"COMPREHENSIVE FINAL ACCEPTANCE TEST: 1-2 MINUTE LECTURE DUBBING -> {target_language.upper()}")
    print("==================================================================")

    app = create_app()
    with app.test_client() as client:
        # Step 1: Upload Video
        print(f"\n[Step 1] Uploading 1m 9s video ({video_path}) with target_language={target_language}, enable_lip_sync=1...")
        with open(video_path, "rb") as f:
            data = {
                "video": (f, "demo_comprehensive_lecture.mp4"),
                "target_language": target_language,
                "enable_lip_sync": "1",
                "pause_for_review": "1"
            }
            res = client.post("/api/upload", data=data, content_type="multipart/form-data")

        assert res.status_code == 201, f"Upload failed: {res.get_json()}"
        job_id = res.get_json()["job_id"]
        meta = res.get_json()["metadata"]
        print(f"         Upload Success! Job ID: {job_id} | Duration: {meta['duration']}s | Resolution: {meta['resolution']}")

        # Step 2: Start Dubbing Pipeline
        print(f"\n[Step 2] Triggering /api/dubbing/start...")
        start_res = client.post("/api/dubbing/start", json={"job_id": job_id})
        assert start_res.status_code == 200, f"Start failed: {start_res.get_json()}"

        # Step 3: Monitor until Translation Review Step
        print(f"\n[Step 3] Monitoring pipeline until Stage 4 (Translation Review)...")
        max_wait = 300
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
                num_detected = len(segments)
                print(f"          Total detected Whisper segments: {num_detected}")
                
                # Check that all sentences were captured (at least 10 segments for the 12 sentences)
                assert num_detected >= 10, f"Expected at least 10 segments, got {num_detected}"

                print("\n          --- SENTENCE-BY-SENTENCE AUDIT ---")
                speakers_found = set()
                genders_found = set()
                for idx, s in enumerate(segments, 1):
                    spk = s.get("speaker", "SPEAKER_01")
                    gen = s.get("gender", "male")
                    speakers_found.add(spk)
                    genders_found.add(gen)
                    src = s.get("source_text", "").strip()
                    trans = s.get("translated_text", "").strip()
                    print(f"          #{idx:02d} [{s['start_time']:5.2f}s - {s['end_time']:5.2f}s] ({spk}, {gen.upper()}):")
                    print(f"               EN: '{src}'")
                    print(f"               {target_language.upper()}: '{trans}'")
                    assert len(src) > 0, f"Segment #{idx} English text is empty!"
                    assert len(trans) > 0, f"Segment #{idx} Translated text is empty!"

                assert "male" in genders_found and "female" in genders_found, "Both male and female voices should be detected"
                print(f"\n          ✓ Diarization verified: Speakers={speakers_found}, Genders={genders_found}")

                # Step 4: Proceed with Speech Synthesis
                print(f"\n[Step 4] Confirming review and generating dubbed audio...")
                gen_res = client.post(f"/api/dubbing/generate-audio/{job_id}", json={"segments": segments})
                assert gen_res.status_code == 200
                review_triggered = True

            if status == "completed":
                print(f"\n[Step 5] Pipeline COMPLETED in {st['processing_time']}s!")
                break
            elif status == "failed":
                raise RuntimeError(f"Pipeline failed: {st['error_message']}")

            time.sleep(1.5)
        else:
            raise TimeoutError("Dubbing pipeline timed out.")

        # Step 6: Verify Outputs and Completeness
        segments = get_segments(job_id)
        outputs = get_output_files(job_id)
        dubbed_file = next((o for o in outputs if o["file_type"] == "dubbed_video"), None)
        dubbed_audio = next((o for o in outputs if o["file_type"] == "dubbed_audio"), None)

        assert dubbed_file is not None, "Dubbed video file missing"
        assert os.path.exists(dubbed_file["file_path"]), "Dubbed video path does not exist"
        file_size = os.path.getsize(dubbed_file["file_path"])
        assert file_size > 50000, f"Dubbed video file size suspiciously small: {file_size}"

        # Segment counts verification
        num_asr = len(segments)
        num_trans = sum(1 for s in segments if s.get("translated_text", "").strip())
        temp_audio_dir = Path(Config.PROCESSING_FOLDER) / job_id
        tts_files = list(temp_audio_dir.glob("seg_*.wav"))
        num_tts = len(tts_files)
        missing_count = num_asr - num_tts

        job_info = get_job(job_id)
        dur = meta["duration"]

        print("\n==================================================================")
        print("PIPELINE COMPLETENESS FINAL REPORT")
        print("==================================================================")
        print(f"Video duration: {int(dur//60)}:{int(dur%60):02d} ({dur:.1f}s)")
        print(f"Speech segments detected : {num_asr}")
        print(f"Segments translated      : {num_trans}")
        print(f"TTS segments generated   : {num_tts}")
        print(f"Missing segments         : {missing_count}")
        print("\nStatus:")
        print(f"✓ 100% speech translated ({num_trans}/{num_asr})")
        print(f"✓ 100% TTS generated ({num_tts}/{num_asr})")
        print(f"✓ 100% segments included in final audio ({num_tts}/{num_asr})")
        print(f"✓ Lip-Sync: {job_info.get('lip_sync_status')}")
        print(f"✓ Final Dubbed Video: {dubbed_file['file_path']} ({file_size / (1024*1024):.2f} MB)")
        print("==================================================================")

        assert missing_count == 0, f"Failure: {missing_count} segments were missing!"
        assert num_asr == num_trans == num_tts, f"Mismatch in segment counts: ASR={num_asr}, Trans={num_trans}, TTS={num_tts}"

if __name__ == "__main__":
    run_comprehensive_dubbing_test("kn")
