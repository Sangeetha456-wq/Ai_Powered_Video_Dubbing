import os
import asyncio
import subprocess
from pathlib import Path
from pydub import AudioSegment
from config import Config

async def generate_speech(text: str, out_file: str):
    import edge_tts
    # High-quality natural English voice
    communicate = edge_tts.Communicate(text, "en-US-GuyNeural")
    await communicate.save(out_file)

def make_demo_video():
    Config.init_directories()
    out_video = Path(__file__).parent / "demo_english_tutorial.mp4"
    if out_video.exists():
        print(f"Demo video already exists at {out_video}")
        return str(out_video)

    temp_audio_mp3 = Path(__file__).parent / "temp_demo_en.mp3"
    temp_audio_wav = Path(__file__).parent / "temp_demo_en.wav"

    script_text = (
        "Welcome to our tutorial on artificial intelligence. "
        "In this lesson, we will explore machine translation and speech synthesis. "
        "Thank you for watching this presentation."
    )

    print("Synthesizing English tutorial speech...")
    asyncio.run(generate_speech(script_text, str(temp_audio_mp3)))

    ffmpeg = Config.get_ffmpeg_path()
    # Convert MP3 to WAV directly via FFmpeg
    subprocess.run([ffmpeg, "-y", "-i", str(temp_audio_mp3), str(temp_audio_wav)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    sound = AudioSegment.from_wav(str(temp_audio_wav))
    duration_s = len(sound) / 1000.0

    print(f"Generated {duration_s:.1f}s speech. Rendering video with FFmpeg...")
    ffmpeg = Config.get_ffmpeg_path()
    
    # Render 1280x720 video with clean background, title text and speech
    cmd = [
        ffmpeg, "-y",
        "-f", "lavfi", "-i", f"color=c=0x0f172a:s=1280x720:d={duration_s + 1.0}:r=25",
        "-i", str(temp_audio_wav),
        "-vf", (
            "drawtext=text='AI-Powered Video Dubbing Tutorial':fontcolor=white:fontsize=48:x=(w-text_w)/2:y=200,"
            "drawtext=text='English Source Video (PRJ_226)':fontcolor=0x818cf8:fontsize=32:x=(w-text_w)/2:y=300,"
            "drawtext=text='Speech Recognition • Neural Translation • Regional TTS':fontcolor=0x94a3b8:fontsize=24:x=(w-text_w)/2:y=400"
        ),
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", str(out_video)
    ]
    subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)

    if temp_audio_mp3.exists():
        temp_audio_mp3.unlink()
    if temp_audio_wav.exists():
        temp_audio_wav.unlink()

    print(f"Demo English tutorial video successfully generated: {out_video} ({out_video.stat().st_size} bytes)")
    return str(out_video)

if __name__ == "__main__":
    make_demo_video()
