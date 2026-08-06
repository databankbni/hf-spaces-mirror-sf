"""
Chained audio processing for LiveKit: Pre-Amp Gain → DTLN Noise Suppression.

Pipeline:
    SIP Audio → [GainProcessor: +12 dB] → [DTLN NoiseSuppressor] → STT / Gemini

The GainProcessor boosts low-level telephony audio into DTLN's optimal
operating range so that quiet speech is NOT mistaken for noise.

Implements rtc.FrameProcessor[rtc.AudioFrame] — drop-in for
RoomInputOptions.noise_cancellation.

Requires: livekit-plugins-dtln, numpy
"""

import logging
import numpy as np

from livekit import rtc

logger = logging.getLogger("eximple-agent")


# ──────────────────────────────────────────────────────────────────────────────
# Stage 1: Pre-Amplifier (Gain Boost)
# ──────────────────────────────────────────────────────────────────────────────

class LinearPreAmp(rtc.FrameProcessor[rtc.AudioFrame]):
    """Applies a purely linear gain boost to the raw telephony audio.
    Does NOT compress or clip the waveform, preserving the dynamic range for DTLN.
    """
    def __init__(self, gain_db: float = 10.0) -> None:
        super().__init__()
        self._enabled = True
        self._gain_factor = 10 ** (gain_db / 20.0)
        logger.info(f"[PRE-AMP] LinearPreAmp initialised: gain={gain_db:.1f} dB (×{self._gain_factor:.2f})")

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = value

    def _process(self, frame: rtc.AudioFrame) -> rtc.AudioFrame:
        if not self._enabled:
            return frame

        samples = np.frombuffer(frame.data, dtype=np.int16).astype(np.float32)
        samples *= self._gain_factor
        
        # Safe integer range clipping before conversion to prevent wrap-around
        np.clip(samples, -32768.0, 32767.0, out=samples)
        boosted_bytes = samples.astype(np.int16).tobytes()

        return rtc.AudioFrame(
            data=boosted_bytes,
            sample_rate=frame.sample_rate,
            num_channels=frame.num_channels,
            samples_per_channel=frame.samples_per_channel,
        )

    def _close(self) -> None:
        pass


class SoftLimiter(rtc.FrameProcessor[rtc.AudioFrame]):
    """Applies a final gain boost and compresses peaks above 80% using soft-knee tanh curves.
    Runs AFTER DTLN to output clean, loud, non-clipping audio.
    """
    def __init__(self, gain_db: float = 5.0) -> None:
        super().__init__()
        self._enabled = True
        self._gain_factor = 10 ** (gain_db / 20.0)
        logger.info(f"[LIMITER] SoftLimiter initialised: gain={gain_db:.1f} dB (×{self._gain_factor:.2f})")

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = value

    def _process(self, frame: rtc.AudioFrame) -> rtc.AudioFrame:
        if not self._enabled:
            return frame

        samples = np.frombuffer(frame.data, dtype=np.int16).astype(np.float32) / 32768.0
        samples *= self._gain_factor

        # Soft-knee peak limiting
        threshold = 0.8
        abs_samples = np.abs(samples)
        over = abs_samples > threshold
        if np.any(over):
            scale = 1.0 - threshold
            samples[over] = np.sign(samples[over]) * (threshold + scale * np.tanh((abs_samples[over] - threshold) / scale))

        np.clip(samples, -1.0, 1.0, out=samples)
        boosted_bytes = (samples * 32767.0).astype(np.int16).tobytes()

        return rtc.AudioFrame(
            data=boosted_bytes,
            sample_rate=frame.sample_rate,
            num_channels=frame.num_channels,
            samples_per_channel=frame.samples_per_channel,
        )

    def _close(self) -> None:
        pass


# ──────────────────────────────────────────────────────────────────────────────
# Composite: Gain → DTLN in a single FrameProcessor
# ──────────────────────────────────────────────────────────────────────────────

class ChainedAudioProcessor(rtc.FrameProcessor[rtc.AudioFrame]):
    """Run multiple FrameProcessors in sequence as a single processor.

    This is needed because RoomInputOptions.noise_cancellation accepts
    only ONE FrameProcessor — this wraps the gain + DTLN chain into one.
    """

    def __init__(self, processors: list[rtc.FrameProcessor[rtc.AudioFrame]]) -> None:
        self._enabled = True
        self._processors = processors

    @property
    def enabled(self) -> bool:
        return self._enabled

    @enabled.setter
    def enabled(self, value: bool) -> None:
        self._enabled = value
        for p in self._processors:
            p.enabled = value

    def _process(self, frame: rtc.AudioFrame) -> rtc.AudioFrame:
        if not self._enabled:
            return frame
        for processor in self._processors:
            frame = processor._process(frame)
        return frame

    def _close(self) -> None:
        for processor in self._processors:
            processor._close()


# ──────────────────────────────────────────────────────────────────────────────
# Factory: create the full pipeline
# ──────────────────────────────────────────────────────────────────────────────

def create_noise_pipeline(
    gain_db: float = 15.0,
    strength: float = 0.25,
    debug_logging: bool = False,
) -> rtc.FrameProcessor[rtc.AudioFrame]:
    """Create the split-stage LinearPreAmp (10 dB) → DTLN → SoftLimiter (remaining gain) pipeline.

    Parameters
    ----------
    gain_db : float
        Total pre-amplifier gain in decibels.
    strength : float (0.0 – 1.0)
        DTLN wet/dry blend.  0.0 = bypass, 1.0 = full suppression.
    debug_logging : bool
        If True, DTLN logs per-block diagnostics at DEBUG level.
    """
    from livekit.plugins import dtln

    # Split gain: 10 dB linear boost before DTLN, and the rest (e.g. 5 dB) in final soft limiter
    linear_gain = min(10.0, gain_db)
    limiter_gain = max(0.0, gain_db - linear_gain)

    linear_amp = LinearPreAmp(gain_db=linear_gain)
    dtln_proc = dtln.noise_suppression(
        strength=strength,
        debug_logging=debug_logging,
    )
    limiter = SoftLimiter(gain_db=limiter_gain)

    logger.info(
        f"[DENOISE] Split-stage pipeline created: "
        f"LinearPreAmp({linear_gain:.1f} dB) → DTLN(strength={strength}) → SoftLimiter({limiter_gain:.1f} dB)"
    )

    return ChainedAudioProcessor([linear_amp, dtln_proc, limiter])
