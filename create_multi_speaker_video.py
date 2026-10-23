import os
import cv2
import asyncio
import subprocess
import numpy as np
from pathlib import Path
from pydub import AudioSegment
from config import Config

async def synth_phrase(text: str, voice: str, out_path: str):
    import edge_tts
    comm = edge_tts.Communicate(text, voice)
    await comm.save(out_path)

def create_multi_speaker_test_video():
    Config.init_directories()
    work_dir = Path(__file__).parent / "demo_media"
    work_dir.mkdir(parents=True, exist_ok=True)
    out_video_path = str(Path(__file__).parent / "demo_multi_speaker_dialogue.mp4")

    # Script: 4 alternating dialogue segments (2 male, 2 female, including short phrases)
    script = [
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "Artificial intelligence is transforming our modern world rapidly."},
        {"speaker": "Sarah (Female)", "gender": "female", "voice": "en-US-JennyNeural", "text": "Yes. Machine translation bridges different languages together."},
        {"speaker": "John (Male)", "gender": "male", "voice": "en-US-GuyNeural", "text": "Right. That makes global communication truly effortless."},
        {"speaker": "Sarah (Female)", "gender": "female", "voice": "en-US-JennyNeural", "text": "Thank you for this wonderful demonstration."}
    ]

    print("Synthesizing audio for alternating dialogue segments...")
    combined_audio = AudioSegment.silent(duration=500) # 0.5s initial silence
    ffmpeg = Config.get_ffmpeg_path()

    for idx, item in enumerate(script):
        mp3_file = str(work_dir / f"turn_{idx}.mp3")
        wav_file = str(work_dir / f"turn_{idx}.wav")
        asyncio.run(synth_phrase(item["text"], item["voice"], mp3_file))
        subprocess.run([ffmpeg, "-y", "-i", mp3_file, wav_file], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        seg_audio = AudioSegment.from_wav(wav_file)
        print(f"Segment #{idx+1} ({item['speaker']}): {len(seg_audio)}ms -> '{item['text']}'")
        combined_audio += seg_audio + AudioSegment.silent(duration=700) # 0.7s gap between speakers

    combined_audio += AudioSegment.silent(duration=500) # 0.5s trailing silence
    total_audio_path = str(work_dir / "multi_speaker_dialogue.wav")
    combined_audio.export(total_audio_path, format="wav")
    total_duration_s = len(combined_audio) / 1000.0
    print(f"Combined dialogue audio: {total_duration_s:.2f} seconds.")

    # Now render video frames using OpenCV with a visible face avatar for lip detection
    fps = 25.0
    total_frames = int(total_duration_s * fps) + 5
    width, height = 1280, 720
    temp_raw_video = str(work_dir / "raw_face_video.mp4")

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    writer = cv2.VideoWriter(temp_raw_video, fourcc, fps, (width, height))

    # Base background (dark slate blue)
    base_frame = np.zeros((height, width, 3), dtype=np.uint8)
    base_frame[:] = (35, 24, 18) # BGR dark slate

    # Title header text
    cv2.putText(base_frame, "BhashaDub AI - Multi-Speaker Dialogue Test", (width // 2 - 380, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(base_frame, "Alternating Male & Female Speakers | Active Lip Synchronizer", (width // 2 - 360, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (180, 210, 240), 1, cv2.LINE_AA)

    # Stylized humanoid face avatar in the center
    # Head ellipse with Indian/warm skin tone (BGR: B=155, G=190, R=230)
    head_center = (width // 2, 400)
    head_axes = (140, 185)
    cv2.ellipse(base_frame, head_center, head_axes, 0, 0, 360, (155, 190, 230), -1)
    cv2.ellipse(base_frame, head_center, head_axes, 0, 0, 360, (110, 140, 180), 3)

    # Eyes
    cv2.circle(base_frame, (head_center[0] - 50, head_center[1] - 40), 14, (255, 255, 255), -1)
    cv2.circle(base_frame, (head_center[0] + 50, head_center[1] - 40), 14, (255, 255, 255), -1)
    cv2.circle(base_frame, (head_center[0] - 50, head_center[1] - 40), 7, (40, 30, 20), -1)
    cv2.circle(base_frame, (head_center[0] + 50, head_center[1] - 40), 7, (40, 30, 20), -1)

    # Nose
    cv2.line(base_frame, (head_center[0], head_center[1] - 10), (head_center[0] - 8, head_center[1] + 25), (120, 150, 190), 2)
    cv2.line(base_frame, (head_center[0] - 8, head_center[1] + 25), (head_center[0] + 6, head_center[1] + 25), (120, 150, 190), 2)

    # Neutral resting mouth (lips)
    mouth_center = (head_center[0], head_center[1] + 80)
    cv2.ellipse(base_frame, mouth_center, (35, 12), 0, 0, 360, (90, 80, 180), -1)
    cv2.line(base_frame, (mouth_center[0] - 30, mouth_center[1]), (mouth_center[0] + 30, mouth_center[1]), (60, 50, 130), 2)

    print(f"Writing {total_frames} frames with human face geometry...")
    for _ in range(total_frames):
        writer.write(base_frame)
    writer.release()

    # Remux raw face video with combined dialogue audio
    print(f"Remuxing video with dialogue audio via FFmpeg...")
    remux_cmd = [
        ffmpeg, "-y",
        "-i", temp_raw_video,
        "-i", total_audio_path,
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "veryfast",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        out_video_path
    ]
    subprocess.run(remux_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    print(f"Multi-speaker test video generated successfully: {out_video_path} ({os.path.getsize(out_video_path)} bytes)")
    return out_video_path

if __name__ == "__main__":
    create_multi_speaker_test_video()
