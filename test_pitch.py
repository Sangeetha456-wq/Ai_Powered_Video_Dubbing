import numpy as np

def estimate_pitch_and_gender(samples: np.ndarray, sample_rate: int = 16000) -> tuple[float, str]:
    """
    Estimates fundamental frequency (F0) using autocorrelation and assigns gender.
    """
    if len(samples) < sample_rate * 0.1:
        return 130.0, "male"
    
    # Frame size: 30ms with 15ms hop
    frame_len = int(sample_rate * 0.03)
    hop_len = int(sample_rate * 0.015)
    
    # Search range for human pitch: 75 Hz to 350 Hz
    min_lag = int(sample_rate / 350)
    max_lag = int(sample_rate / 75)
    
    pitches = []
    
    for i in range(0, len(samples) - frame_len, hop_len):
        frame = samples[i:i + frame_len].astype(np.float32)
        # Remove DC offset
        frame -= np.mean(frame)
        energy = np.sum(frame ** 2)
        if energy < 1e-4:
            continue
            
        # Autocorrelation
        corr = np.correlate(frame, frame, mode='full')
        corr = corr[len(frame) - 1:]
        
        # Find peak in valid pitch lag range
        lag_region = corr[min_lag:max_lag]
        if len(lag_region) == 0:
            continue
            
        peak_idx = np.argmax(lag_region) + min_lag
        peak_val = corr[peak_idx]
        
        # Check autocorrelation peak prominence
        if peak_val > 0.3 * corr[0]:
            f0 = sample_rate / peak_idx
            if 75 <= f0 <= 350:
                pitches.append(f0)
                
    if not pitches:
        # Check spectral centroid if pitch autocorrelation was weak
        spec = np.abs(np.fft.rfft(samples[:min(len(samples), 4096)]))
        freqs = np.fft.rfftfreq(min(len(samples), 4096), 1.0 / sample_rate)
        centroid = np.sum(freqs * spec) / (np.sum(spec) + 1e-6)
        gender = "female" if centroid > 1800 else "male"
        return float(centroid), gender
        
    median_f0 = float(np.median(pitches))
    gender = "female" if median_f0 > 165.0 else "male"
    return median_f0, gender

if __name__ == "__main__":
    t = np.linspace(0, 1.0, 16000)
    # Test male pitch 120Hz
    male_wave = np.sin(2 * np.pi * 120 * t) + 0.5 * np.sin(2 * np.pi * 240 * t)
    f0_m, g_m = estimate_pitch_and_gender(male_wave, 16000)
    print(f"Male wave (120Hz) -> Estimated: {f0_m:.1f}Hz, Gender: {g_m}")
    assert g_m == "male"
    
    # Test female pitch 220Hz
    female_wave = np.sin(2 * np.pi * 220 * t) + 0.5 * np.sin(2 * np.pi * 440 * t)
    f0_f, g_f = estimate_pitch_and_gender(female_wave, 16000)
    print(f"Female wave (220Hz) -> Estimated: {f0_f:.1f}Hz, Gender: {g_f}")
    assert g_f == "female"
    print("Pitch and gender detection verified successfully!")
