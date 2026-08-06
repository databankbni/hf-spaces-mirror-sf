from src.utils import load_config


def test_load_config():
    config = load_config("config/config.yaml")
    assert isinstance(config, dict)
    assert "data" in config
    assert "model" in config
    assert "features" in config
