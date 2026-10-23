-- BhashaDub AI Database Schema

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dubbing_jobs (
    id TEXT PRIMARY KEY,
    user_id INTEGER,
    original_filename TEXT NOT NULL,
    original_filepath TEXT NOT NULL,
    target_language TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    current_stage TEXT NOT NULL DEFAULT 'Upload received',
    progress INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    processing_time REAL,
    error_message TEXT,
    wer_score REAL,
    bleu_score REAL,
    mos_score REAL,
    sync_offset_ms REAL,
    enable_lip_sync INTEGER DEFAULT 0,
    lip_sync_status TEXT,
    pause_for_review INTEGER DEFAULT 1,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS transcript_segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    segment_index INTEGER NOT NULL,
    start_time REAL NOT NULL,
    end_time REAL NOT NULL,
    source_text TEXT NOT NULL,
    translated_text TEXT,
    speaker TEXT DEFAULT 'SPEAKER_01',
    gender TEXT DEFAULT 'male',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (job_id) REFERENCES dubbing_jobs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS output_files (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    file_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_size INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (job_id) REFERENCES dubbing_jobs(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_jobs_status ON dubbing_jobs(status);
CREATE INDEX IF NOT EXISTS idx_segments_job_id ON transcript_segments(job_id);
CREATE INDEX IF NOT EXISTS idx_outputs_job_id ON output_files(job_id);
