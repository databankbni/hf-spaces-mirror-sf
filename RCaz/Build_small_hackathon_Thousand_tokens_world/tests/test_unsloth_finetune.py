from unittest.mock import MagicMock, patch

import pytest


HEAVY_DEPS = {
    "unsloth": MagicMock(),
    "datasets": MagicMock(),
    "torch": MagicMock(),
    "wandb": MagicMock(),
    "transformers": MagicMock(),
    "trl": MagicMock(),
    "unsloth.chat_templates": MagicMock(),
    "unsloth.FastLanguageModel": MagicMock(),
}


@pytest.fixture(autouse=True, scope="class")
def _mock_heavy_deps():
    """Keep heavy deps available for module-level imports + subsequent function calls."""
    with (
        patch.dict("sys.modules", HEAVY_DEPS),
        patch("modal.Image.debian_slim"),
        patch("modal.Image.imports"),
        patch("modal.App.cls", side_effect=lambda **kw: lambda cls: cls),
        patch("modal.App.function", side_effect=lambda **kw: lambda fn: fn),
        patch("modal.Retries", return_value=MagicMock()),
        patch("modal.Secret.from_name", return_value=MagicMock()),
    ):
        import unsloth_finetune

        unsloth_finetune.TrainingArguments = MagicMock()
        unsloth_finetune.SFTTrainer = MagicMock()
        yield


class TestTrainingConfig:
    def test_default_experiment_name_generated(self):
        import unsloth_finetune as mod

        config = mod.TrainingConfig(
            model_name="test/model",
            dataset_name="test/data",
            max_seq_length=2048,
            load_in_4bit=True,
            load_in_8bit=False,
            lora_r=16,
            lora_alpha=16,
            lora_dropout=0.0,
            lora_bias="none",
            use_rslora=False,
            optim="adamw_8bit",
            batch_size=4,
            gradient_accumulation_steps=1,
            packing=False,
            use_gradient_checkpointing="unsloth",
            learning_rate=2e-4,
            lr_scheduler_type="cosine",
            warmup_ratio=0.06,
            weight_decay=0.01,
            max_steps=5,
            save_steps=2,
            eval_steps=2,
            logging_steps=1,
            seed=105,
        )

        assert config.experiment_name is not None
        assert "model" in config.experiment_name
        assert "r16" in config.experiment_name

    def test_custom_experiment_name_used(self):
        import unsloth_finetune as mod

        config = mod.TrainingConfig(
            model_name="test/model",
            dataset_name="test/data",
            max_seq_length=2048,
            load_in_4bit=True,
            load_in_8bit=False,
            lora_r=16,
            lora_alpha=16,
            lora_dropout=0.0,
            lora_bias="none",
            use_rslora=False,
            optim="adamw_8bit",
            batch_size=4,
            gradient_accumulation_steps=1,
            packing=False,
            use_gradient_checkpointing="unsloth",
            learning_rate=2e-4,
            lr_scheduler_type="cosine",
            warmup_ratio=0.06,
            weight_decay=0.01,
            max_steps=5,
            save_steps=2,
            eval_steps=2,
            logging_steps=1,
            seed=105,
            experiment_name="my-custom-exp",
        )

        assert config.experiment_name == "my-custom-exp"


class TestGetStructuredPaths:
    def test_returns_dataset_and_checkpoint_keys(self):
        import unsloth_finetune as mod

        config = mod.TrainingConfig(
            model_name="m", dataset_name="test/data", max_seq_length=1024,
            load_in_4bit=True, load_in_8bit=False, lora_r=8, lora_alpha=8,
            lora_dropout=0.0, lora_bias="none", use_rslora=False,
            optim="adamw_8bit", batch_size=2, gradient_accumulation_steps=1,
            packing=False, use_gradient_checkpointing="unsloth",
            learning_rate=2e-4, lr_scheduler_type="cosine",
            warmup_ratio=0.06, weight_decay=0.01, max_steps=1,
            save_steps=1, eval_steps=1, logging_steps=1, seed=42,
        )

        paths = mod.get_structured_paths(config)

        assert "dataset_cache" in paths
        assert "checkpoints" in paths


class TestSetupModelForTraining:
    def test_calls_get_peft_model(self):
        import unsloth_finetune as mod

        config = mod.TrainingConfig(
            model_name="m", dataset_name="d", max_seq_length=1024,
            load_in_4bit=True, load_in_8bit=False, lora_r=8, lora_alpha=8,
            lora_dropout=0.0, lora_bias="none", use_rslora=False,
            optim="adamw_8bit", batch_size=2, gradient_accumulation_steps=1,
            packing=False, use_gradient_checkpointing="unsloth",
            learning_rate=2e-4, lr_scheduler_type="cosine",
            warmup_ratio=0.06, weight_decay=0.01, max_steps=1,
            save_steps=1, eval_steps=1, logging_steps=1, seed=42,
        )

        with patch.object(mod.FastLanguageModel, "get_peft_model") as mock_get:
            mock_model = MagicMock()
            mod.setup_model_for_training(mock_model, config)
            mock_get.assert_called_once()


class TestCreateTrainingArguments:
    def test_returns_training_arguments(self):
        import unsloth_finetune as mod

        config = mod.TrainingConfig(
            model_name="m", dataset_name="d", max_seq_length=1024,
            load_in_4bit=True, load_in_8bit=False, lora_r=8, lora_alpha=8,
            lora_dropout=0.0, lora_bias="none", use_rslora=False,
            optim="adamw_8bit", batch_size=2, gradient_accumulation_steps=1,
            packing=False, use_gradient_checkpointing="unsloth",
            learning_rate=2e-4, lr_scheduler_type="cosine",
            warmup_ratio=0.06, weight_decay=0.01, max_steps=1,
            save_steps=1, eval_steps=1, logging_steps=1, seed=42,
        )

        with patch.object(mod, "TrainingArguments") as mock_ta:
            mod.create_training_arguments(config, "/tmp/output")
            mock_ta.assert_called_once()


class TestCheckForExistingCheckpoint:
    def test_none_when_no_checkpoint_dir(self):
        import unsloth_finetune as mod

        with patch("pathlib.Path") as mock_path:
            mock_path.return_value.exists.return_value = False
            result = mod.check_for_existing_checkpoint({"checkpoints": mock_path.return_value})
            assert result is None

    def test_none_when_no_checkpoints(self):
        import unsloth_finetune as mod

        with patch("pathlib.Path") as mock_path:
            mock_path.return_value.exists.return_value = True
            mock_path.return_value.glob.return_value = []
            result = mod.check_for_existing_checkpoint({"checkpoints": mock_path.return_value})
            assert result is None

    def test_returns_latest_checkpoint(self):
        import unsloth_finetune as mod

        with patch("pathlib.Path") as mock_path:
            mock_path.return_value.exists.return_value = True
            mock_cp1 = MagicMock()
            mock_cp1.name = "checkpoint-100"
            mock_cp1.__str__.return_value = "/checkpoint-100"
            mock_cp2 = MagicMock()
            mock_cp2.name = "checkpoint-200"
            mock_cp2.__str__.return_value = "/checkpoint-200"
            mock_path.return_value.glob.return_value = [mock_cp1, mock_cp2]

            result = mod.check_for_existing_checkpoint({"checkpoints": mock_path.return_value})
            assert result is not None
            assert mock_cp2.name in result
