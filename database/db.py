import sqlite3
import os
from pathlib import Path
from config import Config

def get_db_connection():
    """Create and return a thread-safe connection to the SQLite database with Row factory."""
    Config.init_directories()
    conn = sqlite3.connect(Config.DATABASE_PATH, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    """Initialize database tables using schema.sql."""
    schema_path = Path(__file__).parent / "schema.sql"
    with get_db_connection() as conn:
        with open(schema_path, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        try:
            conn.execute("ALTER TABLE dubbing_jobs ADD COLUMN pause_for_review INTEGER DEFAULT 1")
        except sqlite3.OperationalError:
            pass  # column already exists
        try:
            conn.execute("ALTER TABLE transcript_segments ADD COLUMN speaker TEXT DEFAULT 'SPEAKER_01'")
        except sqlite3.OperationalError:
            pass
        try:
            conn.execute("ALTER TABLE transcript_segments ADD COLUMN gender TEXT DEFAULT 'male'")
        except sqlite3.OperationalError:
            pass
        conn.commit()

# --- Job Management Operations ---

def create_job(job_id, original_filename, original_filepath, target_language, enable_lip_sync=False, pause_for_review=True, user_id=None):
    """Insert a new dubbing job into the database."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO dubbing_jobs 
            (id, user_id, original_filename, original_filepath, target_language, status, current_stage, progress, enable_lip_sync, pause_for_review)
            VALUES (?, ?, ?, ?, ?, 'pending', 'Upload received', 5, ?, ?)
            """,
            (job_id, user_id, original_filename, original_filepath, target_language, 1 if enable_lip_sync else 0, 1 if pause_for_review else 0)
        )
        conn.commit()
    return get_job(job_id)

def get_job(job_id):
    """Fetch a single job by its ID."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM dubbing_jobs WHERE id = ?", (job_id,))
        row = cursor.fetchone()
        return dict(row) if row else None

def list_jobs(limit=50):
    """Fetch recent dubbing jobs."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM dubbing_jobs ORDER BY created_at DESC LIMIT ?", (limit,))
        return [dict(row) for row in cursor.fetchall()]

def update_job_status(job_id, status, current_stage=None, progress=None, error_message=None, processing_time=None, completed=False):
    """Update job lifecycle status and progress indicators."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        fields = ["status = ?"]
        params = [status]
        
        if current_stage is not None:
            fields.append("current_stage = ?")
            params.append(current_stage)
        if progress is not None:
            fields.append("progress = ?")
            params.append(progress)
        if error_message is not None:
            fields.append("error_message = ?")
            params.append(error_message)
        if processing_time is not None:
            fields.append("processing_time = ?")
            params.append(processing_time)
        if completed:
            fields.append("completed_at = CURRENT_TIMESTAMP")
            
        params.append(job_id)
        sql = f"UPDATE dubbing_jobs SET {', '.join(fields)} WHERE id = ?"
        cursor.execute(sql, params)
        conn.commit()

def update_job_metrics(job_id, wer_score=None, bleu_score=None, mos_score=None, sync_offset_ms=None, lip_sync_status=None):
    """Store AI evaluation metrics for a job."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        fields = []
        params = []
        if wer_score is not None:
            fields.append("wer_score = ?")
            params.append(round(wer_score, 4))
        if bleu_score is not None:
            fields.append("bleu_score = ?")
            params.append(round(bleu_score, 4))
        if mos_score is not None:
            fields.append("mos_score = ?")
            params.append(round(mos_score, 2))
        if sync_offset_ms is not None:
            fields.append("sync_offset_ms = ?")
            params.append(round(sync_offset_ms, 2))
        if lip_sync_status is not None:
            fields.append("lip_sync_status = ?")
            params.append(lip_sync_status)
            
        if fields:
            params.append(job_id)
            sql = f"UPDATE dubbing_jobs SET {', '.join(fields)} WHERE id = ?"
            cursor.execute(sql, params)
            conn.commit()

# --- Transcript Segments Operations ---

def save_segments(job_id, segments):
    """Save parsed transcription/translation segments with speaker and gender."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        # Clean existing segments if re-running
        cursor.execute("DELETE FROM transcript_segments WHERE job_id = ?", (job_id,))
        for idx, seg in enumerate(segments):
            start_val = float(seg.get("start_time", seg.get("start", 0.0)))
            end_val = float(seg.get("end_time", seg.get("end", start_val + 1.0)))
            src_text = seg.get("source_text", seg.get("text", "")).strip()
            trans_text = seg.get("translated_text", "").strip()
            speaker = seg.get("speaker", "SPEAKER_01")
            gender = seg.get("gender", "male")
            
            cursor.execute(
                """
                INSERT INTO transcript_segments 
                (job_id, segment_index, start_time, end_time, source_text, translated_text, speaker, gender)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (job_id, idx, start_val, end_val, src_text, trans_text, speaker, gender)
            )
        conn.commit()

def get_segments(job_id):
    """Retrieve segments for a job ordered by sequence."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM transcript_segments WHERE job_id = ? ORDER BY segment_index ASC", (job_id,))
        return [dict(row) for row in cursor.fetchall()]

def update_segment_text(segment_id, source_text=None, translated_text=None, speaker=None, gender=None):
    """Update user-edited source or translated text, speaker, or gender in a segment."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        fields = []
        params = []
        if source_text is not None:
            fields.append("source_text = ?")
            params.append(source_text.strip())
        if translated_text is not None:
            fields.append("translated_text = ?")
            params.append(translated_text.strip())
        if speaker is not None:
            fields.append("speaker = ?")
            params.append(speaker.strip())
        if gender is not None:
            fields.append("gender = ?")
            params.append(gender.strip().lower())
        if fields:
            params.append(segment_id)
            cursor.execute(f"UPDATE transcript_segments SET {', '.join(fields)} WHERE id = ?", params)
            conn.commit()

# --- Output Files Operations ---

def save_output_file(job_id, file_type, file_path, file_size=None):
    """Record an output artifact."""
    if file_size is None and os.path.exists(file_path):
        file_size = os.path.getsize(file_path)
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO output_files (job_id, file_type, file_path, file_size)
            VALUES (?, ?, ?, ?)
            """,
            (job_id, file_type, str(file_path), file_size)
        )
        conn.commit()

def get_output_files(job_id):
    """Get all registered output artifacts for a job."""
    with get_db_connection() as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM output_files WHERE job_id = ?", (job_id,))
        return [dict(row) for row in cursor.fetchall()]
