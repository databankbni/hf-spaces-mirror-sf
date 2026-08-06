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
        {"torch": MagicMock(), "diffusers": MagicMock(), "huggingface_hub": MagicMock()},
    ):
        yield


class TestFluxGenerator:
    def test_generate_impl_returns_png_bytes(self):
        from flux_generator import FluxGenerator

        gen = FluxGenerator()
        gen.pipe = MagicMock()

        mock_image = MagicMock()
        gen.pipe.return_value.images = [mock_image]

        result = gen._generate_impl("test prompt", 30)

        gen.pipe.assert_called_once_with(
            prompt="test prompt", num_inference_steps=30, guidance_scale=3.5
        )
        mock_image.save.assert_called_once()
        assert isinstance(result, bytes)

    def test_generate_delegates_to_impl(self):
        from flux_generator import FluxGenerator

        gen = FluxGenerator()
        gen._generate_impl = MagicMock(return_value=b"png_data")

        result = gen._generate("test", 20)

        assert result == b"png_data"
        gen._generate_impl.assert_called_once_with("test", 20)

    def test_generate_endpoint_default_prompt(self):
        from flux_generator import FluxGenerator

        gen = FluxGenerator()
        gen._generate_impl = MagicMock(return_value=b"data")

        result = gen.generate({"steps": 10})

        assert result.media_type == "image/png"
        gen._generate_impl.assert_called_once_with("A cat wearing a spacesuit", 10)

    def test_generate_endpoint_custom_prompt(self):
        from flux_generator import FluxGenerator

        gen = FluxGenerator()
        gen._generate_impl = MagicMock(return_value=b"data")

        gen.generate({"prompt": "my prompt", "steps": 5})

        gen._generate_impl.assert_called_once_with("my prompt", 5)
