"""
Call audio recorder for LiveKit voice agents.

Records both sides of a call (user + agent) into a stereo WAV file
and uploads to Supabase Storage after the call ends.

  Left channel  = User audio (what the agent heard, post noise-suppression)
  Right channel = Agent audio (what the agent spoke)

Usage:
    recorder = CallRecorder(room_name, caller_phone, supabase_url, supabase_key, bucket)
    await recorder.start(room)
    # ... call happens ...
    recording_path = await recorder.stop_and_upload()
"""

import asyncio
import io
import logging
import struct
import time
import wave
from datetime import datetime

from livekit import rtc

logger = logging.getLogger("eximple-agent")

# Recording parameters (match the agent's audio pipeline)
SAMPLE_RATE = 16000
NUM_CHANNELS = 1     # each stream is mono; we merge to stereo at the end
SAMPLE_WIDTH = 2     # 16-bit PCM = 2 bytes per sample


class CallRecorder:
    """Record user + agent audio from a LiveKit room, upload to Supabase Storage."""

    def __init__(
        self,
        room_name: str,
        caller_phone: str,
        supabase_url: str,
        supabase_key: str,
        bucket_name: str = "call-recordings",
        gain_db: float = 15.0,
    ):
        self._room_name = room_name
        self._caller_phone = caller_phone
        self._supabase_url = supabase_url
        self._supabase_key = supabase_key
        self._bucket_name = bucket_name
        self._gain_db = gain_db

        # Raw PCM accumulators (16-bit LE mono)
        self._user_pcm = bytearray()
        self._agent_pcm = bytearray()

        # Background tasks
        self._user_task: asyncio.Task | None = None
        self._agent_task: asyncio.Task | None = None
        self._user_stream: rtc.AudioStream | None = None
        self._agent_stream: rtc.AudioStream | None = None

        self._started = False
        self._stopped = False

    async def start(self, room: rtc.Room) -> None:
        """Start recording both audio streams from the room.

        Should be called after session.start() when participants are connected.
        """
        if self._started:
            return
        self._started = True

        logger.info(f"[RECORDER] Starting call recorder for room={self._room_name}")

        # Record user audio (remote participant → SOURCE_MICROPHONE)
        self._user_task = asyncio.create_task(
            self._record_remote_participant(room)
        )

        # Record agent audio (local participant → SOURCE_MICROPHONE)
        self._agent_task = asyncio.create_task(
            self._record_local_participant(room)
        )

    async def _record_remote_participant(self, room: rtc.Room) -> None:
        """Wait for the remote participant's audio track and record it."""
        try:
            # Wait for a remote participant to connect (SIP caller)
            remote = None
            for _ in range(300):  # wait up to 30 seconds
                participants = list(room.remote_participants.values())
                if participants:
                    remote = participants[0]
                    break
                await asyncio.sleep(0.1)

            if not remote:
                logger.warning("[RECORDER] No remote participant found — user audio not recorded")
                return

            logger.info(f"[RECORDER] Recording user audio from: {remote.identity}")

            # Apply same pre-amp gain as the agent pipeline so recording
            # volume matches what the agent actually heard.
            from agents.eximple.denoise import create_noise_pipeline
            recording_gain = create_noise_pipeline(gain_db=self._gain_db, strength=0.25)

            self._user_stream = rtc.AudioStream.from_participant(
                participant=remote,
                track_source=rtc.TrackSource.SOURCE_MICROPHONE,
                sample_rate=SAMPLE_RATE,
                num_channels=NUM_CHANNELS,
                noise_cancellation=recording_gain,
            )

            async for event in self._user_stream:
                if self._stopped:
                    break
                frame: rtc.AudioFrame = event.frame
                self._user_pcm.extend(bytes(frame.data))

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"[RECORDER] User audio recording error: {e}")

    async def _record_local_participant(self, room: rtc.Room) -> None:
        """Record the agent's own audio output (local participant)."""
        try:
            local = room.local_participant
            if not local:
                logger.warning("[RECORDER] No local participant — agent audio not recorded")
                return

            # Wait for the agent to publish its audio track
            for _ in range(300):  # wait up to 30 seconds
                for pub in local.track_publications.values():
                    if pub.track and pub.track.kind == rtc.TrackKind.KIND_AUDIO:
                        logger.info(f"[RECORDER] Found agent audio track: {pub.track.sid}")
                        self._agent_stream = rtc.AudioStream.from_track(
                            track=pub.track,
                            sample_rate=SAMPLE_RATE,
                            num_channels=NUM_CHANNELS,
                        )
                        break
                if self._agent_stream:
                    break
                await asyncio.sleep(0.1)

            if not self._agent_stream:
                logger.warning("[RECORDER] Agent audio track not found — agent audio not recorded")
                return

            logger.info(f"[RECORDER] Recording agent audio from local participant")

            async for event in self._agent_stream:
                if self._stopped:
                    break
                frame: rtc.AudioFrame = event.frame
                self._agent_pcm.extend(bytes(frame.data))

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error(f"[RECORDER] Agent audio recording error: {e}")

    async def stop_and_upload(self) -> str | None:
        """Stop recording, build stereo WAV, upload to Supabase.

        Returns the storage path on success, or None on failure.
        """
        if self._stopped:
            return None
        self._stopped = True

        logger.info("[RECORDER] Stopping recording...")

        # Cancel background tasks
        for task in [self._user_task, self._agent_task]:
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass

        # Close streams
        for stream in [self._user_stream, self._agent_stream]:
            if stream:
                try:
                    await stream.aclose()
                except Exception:
                    pass

        user_samples = len(self._user_pcm) // SAMPLE_WIDTH
        agent_samples = len(self._agent_pcm) // SAMPLE_WIDTH
        logger.info(
            f"[RECORDER] Captured: user={user_samples} samples "
            f"({user_samples / SAMPLE_RATE:.1f}s), "
            f"agent={agent_samples} samples "
            f"({agent_samples / SAMPLE_RATE:.1f}s)"
        )

        if user_samples == 0 and agent_samples == 0:
            logger.warning("[RECORDER] No audio captured — skipping upload")
            return None

        # Build stereo WAV
        wav_bytes = self._build_stereo_wav()

        # Upload to Supabase
        storage_path = await self._upload_to_supabase(wav_bytes)
        return storage_path

    def _build_stereo_wav(self) -> bytes:
        """Interleave user (left) + agent (right) into a stereo WAV.

        Pads the shorter channel with silence so both are equal length.
        """
        # Decode both channels into lists of int16 samples
        user_count = len(self._user_pcm) // SAMPLE_WIDTH
        agent_count = len(self._agent_pcm) // SAMPLE_WIDTH

        max_samples = max(user_count, agent_count)

        if max_samples == 0:
            return b""

        # Pad shorter channel with silence
        user_padded = self._user_pcm + bytes(
            (max_samples - user_count) * SAMPLE_WIDTH
        )
        agent_padded = self._agent_pcm + bytes(
            (max_samples - agent_count) * SAMPLE_WIDTH
        )

        # Interleave: L R L R L R ... (user=left, agent=right)
        stereo = bytearray(max_samples * SAMPLE_WIDTH * 2)
        for i in range(max_samples):
            offset_mono = i * SAMPLE_WIDTH
            offset_stereo = i * SAMPLE_WIDTH * 2
            # Left = user
            stereo[offset_stereo:offset_stereo + SAMPLE_WIDTH] = (
                user_padded[offset_mono:offset_mono + SAMPLE_WIDTH]
            )
            # Right = agent
            stereo[offset_stereo + SAMPLE_WIDTH:offset_stereo + SAMPLE_WIDTH * 2] = (
                agent_padded[offset_mono:offset_mono + SAMPLE_WIDTH]
            )

        # Write WAV
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(2)  # stereo
            wf.setsampwidth(SAMPLE_WIDTH)
            wf.setframerate(SAMPLE_RATE)
            wf.writeframes(bytes(stereo))

        wav_data = buf.getvalue()
        duration_s = max_samples / SAMPLE_RATE
        logger.info(
            f"[RECORDER] Built stereo WAV: {len(wav_data)} bytes, "
            f"{duration_s:.1f}s, 16kHz/16bit/stereo"
        )
        return wav_data

    async def _upload_to_supabase(self, wav_bytes: bytes) -> str | None:
        """Upload WAV to Supabase Storage bucket.

        Returns the storage path on success, None on failure.
        """
        try:
            import os
            from supabase import create_client

            # Build storage path
            ts = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
            clean_phone = self._caller_phone.replace("+", "").replace(" ", "")
            storage_path = f"{self._room_name}/{ts}_{clean_phone}.wav"

            # Check if service key is available for elevated permissions
            service_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY") or os.environ.get("SUPABASE_SERVICE_KEY") or self._supabase_key
            client = create_client(self._supabase_url, service_key)

            logger.info(
                f"[RECORDER] Uploading to Supabase Storage: "
                f"bucket={self._bucket_name}, path={storage_path}, "
                f"size={len(wav_bytes)} bytes"
            )

            try:
                result = client.storage.from_(self._bucket_name).upload(
                    path=storage_path,
                    file=wav_bytes,
                    file_options={"content-type": "audio/wav"},
                )
            except Exception as upload_err:
                err_msg = str(upload_err)
                if "Bucket not found" in err_msg or "404" in err_msg:
                    logger.info(f"[RECORDER] Bucket '{self._bucket_name}' not found. Attempting auto-creation...")
                    try:
                        client.storage.create_bucket(self._bucket_name, options={"public": True})
                        # Retry upload
                        result = client.storage.from_(self._bucket_name).upload(
                            path=storage_path,
                            file=wav_bytes,
                            file_options={"content-type": "audio/wav"},
                        )
                    except Exception as bucket_err:
                        logger.error(
                            f"[RECORDER] Supabase bucket auto-creation failed: {bucket_err}. "
                            f"PLEASE ACTION: Go to Supabase Dashboard -> Storage -> Create a new bucket named '{self._bucket_name}'."
                        )
                        return None
                else:
                    raise upload_err

            logger.info(f"[RECORDER] Upload successful: {storage_path}")
            return storage_path

        except Exception as e:
            logger.error(f"[RECORDER] Supabase upload failed: {e}")
            return None
