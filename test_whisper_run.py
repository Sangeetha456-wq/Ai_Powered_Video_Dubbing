import whisper

print("Loading Whisper base model...")
model = whisper.load_model("base")
print("Transcribing demo_multi_speaker_dialogue.mp4...")
res = model.transcribe("demo_multi_speaker_dialogue.mp4", language="en", fp16=False, condition_on_previous_text=False)
print("Segments count:", len(res["segments"]))
for s in res["segments"]:
    print(f"[{s['start']:.2f}s -> {s['end']:.2f}s]: '{s['text'].strip()}'")
