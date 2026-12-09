#!/usr/bin/env python3
"""Make the game's sound effects (sounds/*.ogg for the desktop game, and the
same sounds as *.mp3 for the web version).

The sounds are generated here from scratch - short decaying tones and a
little noise, shaped to sound like wooden pieces - so there are no outside
audio files in the project. The .ogg files are committed; run this only to
change them:

    python make_sounds.py        (needs ffmpeg, to pack the audio as Ogg Vorbis)
"""
import math
import os
import random
import struct
import subprocess
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'sounds')
RATE = 44100


def silence(seconds: float) -> list[float]:
    return [0.0] * int(RATE * seconds)


def tone(freq: float, seconds: float, decay: float, volume: float = 1.0, bend: float = 0.0) -> list[float]:
    """A sine that dies away. decay: bigger = shorter. bend: how far the
    pitch drops over the note (0.3 = ends 30% lower), which makes it a knock."""
    out, phase = [], 0.0
    n = int(RATE * seconds)
    for i in range(n):
        t = i / RATE
        phase += 2 * math.pi * freq * (1 - bend * i / n) / RATE
        attack = min(1.0, i / (RATE * 0.002))   # 2 ms fade-in, so it doesn't click
        out.append(volume * attack * math.exp(-decay * t) * math.sin(phase))
    return out


def noise(seconds: float, decay: float, volume: float, smooth: float, rng: random.Random) -> list[float]:
    """A burst of hiss, dulled by a simple low-pass (smooth: 0..1, more = duller)."""
    out, last = [], 0.0
    for i in range(int(RATE * seconds)):
        last = smooth * last + (1 - smooth) * rng.uniform(-1, 1)
        out.append(volume * math.exp(-decay * i / RATE) * last)
    return out


def mix(*tracks: list[float]) -> list[float]:
    out = [0.0] * max(len(t) for t in tracks)
    for track in tracks:
        for i, v in enumerate(track):
            out[i] += v
    return out


def knock(rng: random.Random, pitch: float = 1.0, volume: float = 1.0) -> list[float]:
    """A piece put down on a wooden board."""
    return mix(tone(190 * pitch, 0.12, 38, 0.9 * volume, bend=0.35),
               tone(410 * pitch, 0.06, 70, 0.35 * volume, bend=0.2),
               noise(0.03, 160, 0.5 * volume, 0.75, rng))


def make() -> dict[str, list[float]]:
    rng = random.Random(64)   # the same "random" noise every time
    return {
        'move': knock(rng),
        # A capture: one piece knocks another over - a harder, brighter hit, then a second
        'capture': mix(knock(rng, 1.25, 1.0), noise(0.05, 90, 0.5, 0.5, rng),
                       silence(0.055) + knock(rng, 0.85, 0.55)),
        # Castling: two pieces move
        'castle': mix(knock(rng), silence(0.11) + knock(rng, 1.12, 0.9)),
        # Check: the move, then a short warning note
        'check': mix(knock(rng), silence(0.05) + mix(tone(880, 0.22, 16, 0.32), tone(1320, 0.18, 22, 0.12))),
        # Promotion: the move, then two rising notes
        'promote': mix(knock(rng), silence(0.06) + tone(660, 0.14, 18, 0.3),
                       silence(0.16) + tone(990, 0.25, 12, 0.3)),
        # The game is over: three calm notes
        'end': mix(tone(523, 0.5, 6, 0.3), silence(0.16) + tone(659, 0.5, 6, 0.3),
                   silence(0.32) + mix(tone(784, 0.8, 4.5, 0.3), tone(392, 0.8, 4.5, 0.15))),
    }


def write_wav(path: str, samples: list[float]):
    peak = max(1e-9, max(abs(v) for v in samples))
    scale = min(1.0, 0.9 / peak)          # never clip
    tail = int(RATE * 0.01)                 # 10 ms fade-out
    with wave.open(path, 'wb') as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        frames = bytearray()
        for i, v in enumerate(samples):
            fade = min(1.0, (len(samples) - i) / tail)
            frames += struct.pack('<h', int(32767 * scale * fade * v))
        f.writeframes(bytes(frames))


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for name, samples in make().items():
            wav = os.path.join(tmp, name + '.wav')
            write_wav(wav, samples)
            ogg = os.path.join(OUT, name + '.ogg')
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-c:a', 'libvorbis',
                            '-q:a', '4', '-map_metadata', '-1', '-bitexact', ogg], check=True)
            # The same sound as MP3 for the web version: every browser plays MP3
            mp3 = os.path.join(OUT, name + '.mp3')
            subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', wav, '-c:a', 'libmp3lame',
                            '-q:a', '4', '-map_metadata', '-1', '-bitexact', mp3], check=True)
            print(f"{ogg}  ({len(samples) / RATE:.2f} s, {os.path.getsize(ogg)} + {os.path.getsize(mp3)} bytes)")
