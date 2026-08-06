import logging
import sys
from typing import Any

import yaml


def load_config(path: str = "config/config.yaml") -> dict[str, Any]:
    """Load and return a YAML configuration file."""
    with open(path) as f:
        config: dict[str, Any] = yaml.safe_load(f)
        return config


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure root logging and return the project-level logger."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    return logging.getLogger("stellar_classification")
