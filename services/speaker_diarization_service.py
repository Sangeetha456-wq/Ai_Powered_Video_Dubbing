import os
import logging
import numpy as np
from pathlib import Path
from typing import List, Dict, Tuple
from pydub import AudioSegment

logger = logging.getLogger(__name__)

class SpeakerDiarizationService:
    """
    Acoustic speaker diarization and gender classification service.
    Analyzes the original speaker's audio signal directly (fundamental frequency F0,
    harmonics, and spectral centroid) to identify speakers and detect male vs female voice.
    """

    def __init__(self, sample_rate: int = 16000):
        self.sample_rate = sample_rate

    def estimate_pitch_and_gender(self, samples: np.ndarray) -> Tuple[float, str]:
        """
        Estimates acoustic fundamental frequency (F0) using autocorrelation and assigns gender.
        Adult male F0: typically 85 Hz - 155 Hz.
        Adult female F0: typically 165 Hz - 265 Hz.
        """
        if len(samples) < self.sample_rate * 0.08:
            return 130.0, "male"

        frame_len = int(self.sample_rate * 0.03)  # 30ms
        hop_len = int(self.sample_rate * 0.015)   # 15ms

        min_lag = int(self.sample_rate / 350)     # 350 Hz upper bound
        max_lag = int(self.sample_rate / 75)      # 75 Hz lower bound

        pitches = []
        energies = []

        for i in range(0, len(samples) - frame_len, hop_len):
            frame = samples[i:i + frame_len].astype(np.float32)
            frame -= np.mean(frame)
            energy = np.sum(frame ** 2)
            if energy < 1e-4:
                continue

            energies.append(energy)
            corr = np.correlate(frame, frame, mode='full')
            corr = corr[len(frame) - 1:]

            lag_region = corr[min_lag:max_lag]
            if len(lag_region) == 0:
                continue

            peak_idx = np.argmax(lag_region) + min_lag
            peak_val = corr[peak_idx]

            if peak_val > 0.35 * corr[0]:
                f0 = self.sample_rate / peak_idx
                if 75 <= f0 <= 350:
                    pitches.append(f0)

        if not pitches:
            # Fallback to spectral centroid
            fft_len = min(len(samples), 4096)
            spec = np.abs(np.fft.rfft(samples[:fft_len]))
            freqs = np.fft.rfftfreq(fft_len, 1.0 / self.sample_rate)
            centroid = np.sum(freqs * spec) / (np.sum(spec) + 1e-6)
            gender = "female" if centroid > 1850 else "male"
            return float(centroid), gender

        median_f0 = float(np.median(pitches))
        # Threshold: 165 Hz is standard linguistic threshold between adult male and female speech
        gender = "female" if median_f0 > 165.0 else "male"
        return median_f0, gender

    def diarize_segments(self, audio_path: str, segments: List[Dict]) -> Tuple[List[Dict], Dict]:
        """
        Analyze audio segments, detect speaker clusters, and assign male/female voice types.
        
        Args:
            audio_path: Path to extracted WAV audio
            segments: List of timestamped segments
            
        Returns:
            Tuple[List[Dict], Dict]: Enhanced segments with 'speaker' and 'gender', plus summary stats
        """
        logger.info(f"Running acoustic speaker diarization on {len(segments)} segments...")
        if not os.path.exists(audio_path) or not segments:
            for s in segments:
                s.setdefault("speaker", "SPEAKER_01")
                s.setdefault("gender", "male")
            return segments, {"speakers_detected": 1, "male_count": len(segments), "female_count": 0}

        sound = AudioSegment.from_file(audio_path).set_frame_rate(self.sample_rate).set_channels(1)
        raw_samples = np.array(sound.get_array_of_samples(), dtype=np.float32)

        # Normalize raw samples to [-1.0, 1.0]
        max_val = np.max(np.abs(raw_samples)) or 1.0
        raw_samples /= max_val

        speaker_clusters = []  # list of cluster dicts: {'id': 'SPEAKER_01', 'gender': 'male', 'mean_f0': ...}
        diarized_segments = []

        for idx, seg in enumerate(segments):
            start_sec = float(seg.get("start_time", seg.get("start", 0.0)))
            end_sec = float(seg.get("end_time", seg.get("end", start_sec + 1.0)))

            start_sample = max(0, int(start_sec * self.sample_rate))
            end_sample = min(len(raw_samples), int(end_sec * self.sample_rate))
            chunk_samples = raw_samples[start_sample:end_sample]

            f0, gender = self.estimate_pitch_and_gender(chunk_samples)

            # Match or create speaker cluster
            assigned_speaker = None
            for cluster in speaker_clusters:
                # Same gender and within 40 Hz pitch range indicates same speaker
                if cluster["gender"] == gender and abs(cluster["mean_f0"] - f0) < 40.0:
                    assigned_speaker = cluster["id"]
                    # Update running mean F0
                    cluster["mean_f0"] = 0.7 * cluster["mean_f0"] + 0.3 * f0
                    break

            if not assigned_speaker:
                new_id = f"SPEAKER_{len(speaker_clusters) + 1:02d}"
                speaker_clusters.append({
                    "id": new_id,
                    "gender": gender,
                    "mean_f0": f0
                })
                assigned_speaker = new_id

            logger.info(
                f"[Diarization] Segment #{idx + 1} ({start_sec:.1f}s-{end_sec:.1f}s): "
                f"F0={f0:.1f}Hz -> {assigned_speaker} ({gender.upper()})"
            )

            diarized_segments.append({
                **seg,
                "speaker": assigned_speaker,
                "gender": gender,
                "pitch_f0": round(f0, 1)
            })

        male_count = sum(1 for c in speaker_clusters if c["gender"] == "male")
        female_count = sum(1 for c in speaker_clusters if c["gender"] == "female")

        summary = {
            "speakers_detected": len(speaker_clusters),
            "male_speakers": male_count,
            "female_speakers": female_count,
            "clusters": speaker_clusters
        }
        logger.info(f"Speaker Diarization Complete: {len(speaker_clusters)} speakers ({male_count} male, {female_count} female)")
        return diarized_segments, summary
