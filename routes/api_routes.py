import os
import uuid
import json
import logging
from pathlib import Path
from flask import Blueprint, request, jsonify, Response, send_file, current_app
from werkzeug.utils import secure_filename
from config import Config
from database.db import (
    create_job, get_job, update_job_status, list_jobs,
    get_segments, update_segment_text, get_output_files
)
from services.pipeline_manager import (
    PipelineManager, register_listener, unregister_listener
)
from services.video_service import VideoService

logger = logging.getLogger(__name__)
api_bp = Blueprint("api", __name__, url_prefix="/api")
pipeline_mgr = PipelineManager()
video_svc = VideoService()

def allowed_file(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in Config.ALLOWED_EXTENSIONS

@api_bp.route("/upload", methods=["POST"])
def upload_video():
    """Upload a video file, validate format/size, probe metadata, and create job entry."""
    if "video" not in request.files:
        return jsonify({"success": False, "error": "No video file provided in request"}), 400

    file = request.files["video"]
    if file.filename == "":
        return jsonify({"success": False, "error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify({
            "success": False, 
            "error": f"Unsupported format. Allowed formats: {', '.join(Config.ALLOWED_EXTENSIONS).upper()}"
        }), 400

    target_language = request.form.get("target_language", "hi")
    if target_language not in Config.SUPPORTED_LANGUAGES:
        return jsonify({"success": False, "error": f"Unsupported target language '{target_language}'"}), 400

    enable_lip_sync = request.form.get("enable_lip_sync", "0") in ("1", "true", "True")
    pause_for_review = request.form.get("pause_for_review", "1") in ("1", "true", "True")

    # Generate secure randomized filename
    original_filename = secure_filename(file.filename)
    job_id = str(uuid.uuid4())[:8]
    ext = original_filename.rsplit(".", 1)[1].lower()
    save_filename = f"{job_id}_{original_filename}"
    save_path = os.path.join(Config.UPLOAD_FOLDER, save_filename)

    Config.init_directories()
    file.save(save_path)

    # Check file size & corruption
    file_size = os.path.getsize(save_path)
    if file_size == 0:
        os.remove(save_path)
        return jsonify({"success": False, "error": "Uploaded video file is empty."}), 400

    # Probe duration and video info
    meta = video_svc.get_video_metadata(save_path)

    # Create record in SQLite
    create_job(
        job_id=job_id,
        original_filename=original_filename,
        original_filepath=save_path,
        target_language=target_language,
        enable_lip_sync=enable_lip_sync,
        pause_for_review=pause_for_review
    )

    return jsonify({
        "success": True,
        "job_id": job_id,
        "filename": original_filename,
        "target_language": target_language,
        "metadata": meta
    }), 201


@api_bp.route("/dubbing/start", methods=["POST"])
def start_dubbing():
    """Trigger background dubbing pipeline for an uploaded video."""
    data = request.get_json() or {}
    job_id = data.get("job_id") or request.form.get("job_id")

    if not job_id:
        return jsonify({"success": False, "error": "Missing job_id"}), 400

    job = get_job(job_id)
    if not job:
        return jsonify({"success": False, "error": "Job not found"}), 404

    # Allow changing target language at start if requested
    new_lang = data.get("target_language")
    if new_lang and new_lang in Config.SUPPORTED_LANGUAGES:
        from database.db import get_db_connection
        with get_db_connection() as conn:
            conn.execute("UPDATE dubbing_jobs SET target_language = ? WHERE id = ?", (new_lang, job_id))
            conn.commit()

    pipeline_mgr.start_pipeline_async(job_id)

    return jsonify({
        "success": True,
        "job_id": job_id,
        "status": "processing",
        "message": "AI Dubbing pipeline initiated in background."
    })


@api_bp.route("/dubbing/status/<job_id>", methods=["GET"])
def get_status(job_id: str):
    """Fetch current execution status and progress of a dubbing job."""
    job = get_job(job_id)
    if not job:
        return jsonify({"success": False, "error": "Job not found"}), 404

    return jsonify({
        "success": True,
        "job_id": job["id"],
        "status": job["status"],
        "stage": job["current_stage"],
        "progress": job["progress"],
        "target_language": job["target_language"],
        "processing_time": job["processing_time"],
        "error_message": job["error_message"]
    })


@api_bp.route("/dubbing/stream/<job_id>", methods=["GET"])
def stream_status(job_id: str):
    """Server-Sent Events (SSE) stream for live stage updates."""
    job = get_job(job_id)
    if not job:
        return jsonify({"success": False, "error": "Job not found"}), 404

    def event_stream():
        q = register_listener(job_id)
        # Send initial state immediately
        initial = {
            "job_id": job["id"],
            "stage": job["current_stage"],
            "progress": job["progress"],
            "status": job["status"],
            "message": f"Connected to job stream ({job['status']})"
        }
        yield f"data: {json.dumps(initial)}\n\n"

        try:
            while True:
                try:
                    event = q.get(timeout=25.0)
                    yield f"data: {json.dumps(event)}\n\n"
                    if event.get("status") in ("completed", "failed", "cancelled"):
                        break
                except Exception:
                    # Heartbeat keep-alive comment
                    yield ": ping\n\n"
        finally:
            unregister_listener(job_id, q)

    return Response(event_stream(), mimetype="text/event-stream")


@api_bp.route("/dubbing/transcript/<job_id>", methods=["GET", "POST"])
def handle_transcript(job_id: str):
    """Get segments or save user edits to transcripts."""
    job = get_job(job_id)
    if not job:
        return jsonify({"success": False, "error": "Job not found"}), 404

    if request.method == "GET":
        segments = get_segments(job_id)
        return jsonify({
            "success": True,
            "job_id": job_id,
            "target_language": job["target_language"],
            "segments": segments
        })

    # POST: Update edited segments
    data = request.get_json() or {}
    updated_segments = data.get("segments", [])
    for seg in updated_segments:
        seg_id = seg.get("id")
        if seg_id:
            update_segment_text(
                segment_id=seg_id,
                source_text=seg.get("source_text"),
                translated_text=seg.get("translated_text"),
                speaker=seg.get("speaker"),
                gender=seg.get("gender")
            )

    return jsonify({
        "success": True,
        "message": "Transcript segments updated successfully."
    })


@api_bp.route("/dubbing/generate-audio/<job_id>", methods=["POST"])
@api_bp.route("/dubbing/redub/<job_id>", methods=["POST"])
def generate_audio_video(job_id: str):
    """
    Generate regional TTS speech, synchronize with original video, and produce final dubbed MP4.
    Accepts optional updated transcript segments.
    """
    job = get_job(job_id)
    if not job:
        return jsonify({"success": False, "error": "Job not found"}), 404

    data = request.get_json() or {}
    updated_segments = data.get("segments", [])
    for seg in updated_segments:
        seg_id = seg.get("id")
        if seg_id:
            update_segment_text(
                segment_id=seg_id,
                source_text=seg.get("source_text"),
                translated_text=seg.get("translated_text"),
                speaker=seg.get("speaker"),
                gender=seg.get("gender")
            )

    pipeline_mgr.generate_audio_and_finalize(job_id)
    return jsonify({
        "success": True,
        "job_id": job_id,
        "message": "Generating dubbed audio and finalizing video..."
    })


@api_bp.route("/dubbing/result/<job_id>", methods=["GET"])
def get_result(job_id: str):
    """Return final dubbed video information, evaluation metrics, and file URLs."""
    job = get_job(job_id)
    if not job:
        return jsonify({"success": False, "error": "Job not found"}), 404

    outputs = get_output_files(job_id)
    dubbed_video = next((o for o in outputs if o["file_type"] == "dubbed_video"), None)
    
    lang_info = Config.SUPPORTED_LANGUAGES.get(job["target_language"], {"name": job["target_language"]})

    return jsonify({
        "success": True,
        "job_id": job["id"],
        "status": job["status"],
        "original_filename": job["original_filename"],
        "target_language": job["target_language"],
        "language_name": lang_info.get("name"),
        "processing_time": job["processing_time"],
        "created_at": job["created_at"],
        "completed_at": job["completed_at"],
        "metrics": {
            "wer": job["wer_score"],
            "bleu": job["bleu_score"],
            "mos": job["mos_score"],
            "sync_offset_ms": job["sync_offset_ms"]
        },
        "lip_sync_status": job["lip_sync_status"],
        "download_url": f"/api/dubbing/download/{job_id}",
        "subtitles_url": f"/api/dubbing/subtitles/{job_id}",
        "video_file_size": dubbed_video["file_size"] if dubbed_video else 0
    })


@api_bp.route("/dubbing/download/<job_id>", methods=["GET"])
def download_dubbed_video(job_id: str):
    """Secure video file download and streaming endpoint."""
    job = get_job(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404

    outputs = get_output_files(job_id)
    dubbed = next((o for o in outputs if o["file_type"] == "dubbed_video"), None)
    if not dubbed or not os.path.exists(dubbed["file_path"]):
        return jsonify({"error": "Dubbed video file not found or processing incomplete"}), 404

    as_attachment = request.args.get("download", "0") == "1"
    ext = Path(dubbed["file_path"]).suffix
    download_name = f"BhashaDub_{job['target_language']}_{job['original_filename']}"
    if not download_name.endswith(ext):
        download_name += ext

    response = send_file(
        dubbed["file_path"],
        mimetype="video/mp4",
        as_attachment=as_attachment,
        download_name=download_name,
        conditional=True
    )
    response.headers["Accept-Ranges"] = "bytes"
    response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@api_bp.route("/dubbing/subtitles/<job_id>", methods=["GET"])
def download_subtitles(job_id: str):
    """Download generated SRT subtitles file."""
    outputs = get_output_files(job_id)
    srt = next((o for o in outputs if o["file_type"] == "subtitles_srt"), None)
    if not srt or not os.path.exists(srt["file_path"]):
        return jsonify({"error": "Subtitles not found"}), 404

    return send_file(
        srt["file_path"],
        mimetype="text/plain",
        as_attachment=True,
        download_name=f"{job_id}_subtitles.srt"
    )


@api_bp.route("/dubbing/cancel/<job_id>", methods=["POST"])
def cancel_job(job_id: str):
    """Cancel an active processing job."""
    pipeline_mgr.cancel_job(job_id)
    return jsonify({"success": True, "message": "Job cancellation requested."})


@api_bp.route("/languages", methods=["GET"])
def list_languages():
    """Return dictionary of supported Indian regional languages."""
    return jsonify({
        "success": True,
        "languages": Config.SUPPORTED_LANGUAGES
    })


@api_bp.route("/system/health", methods=["GET"])
def system_health():
    """Check status of system dependencies (FFmpeg, disk, Python)."""
    import shutil
    ffmpeg_path = Config.get_ffmpeg_path()
    ffmpeg_ok = os.path.isfile(ffmpeg_path) if ffmpeg_path else False

    total, used, free = shutil.disk_usage(Config.BASE_DIR)

    return jsonify({
        "status": "healthy" if ffmpeg_ok else "warning",
        "ffmpeg": {
            "path": ffmpeg_path,
            "available": ffmpeg_ok
        },
        "disk_free_gb": round(free / (1024**3), 2),
        "supported_languages_count": len(Config.SUPPORTED_LANGUAGES)
    })
