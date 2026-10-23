import os
import shutil
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "bhashadub-ai-production-secret-key-2026")
    DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"
    
    # Storage Paths
    BASE_DIR = BASE_DIR
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    PROCESSING_FOLDER = os.getenv("PROCESSING_FOLDER", str(BASE_DIR / "processing"))
    OUTPUT_FOLDER = os.getenv("OUTPUT_FOLDER", str(BASE_DIR / "outputs"))
    DATABASE_PATH = os.getenv("DATABASE_PATH", str(BASE_DIR / "database" / "bhashadub.db"))
    
    # Upload limits: 250 MB
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_FILE_SIZE", 250 * 1024 * 1024))
    ALLOWED_EXTENSIONS = {"mp4", "avi", "mkv", "mov", "webm"}
    
    # Supported Indian Regional Languages
    SUPPORTED_LANGUAGES = {
        "hi": {
            "name": "Hindi",
            "native_name": "हिन्दी",
            "indictrans_code": "hin_Deva",
            "edge_tts_voice": "hi-IN-MadhurNeural",
            "edge_tts_female": "hi-IN-SwaraNeural",
            "script": "Devanagari"
        },
        "ta": {
            "name": "Tamil",
            "native_name": "தமிழ்",
            "indictrans_code": "tam_Taml",
            "edge_tts_voice": "ta-IN-ValluvarNeural",
            "edge_tts_female": "ta-IN-PallaviNeural",
            "script": "Tamil"
        },
        "te": {
            "name": "Telugu",
            "native_name": "తెలుగు",
            "indictrans_code": "tel_Telu",
            "edge_tts_voice": "te-IN-MohanNeural",
            "edge_tts_female": "te-IN-ShrutiNeural",
            "script": "Telugu"
        },
        "kn": {
            "name": "Kannada",
            "native_name": "ಕನ್ನಡ",
            "indictrans_code": "kan_Knda",
            "edge_tts_voice": "kn-IN-GaganNeural",
            "edge_tts_female": "kn-IN-SapnaNeural",
            "script": "Kannada"
        },
        "mr": {
            "name": "Marathi",
            "native_name": "मराठी",
            "indictrans_code": "mar_Deva",
            "edge_tts_voice": "mr-IN-ManoharNeural",
            "edge_tts_female": "mr-IN-AarohiNeural",
            "script": "Devanagari"
        },
        "bn": {
            "name": "Bengali",
            "native_name": "বাংলা",
            "indictrans_code": "ben_Beng",
            "edge_tts_voice": "bn-IN-BashkarNeural",
            "edge_tts_female": "bn-IN-TanishaaNeural",
            "script": "Bengali"
        }
    }
    
    # Model Provider Settings
    WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")
    TRANSLATION_PROVIDER = os.getenv("TRANSLATION_PROVIDER", "auto")  # 'indictrans2', 'deep-translator', 'auto'
    TTS_PROVIDER = os.getenv("TTS_PROVIDER", "auto")                  # 'indic-tts', 'edge-tts', 'gtts', 'auto'
    ENABLE_LIP_SYNC = os.getenv("ENABLE_LIP_SYNC", "0") == "1"
    
    @staticmethod
    def get_ffmpeg_path():
        """Locate FFmpeg executable: Checks PATH, environment, or imageio-ffmpeg."""
        env_ffmpeg = os.getenv("FFMPEG_PATH")
        if env_ffmpeg and os.path.isfile(env_ffmpeg):
            return env_ffmpeg
        
        system_ffmpeg = shutil.which("ffmpeg")
        if system_ffmpeg:
            return system_ffmpeg
            
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
            if exe and os.path.isfile(exe):
                return exe
        except Exception:
            pass
            
        # Common Windows winget / Gyan path
        possible_paths = [
            r"C:\Users\sange\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.2-full_build\bin\ffmpeg.exe",
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe"
        ]
        for p in possible_paths:
            if os.path.isfile(p):
                return p
        return "ffmpeg"  # fallback string for error message

    @classmethod
    def init_directories(cls):
        """Ensure all storage folders exist and FFmpeg binary directory is in PATH."""
        for path in [cls.UPLOAD_FOLDER, cls.PROCESSING_FOLDER, cls.OUTPUT_FOLDER, Path(cls.DATABASE_PATH).parent]:
            os.makedirs(path, exist_ok=True)
            
        ffmpeg_exe = cls.get_ffmpeg_path()
        if os.path.isfile(ffmpeg_exe):
            ffmpeg_dir = str(Path(ffmpeg_exe).parent)
            if ffmpeg_dir not in os.environ.get("PATH", ""):
                os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")
            try:
                from pydub import AudioSegment
                AudioSegment.converter = ffmpeg_exe
            except Exception:
                pass
