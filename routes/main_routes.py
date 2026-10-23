import os
from pathlib import Path
from flask import Blueprint, render_template, abort, send_from_directory
from config import Config
from database.db import get_job, list_jobs, get_segments, get_output_files

main_bp = Blueprint("main", __name__)

@main_bp.route("/")
def index():
    """Home / Landing page."""
    return render_template(
        "index.html",
        languages=Config.SUPPORTED_LANGUAGES,
        page_title="BhashaDub AI — AI-Powered Video Dubbing"
    )

@main_bp.route("/dubbing")
def dubbing():
    """Studio page: Upload video, select target Indian language, start dubbing."""
    return render_template(
        "dubbing.html",
        languages=Config.SUPPORTED_LANGUAGES,
        page_title="Dubbing Studio — BhashaDub AI"
    )

@main_bp.route("/processing/<job_id>")
def processing(job_id: str):
    """Real-time processing status monitor with live SSE connection."""
    job = get_job(job_id)
    if not job:
        abort(404, description="Dubbing job not found.")
    
    lang_info = Config.SUPPORTED_LANGUAGES.get(job["target_language"], {"name": job["target_language"]})
    segments = get_segments(job_id)
    return render_template(
        "processing.html",
        job=job,
        lang_info=lang_info,
        segments=segments,
        page_title=f"Processing #{job_id} — BhashaDub AI"
    )

@main_bp.route("/transcript/<job_id>")
def transcript(job_id: str):
    """Transcript review & manual correction editor before or after TTS."""
    job = get_job(job_id)
    if not job:
        abort(404, description="Dubbing job not found.")
        
    segments = get_segments(job_id)
    lang_info = Config.SUPPORTED_LANGUAGES.get(job["target_language"], {"name": job["target_language"]})
    
    return render_template(
        "transcript.html",
        job=job,
        segments=segments,
        lang_info=lang_info,
        page_title=f"Transcript Editor #{job_id} — BhashaDub AI"
    )

@main_bp.route("/result/<job_id>")
def result(job_id: str):
    """Dubbing result dashboard: player, comparison, evaluation metrics, downloads."""
    job = get_job(job_id)
    if not job:
        abort(404, description="Dubbing job not found.")

    outputs = get_output_files(job_id)
    dubbed = next((o for o in outputs if o["file_type"] == "dubbed_video"), None)
    lang_info = Config.SUPPORTED_LANGUAGES.get(job["target_language"], {"name": job["target_language"]})
    
    # Original video web path
    original_video_url = f"/uploads/{Path(job['original_filepath']).name}"

    return render_template(
        "result.html",
        job=job,
        lang_info=lang_info,
        dubbed_video=dubbed,
        original_video_url=original_video_url,
        page_title=f"Dubbed Result #{job_id} — BhashaDub AI"
    )

@main_bp.route("/history")
def history():
    """Recent dubbing jobs list."""
    jobs = list_jobs(limit=50)
    return render_template(
        "history.html",
        jobs=jobs,
        languages=Config.SUPPORTED_LANGUAGES,
        page_title="Dubbing History — BhashaDub AI"
    )

# Static file serving for uploaded original videos so HTML5 video player can preview them
@main_bp.route("/uploads/<filename>")
def serve_upload(filename):
    resp = send_from_directory(Config.UPLOAD_FOLDER, filename, conditional=True)
    resp.headers["Accept-Ranges"] = "bytes"
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp

# Direct streaming endpoint for finalized dubbed output videos
@main_bp.route("/outputs/<filename>")
def serve_output(filename):
    resp = send_from_directory(Config.OUTPUT_FOLDER, filename, conditional=True)
    resp.headers["Accept-Ranges"] = "bytes"
    resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp
