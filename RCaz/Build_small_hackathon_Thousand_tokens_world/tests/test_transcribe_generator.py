import base64
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True)
def _mock_modal():
    with (
        patch("modal.App.cls", side_effect=lambda **kw: lambda cls: cls),
        patch("modal.App.function", side_effect=lambda **kw: lambda fn: fn),
    ):
        yield


@pytest.fixture(autouse=True)
def _mock_heavy_imports():
    with patch.dict(
        "sys.modules",
        {
            "torch": MagicMock(),
            "transformers": MagicMock(),
            "librosa": MagicMock(),
            "soundfile": MagicMock(),
            "requests": MagicMock(),
        },
    ):
        yield


class TestCohereTranscriber:
    def test_transcribe_with_base64_audio(self):
        from transcribe_generator import CohereTranscriber

        gen = CohereTranscriber()
        gen.device = "cpu"
        gen.processor = MagicMock()
        gen.model = MagicMock()

        audio_b64 = base64.b64encode(b"fake_wav_data").decode()

        with (
            patch("soundfile.read", return_value=(MagicMock(ndim=1), 16000)),
            patch.object(
                gen.processor, "batch_decode", return_value=["hello world"]
            ),
        ):
            result = gen.transcribe({"audio": audio_b64})
            assert "transcription" in result.body.decode()

    def test_transcribe_with_audio_url(self):
        from transcribe_generator import CohereTranscriber

        gen = CohereTranscriber()
        gen.device = "cpu"
        gen.processor = MagicMock()
        gen.model = MagicMock()

        with (
            patch("requests.get") as mock_requests_get,
            patch("soundfile.read", return_value=(MagicMock(ndim=1), 16000)),
            patch.object(
                gen.processor, "batch_decode", return_value=["test"]
            ),
        ):
            mock_resp = MagicMock()
            mock_resp.content = b"remote_audio"
            mock_requests_get.return_value = mock_resp

            result = gen.transcribe({"audio_url": "https://example.com/audio.wav"})
            assert "transcription" in result.body.decode()

    def test_transcribe_no_audio_returns_400(self):
        from transcribe_generator import CohereTranscriber

        gen = CohereTranscriber()
        gen.model = MagicMock()
        gen.processor = MagicMock()

        from starlette.responses import JSONResponse

        result = gen.transcribe({})
        assert isinstance(result, JSONResponse)
        assert result.status_code == 400

    def test_transcribe_resamples_if_needed(self):
        from transcribe_generator import CohereTranscriber

        gen = CohereTranscriber()
        gen.device = "cpu"
        gen.processor = MagicMock()
        gen.model = MagicMock()

        audio_b64 = base64.b64encode(b"test").decode()

        with (
            patch("soundfile.read", return_value=(MagicMock(ndim=1), 8000)),
            patch("librosa.resample", return_value=MagicMock(ndim=1)) as mock_resample,
            patch.object(
                gen.processor, "batch_decode", return_value=["resampled"]
            ),
        ):
            gen.transcribe({"audio": audio_b64})
            mock_resample.assert_called_once()
