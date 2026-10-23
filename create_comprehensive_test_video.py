import os
import cv2
import asyncio
import subprocess
import numpy as np
from pathlib import Path
from pydub import AudioSegment
from config import Config

async def synth_voice(text: str, voice: str, out_file: str):
    import edge_tts
    comm = edge_tts.Communicate(text, voice)
    await comm.save(out_file)

def generate_comprehensive_video():
    Config.init_directories()
    work_dir = Path(__file__).parent / "demo_media"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_video_path = str(Path(__file__).parent / "demo_comprehensive_lecture.mp4")

    # 12 diverse spoken dialogue sentences (alternating male and female voices, short responses)
    script = [
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "Hello everyone, welcome to this video tutorial on artificial intelligence."},
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "Today I am going to explain machine learning and neural networks."},
        {"speaker": "Sarah (Female)", "gender": "female", "voice": "en-US-JennyNeural", "text": "Yes. First, let us understand what machine learning means."},
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "Machine learning allows modern computers to learn patterns directly from data."},
        {"speaker": "Sarah (Female)", "gender": "female", "voice": "en-US-JennyNeural", "text": "Right. Does that mean computers can make accurate predictions?"},
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "Exactly. They analyze historical examples to predict future outcomes."},
        {"speaker": "Sarah (Female)", "gender": "female", "voice": "en-US-JennyNeural", "text": "Okay. Neural networks are inspired by the human brain."},
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "They consist of interconnected artificial neurons organized in layers."},
        {"speaker": "Sarah (Female)", "gender": "female", "voice": "en-US-JennyNeural", "text": "Can we train these deep models on complex video and audio datasets?"},
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "Yes. Deep learning excels at understanding natural speech and vision."},
        {"speaker": "Sarah (Female)", "gender": "female", "voice": "en-US-JennyNeural", "text": "Thank you for this clear and comprehensive presentation."},
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "You are very welcome, and we will see you in our next lesson."}
    ]

    print(f"Synthesizing {len(script)} distinct speech segments for 1-2 minute video...")
    combined_audio = AudioSegment.silent(duration=500) # 0.5s initial silence
    ffmpeg = Config.get_ffmpeg_path()

    for idx, item in enumerate(script):
        mp3_file = str(work_dir / f"lecture_{idx}.mp3")
        wav_file = str(work_dir / f"lecture_{idx}.wav")
        asyncio.run(synth_voice(item["text"], item["voice"], mp3_file))
        subprocess.run([ffmpeg, "-y", "-i", mp3_file, wav_file], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        seg_audio = AudioSegment.from_wav(wav_file)
        dur_s = len(seg_audio) / 1000.0
        print(f"Segment #{idx + 1:02d} [{dur_s:.2f}s] ({item['speaker']}): '{item['text']}'")
        combined_audio += seg_audio + AudioSegment.silent(duration=800) # 0.8s natural pause

    combined_audio += AudioSegment.silent(duration=500)
    total_audio_wav = str(work_dir / "lecture_dialogue_track.wav")
    combined_audio.export(total_audio_wav, format="wav")
    total_sec = len(combined_audio) / 1000.0
    print(f"\nTotal dialogue audio track duration: {total_sec:.2f} seconds ({int(total_sec // 60)}m {int(total_sec % 60)}s).")

    # Render video with human face avatar using OpenCV & FFmpeg
    fps = 25.0
    total_frames = int(total_sec * fps) + 5
    width, height = 1280, 720
    temp_raw_video = str(work_dir / "raw_lecture_video.mp4")

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    writer = cv2.VideoWriter(temp_raw_video, fourcc, fps, (width, height))

    base_frame = np.zeros((height, width, 3), dtype=np.uint8)
    base_frame[:] = (35, 24, 18)

    # Title header
    cv2.putText(base_frame, "BhashaDub AI - Comprehensive Video Dubbing Demonstration", (width // 2 - 450, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(base_frame, "12 Distinct Spoken Sentences | Alternating Dialogue | Lip-Sync", (width // 2 - 380, 95), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (180, 210, 240), 1, cv2.LINE_AA)

    # Humanoid facial avatar for lip-sync tracking
    head_center = (width // 2, 380)
    head_axes = (130, 175)
    cv2.ellipse(base_frame, head_center, head_axes, 0, 0, 360, (155, 190, 230), -1)
    cv2.ellipse(base_frame, head_center, head_axes, 0, 0, 360, (110, 140, 180), 3)

    # Eyes
    cv2.circle(base_frame, (head_center[0] - 45, head_center[1] - 35), 12, (255, 255, 255), -1)
    cv2.circle(base_frame, (head_center[0] + 45, head_center[1] - 35), 12, (255, 255, 255), -1)
    cv2.circle(base_frame, (head_center[0] - 45, head_center[1] - 35), 6, (40, 30, 20), -1)
    cv2.circle(base_frame, (head_center[0] + 45, head_center[1] - 35), 6, (40, 30, 20), -1)

    # Nose
    cv2.line(base_frame, (head_center[0], head_center[1] - 5), (head_center[0] - 7, head_center[1] + 25), (120, 150, 190), 2)
    cv2.line(base_frame, (head_center[0] - 7, head_center[1] + 25), (head_center[0] + 5, head_center[1] + 25), (120, 150, 190), 2)

    # Mouth
    mouth_center = (head_center[0], head_center[1] + 75)
    cv2.ellipse(base_frame, mouth_center, (32, 10), 0, 0, 360, (90, 80, 180), -1)
    cv2.line(base_frame, (mouth_center[0] - 25, mouth_center[1]), (mouth_center[0] + 25, mouth_center[1]), (60, 50, 130), 2)

    print(f"Rendering {total_frames} video frames...")
    for _ in range(total_frames):
        writer.write(base_frame)
    writer.release()

    print("Remuxing video with lecture audio via FFmpeg...")
    remux_cmd = [
        ffmpeg, "-y",
        "-i", temp_raw_video,
        "-i", total_audio_wav,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        out_video_path
    ]
    subprocess.run(remux_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    print(f"Generated comprehensive 1-2 minute lecture video: {out_video_path} ({os.path.getsize(out_video_path)} bytes)")
    return out_video_path

if __name__ == "__main__":
    generate_comprehensive_video()
