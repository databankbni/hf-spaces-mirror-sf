import unittest
import argparse
from unittest.mock import patch, MagicMock

# Import modules to test
from models import MarketingCopy
from cli import platform_converter, parse_arguments
from prompt_compiler import compile_prompts
from realtime_pipeline import get_token_limit_params

class TestCopywritingTransformer(unittest.TestCase):

    def test_pydantic_model_valid(self):
        """
        Verify valid copy configurations compile correctly.
        """
        copy = MarketingCopy(
            platform="instagram",
            headline="Introducing the Ultra Bottle!",
            body_content="Stay hydrated with the most advanced vacuum insulated smart water bottle. Keep drinks cold for 24h.",
            call_to_action="Get yours today!",
            hashtags=["hydrate", "smarttech"],
            character_count=99
        )
        self.assertEqual(copy.platform, "instagram")
        self.assertEqual(copy.character_count, 99)

    def test_pydantic_model_character_limit_exceeded(self):
        """
        Verify that platforms raise a ValidationError when character count limit is breached.
        """
        # Twitter limit is 280
        long_body = "A" * 281
        with self.assertRaises(ValueError):
            MarketingCopy(
                platform="twitter",
                headline="Oops",
                body_content=long_body,
                call_to_action="Buy",
                hashtags=["deal"],
                character_count=281
            )

    def test_pydantic_model_email_no_hashtags(self):
        """
        Verify emails are not allowed to have hashtags.
        """
        with self.assertRaises(ValueError):
            MarketingCopy(
                platform="email",
                headline="Hello",
                body_content="Dear partner, please read this copy.",
                call_to_action="Click here",
                hashtags=["annoyance"],
                character_count=36
            )

    def test_cli_platform_converter_valid(self):
        """
        Test that standard platforms convert correctly into structured tuples.
        """
        name, config = platform_converter("instagram")
        self.assertEqual(name, "instagram")
        self.assertEqual(config["limit"], 2200)
        self.assertEqual(config["max_hashtags"], 10)
        self.assertFalse(config["requires_subject"])

        name, config = platform_converter("email")
        self.assertEqual(name, "email")
        self.assertEqual(config["limit"], 5000)
        self.assertTrue(config["requires_subject"])

    def test_cli_platform_converter_invalid(self):
        """
        Test that unsupported platforms raise ArgumentTypeError.
        """
        with self.assertRaises(argparse.ArgumentTypeError):
            platform_converter("unknown_platform")

    def test_prompt_compiler(self):
        """
        Test that prompt variables and guidelines are correctly compiled.
        """
        platform_tuple = platform_converter("twitter")
        messages = compile_prompts("Smart Shoe", platform_tuple, "bold")
        
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0]["role"], "system")
        self.assertEqual(messages[1]["role"], "user")
        
        user_content = messages[1]["content"]
        self.assertIn("Smart Shoe", user_content)
        self.assertIn("TWITTER", user_content)
        self.assertIn("BOLD", user_content)
        self.assertIn("280 characters", user_content)

    def test_token_limit_decision_tree(self):
        """
        Test parameter mapping for modern reasoning models vs legacy models.
        """
        # Modern Reasoning Models (o1, gpt-4o) should map to max_completion_tokens
        gpt4o_params = get_token_limit_params("gpt-4o")
        self.assertIn("max_completion_tokens", gpt4o_params)
        self.assertEqual(gpt4o_params["max_completion_tokens"], 300)
        
        o1_params = get_token_limit_params("o1-mini")
        self.assertIn("max_completion_tokens", o1_params)
        
        # Legacy/standard models should map to max_tokens
        legacy_params = get_token_limit_params("gpt-4")
        self.assertIn("max_tokens", legacy_params)
        self.assertEqual(legacy_params["max_tokens"], 500)

if __name__ == "__main__":
    unittest.main()
