import scipy.io.wavfile as wavfile
import numpy as np

sr, audio = wavfile.read("test_audio.wav")
# Take the first 3 seconds
short_audio = audio[:int(sr * 3)]
wavfile.write("test_audio_short.wav", sr, short_audio)
print("test_audio_short.wav created.")
