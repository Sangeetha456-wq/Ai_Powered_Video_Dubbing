import os
import pytest
from pathlib import Path
from services.tts_service import TTSService

def test_tts_synthesis_hindi(tmp_path):
    service = TTSService()
    text = "नमस्ते, इस वीडियो में आपका स्वागत है।"
    out_wav = str(tmp_path / "hindi_test.wav")
    
    duration = service.model.synthesize(text, language="hi", output_path=out_wav, target_duration=3.0)
    assert os.path.exists(out_wav)
    assert os.path.getsize(out_wav) > 0
    assert duration > 0.5

def test_tts_synthesis_kannada(tmp_path):
    service = TTSService()
    text = "ನಮಸ್ಕಾರ, ನಮ್ಮ ವೀಡಿಯೊಗೆ ಸುಸ್ವಾಗತ."
    out_wav = str(tmp_path / "kannada_test.wav")
    
    duration = service.model.synthesize(text, language="kn", output_path=out_wav, target_duration=2.5)
    assert os.path.exists(out_wav)
    assert os.path.getsize(out_wav) > 0
    assert duration > 0.5

def test_tts_empty_text_generates_silence(tmp_path):
    service = TTSService()
    out_wav = str(tmp_path / "silence_test.wav")
    duration = service.model.synthesize("", language="te", output_path=out_wav, target_duration=2.0)
    assert os.path.exists(out_wav)
    assert duration >= 1.0
