import pytest
from services.translation_service import TranslationService
from config import Config

def test_translation_supported_languages():
    service = TranslationService()
    test_phrase = "Welcome to our tutorial on artificial intelligence."

    for lang_code in Config.SUPPORTED_LANGUAGES.keys():
        translated = service.model.translate(test_phrase, target_lang=lang_code, source_lang="en")
        assert translated is not None
        assert len(translated.strip()) > 0
        assert isinstance(translated, str)

def test_segment_translation_timestamp_preservation():
    service = TranslationService()
    segments = [
        {"start": 0.0, "end": 3.5, "source_text": "Hello world.", "translated_text": ""},
        {"start": 4.0, "end": 7.2, "source_text": "Thank you for watching.", "translated_text": ""}
    ]

    result = service.translate_transcript(segments, target_language="kn")
    assert len(result) == 2
    assert result[0]["start"] == 0.0
    assert result[0]["end"] == 3.5
    assert len(result[0]["translated_text"]) > 0
    assert result[1]["start"] == 4.0
    assert result[1]["end"] == 7.2
    assert len(result[1]["translated_text"]) > 0

def test_empty_string_translation():
    service = TranslationService()
    assert service.model.translate("", target_lang="hi") == ""
    assert service.model.translate("   ", target_lang="ta") == ""
