import time
from unittest.mock import MagicMock, patch

import pytest


# Patch crew-level imports BEFORE importing crew2
with (
    patch("crew2.search_tool", MagicMock()),
    patch("crew2.llm", MagicMock()),
    patch("crew2._get_flux_url", return_value="http://test-flux"),
    patch("crew2._get_vox_url", return_value="http://test-vox"),
    patch("crew2._get_transcribe_url", return_value="http://test-transcribe"),
):
    from crew2 import (
        _run_with_timeout,
        generate_caption,
        generate_image,
        generate_voice,
        run_pipeline,
        transcribe_audio,
    )


class TestRunWithTimeout:
    def test_returns_result_when_fn_completes(self):
        def fast():
            return 42

        assert _run_with_timeout(fast) == 42

    def test_returns_fallback_on_timeout(self):
        def slow():
            time.sleep(10)
            return 99

        result = _run_with_timeout(slow, timeout=0.1)
        assert result == "The search timed out. Using general knowledge as fallback."

    def test_returns_result_with_args_via_lambda(self):
        assert _run_with_timeout(lambda: "hello") == "hello"


class TestRunPipeline:
    @patch("crew2.Crew")
    def test_returns_dict_with_expected_keys(self, MockCrew):
        mock_crew_instance = MagicMock()
        mock_crew_instance.kickoff.return_value = "IMAGE PROMPT: A beautiful scene"
        MockCrew.return_value = mock_crew_instance

        result = run_pipeline("test statement")

        assert isinstance(result, dict)
        assert "prompt" in result
        assert "result_corroborate" in result
        assert "result_opposite" in result
        assert result["prompt"] == "A beautiful scene"

    @patch("crew2.Crew")
    def test_prompt_parsing_case_sensitive(self, MockCrew):
        mock_crew_instance = MagicMock()
        mock_crew_instance.kickoff.return_value = (
            "Some text\nIMAGE PROMPT: Dragon in the sky\nmore"
        )
        MockCrew.return_value = mock_crew_instance

        result = run_pipeline("dragons")
        assert result["prompt"] == "Dragon in the sky"

    @patch("crew2.Crew")
    def test_prompt_none_when_missing(self, MockCrew):
        mock_crew_instance = MagicMock()
        mock_crew_instance.kickoff.return_value = "No image prompt here"
        MockCrew.return_value = mock_crew_instance

        result = run_pipeline("no image")
        assert result["prompt"] is None


class TestGenerateImage:
    @patch("httpx.post")
    def test_returns_bytes_on_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.content = b"fake_png_bytes"
        mock_post.return_value = mock_response

        result = generate_image("test prompt")
        assert result == b"fake_png_bytes"
        mock_post.assert_called_once()
        assert mock_post.call_args[1]["json"]["prompt"] == "test prompt"
        assert mock_post.call_args[1]["json"]["steps"] == 30

    @patch("httpx.post")
    def test_raises_on_http_error(self, mock_post):
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = Exception("HTTP 500")
        mock_post.return_value = mock_response

        with pytest.raises(Exception, match="HTTP 500"):
            generate_image("fail")


class TestGenerateCaption:
    def _make_httpx_response(self, text):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": text}}]
        }
        return mock_resp

    @patch("httpx.post")
    def test_parses_caption_and_style(self, mock_post):
        mock_post.return_value = self._make_httpx_response(
            "CAPTION: A beautiful narration about the subject.\nVOICE_STYLE: gentle narrator"
        )

        result = generate_caption("corr", "opp", "img prompt")

        assert result["caption"] == "A beautiful narration about the subject."
        assert result["voice_style"] == "gentle narrator"

    @patch("httpx.post")
    def test_missing_caption_returns_none(self, mock_post):
        mock_post.return_value = self._make_httpx_response(
            "VOICE_STYLE: deep voice"
        )

        result = generate_caption("c", "o", "p")
        assert result["caption"] is None
        assert result["voice_style"] == "deep voice"

    @patch("httpx.post")
    def test_missing_voice_style_returns_none(self, mock_post):
        mock_post.return_value = self._make_httpx_response(
            "CAPTION: Some narration here."
        )

        result = generate_caption("c", "o", "p")
        assert result["caption"] == "Some narration here."
        assert result["voice_style"] is None

    @patch("httpx.post")
    def test_voice_style_lowered(self, mock_post):
        mock_post.return_value = self._make_httpx_response(
            "CAPTION: Cap.\nVOICE_STYLE: Authoritative News Anchor"
        )

        result = generate_caption("c", "o", "p")
        assert result["voice_style"] == "authoritative news anchor"

    @patch("httpx.post")
    def test_raises_on_http_error(self, mock_post):
        mock_post.side_effect = Exception("Connection refused")

        with pytest.raises(Exception, match="Connection refused"):
            generate_caption("c", "o", "p")


class TestGenerateVoice:
    @patch("httpx.post")
    def test_returns_bytes_on_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.content = b"fake_wav_bytes"
        mock_post.return_value = mock_response

        result = generate_voice("girl", "Hello world")
        assert result == b"fake_wav_bytes"
        call_kwargs = mock_post.call_args[1]
        assert call_kwargs["json"]["text"] == "Hello world"
        assert call_kwargs["json"]["voice_style"] == "girl"

    @patch("httpx.post")
    def test_raises_on_http_error(self, mock_post):
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = Exception("HTTP 503")
        mock_post.return_value = mock_response

        with pytest.raises(Exception, match="HTTP 503"):
            generate_voice("girl", "fail")


class TestTranscribeAudio:
    @patch("httpx.post")
    def test_returns_transcription(self, mock_post):
        mock_response = MagicMock()
        mock_response.json.return_value = {"transcription": "hello world"}
        mock_post.return_value = mock_response

        with patch("builtins.open") as mock_open:
            mock_file = MagicMock()
            mock_file.read.return_value = b"fake_audio"
            mock_open.return_value.__enter__.return_value = mock_file

            result = transcribe_audio("/path/to/audio.wav")
            assert result == "hello world"

    @patch("httpx.post")
    def test_raises_on_http_error(self, mock_post):
        mock_post.side_effect = Exception("HTTP 503")

        with patch("builtins.open") as mock_open:
            mock_file = MagicMock()
            mock_file.read.return_value = b"fake_audio"
            mock_open.return_value.__enter__.return_value = mock_file

            with pytest.raises(Exception, match="HTTP 503"):
                transcribe_audio("/path/to/audio.wav")
