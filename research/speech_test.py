import os
import time, soundfile as sf
from kokoro_onnx import Kokoro
from faster_whisper import WhisperModel
M = os.path.expanduser(r"~\.capcut-studio\models")
t=time.time(); k = Kokoro(M+r"\kokoro\kokoro-v1.0.onnx", M+r"\kokoro\voices-v1.0.bin")
text = "Welcome to CapCut Studio. This voice over was generated locally, with no cloud service at all."
samples, sr = k.create(text, voice="af_heart", speed=1.0, lang="en-us")
sf.write(r"testmedia\voiceover.wav", samples, sr)
print(f"TTS: {len(samples)/sr:.1f}s audio in {time.time()-t:.1f}s; voices={len(k.get_voices())}")
t=time.time(); w = WhisperModel(M+r"\whisper\small", device="cpu", compute_type="int8")
import subprocess, numpy as np
raw = subprocess.run(["ffmpeg","-v","error","-i",r"testmedia\voiceover.wav","-f","f32le","-ac","1","-ar","16000","-"],capture_output=True,check=True).stdout
segs, info = w.transcribe(np.frombuffer(raw, np.float32), word_timestamps=True)
segs = list(segs)
print(f"STT ({info.language}) in {time.time()-t:.1f}s:", " ".join(s.text.strip() for s in segs))
print("first words:", [(x.word.strip(), round(x.start,2)) for x in segs[0].words[:5]])
