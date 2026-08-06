from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture(autouse=True, scope="class")
def _mock_modal():
    with (
        patch("modal.App.cls", side_effect=lambda **kw: lambda cls: cls),
        patch("modal.App.function", side_effect=lambda **kw: lambda fn: fn),
    ):
        yield


@pytest.fixture(autouse=True, scope="class")
def _mock_heavy_deps():
    """Make heavy ML deps importable before voxcpm_generator module is loaded."""
    with patch.dict(
        "sys.modules",
        {
            "datasets": MagicMock(),
            "voxcpm": MagicMock(),
            "soundfile": MagicMock(),
        },
    ):
        yield


def _make_gen():
    """Create a VoxCPMGenerator without running __init__."""
    from voxcpm_generator import VoxCPMGenerator

    gen = object.__new__(VoxCPMGenerator)
    gen.model = MagicMock()
    return gen


class TestVoxCPMGenerator:
    def test_synthesize_impl_prepends_style(self):
        gen = _make_gen()
        gen.model.generate.return_value = [0.1, 0.2, 0.3]
        gen.model.tts_model.sample_rate = 24000

        with patch("soundfile.write") as mock_sf:
            gen._synthesize_impl("hello world", "girl")

            gen.model.generate.assert_called_once()
            call_kwargs = gen.model.generate.call_args[1]
            assert call_kwargs["text"] == "(girl)hello world"
            assert call_kwargs["cfg_value"] == 2.0
            assert call_kwargs["inference_timesteps"] == 10
            mock_sf.assert_called_once()

    def test_synthesize_impl_no_style(self):
        gen = _make_gen()
        gen.model.generate.return_value = [0.1, 0.2]
        gen.model.tts_model.sample_rate = 24000

        with patch("soundfile.write"):
            gen._synthesize_impl("hello", "")
            call_kwargs = gen.model.generate.call_args[1]
            assert call_kwargs["text"] == "hello"

    def test_synthesize_delegates(self):
        gen = _make_gen()
        gen._synthesize_impl = MagicMock(return_value=b"wav_data")

        result = gen._synthesize("test", "girl", "/ref.wav")

        gen._synthesize_impl.assert_called_once_with("test", "girl", "/ref.wav")
        assert result == b"wav_data"

    def test_synthesize_endpoint_parses_body(self):
        gen = _make_gen()
        gen._synthesize_impl = MagicMock(return_value=b"wav")

        result = gen.synthesize({"text": "hello", "voice_style": "surfer"})

        gen._synthesize_impl.assert_called_once_with(
            "hello", "surfer", "/root/reference_audio.wav"
        )
        assert result.media_type == "audio/wav"

    def test_synthesize_endpoint_default_ref(self):
        gen = _make_gen()
        gen._synthesize_impl = MagicMock(return_value=b"wav")

        gen.synthesize({"text": "hello"})

        gen._synthesize_impl.assert_called_once_with(
            "hello", "", "/root/reference_audio.wav"
        )
