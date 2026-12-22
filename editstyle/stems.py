"""Approximate stereo stems for local analysis. Requires editstyle[match]."""

import wave
from contextlib import ExitStack
from pathlib import Path

import numpy as np

_SIZE = 1024
_HOP = _SIZE // 4
_BATCH = 256
_NAMES = ("dialogue", "music", "effects")


def _masks(spectrum, offsets, voice):
    mid = np.abs(spectrum[..., 0] + spectrum[..., 1])
    side = np.abs(spectrum[..., 0] - spectrum[..., 1])
    level = mid + side
    halo = max(offsets)
    current = slice(halo, -halo)
    amplitude = level[current] + 1e-9
    center = (mid[current] / amplitude) ** 2

    def neighbor(delta):
        return level[halo + delta : halo + delta + len(amplitude)]

    # Recurrent energy at the same frequency suggests background accompaniment.
    background = np.median([neighbor(d) for d in offsets], axis=0)
    repeat = np.minimum(1, background / amplitude)
    # A short burst rises above both its immediate past and future. Favor
    # broadband attacks so that isolated pitched syllables stay in dialogue.
    nearby = (neighbor(-4) + neighbor(4)) * 0.5
    burst = np.clip(1 - nearby / amplitude, 0, 1)
    spread = np.minimum(
        1, (np.roll(amplitude, 3, axis=1) + np.roll(amplitude, -3, axis=1)) / (2 * amplitude)
    )
    effects = burst * (0.35 + 0.65 * spread) * (1 - repeat)
    dialogue = center * voice * (1 - repeat) * (1 - effects)
    return dialogue, 1 - dialogue - effects, effects


def separate(samples: np.ndarray, rate: int, directory: Path) -> dict:
    """Write stereo PCM16 estimates. Centered instruments and voices can overlap."""
    if samples.ndim != 2 or samples.shape[1] != 2 or rate <= 0:
        raise ValueError("Expected stereo samples and a positive sample rate")
    window = np.sqrt(np.hanning(_SIZE + 1)[:-1] / 2).astype(np.float32)
    voice = np.interp(
        np.fft.rfftfreq(_SIZE, 1 / rate), [0, 80, 160, 3600, 7000], [0, 0.2, 1, 1, 0]
    ).astype(np.float32)
    step = max(2, round(rate * 0.5 / _HOP))
    offsets = (-3 * step, -2 * step, -step, step, 2 * step, 3 * step)
    halo = max(offsets)
    tail = _SIZE - _HOP
    carry = np.zeros((3, tail, 2), dtype=np.float32)
    files = {name: f"{name}.wav" for name in _NAMES}
    with ExitStack() as stack:
        writers = []
        for filename in files.values():
            writer = stack.enter_context(wave.open(str(directory / filename), "wb"))
            writer.setparams((2, 2, rate, len(samples), "NONE", "not compressed"))
            writers.append(writer)

        # Start before sample zero so every output sample has four overlapping
        # windows. Only retain the overlap for the next batch.
        for start in range(-tail, len(samples), _BATCH * _HOP):
            count = min(_BATCH, (len(samples) - start + _HOP - 1) // _HOP)
            length = count * _HOP
            left = start - halo * _HOP
            block = np.zeros((length + tail + 2 * halo * _HOP, 2), dtype=np.float32)
            lo, hi = max(0, left), min(len(samples), left + len(block))
            block[lo - left : hi - left] = samples[lo:hi]
            frames = np.lib.stride_tricks.sliding_window_view(block, _SIZE, axis=0)[::_HOP]
            spectrum = np.fft.rfft(frames * window, axis=-1).swapaxes(1, 2)
            masks = _masks(spectrum, offsets, voice)
            for i, (writer, mask) in enumerate(zip(writers, masks, strict=True)):
                frames_out = np.fft.irfft(spectrum[halo:-halo] * mask[..., None], axis=1)
                frames_out *= window[:, None]
                output = np.zeros((length + tail, 2), dtype=np.float32)
                output[:tail] = carry[i]
                for j, frame in enumerate(frames_out):
                    output[j * _HOP : j * _HOP + _SIZE] += frame
                carry[i] = output[length:]
                chunk = output[max(0, -start) : min(length, len(samples) - start)]
                pcm = np.clip(np.rint(chunk * 32768), -32768, 32767).astype("<i2")
                writer.writeframesraw(pcm.tobytes())

    return {
        "method": "numpy_stft",
        "approximate": True,
        "files": files,
        "sample_rate": int(rate),
        "duration_seconds": float(len(samples) / rate),
    }
