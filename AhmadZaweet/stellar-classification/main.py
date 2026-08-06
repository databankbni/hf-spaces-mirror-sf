import argparse
import sys

import pandas as pd

from src.inference import StellarPredictor
from src.utils import load_config, setup_logging


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Stellar Object Classifier — classify SDSS photometric observations.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Single-sample mode
  python main.py --g 20.0 --r 19.0 --i 18.5 --z 18.0 --redshift 0.05

  # Batch mode (CSV in → CSV out)
  python main.py --input observations.csv --output predictions.csv
        """,
    )

    # Single-sample flags
    parser.add_argument("--g", type=float, help="Green filter magnitude")
    parser.add_argument("--r", type=float, help="Red filter magnitude")
    parser.add_argument("--i", type=float, help="Near-infrared filter magnitude")
    parser.add_argument("--z", type=float, help="Infrared filter magnitude")
    parser.add_argument("--redshift", type=float, help="Spectroscopic or photometric redshift")

    # Batch flags
    parser.add_argument(
        "--input", type=str, help="Path to input CSV (columns: g, r, i, z, redshift)"
    )
    parser.add_argument(
        "--output", type=str, help="Path to write predictions CSV (default: stdout)"
    )

    parser.add_argument("--config", type=str, default="config/config.yaml", help="Config file path")
    parser.add_argument(
        "--engine",
        choices=["lightgbm", "onnx"],
        help="Override inference engine from config (lightgbm requires requirements-dev.txt)",
    )

    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logger = setup_logging()
    config = load_config(args.config)

    if args.engine:
        config["model"]["engine"] = args.engine

    logger.info(f"--- Stellar Classification System ({config['model']['name']}) ---")

    try:
        predictor = StellarPredictor(config)
    except FileNotFoundError as e:
        logger.error(f"Error initialising predictor: {e}")
        sys.exit(1)

    if args.input:
        try:
            observations_df = pd.read_csv(args.input)
        except FileNotFoundError:
            logger.error(f"Input file not found: {args.input}")
            sys.exit(1)

        predictions = predictor.predict(observations_df)
        observations_df["prediction"] = predictions

        if args.output:
            observations_df.to_csv(args.output, index=False)
            logger.info(f"Predictions written to {args.output}")
        else:
            print(
                observations_df[["g", "r", "i", "z", "redshift", "prediction"]].to_string(
                    index=False
                )
            )
        return

    required = [args.g, args.r, args.i, args.z, args.redshift]
    if any(v is None for v in required):
        # Fall back to a demo sample when no args are given at all
        if all(v is None for v in required):
            logger.info("No arguments supplied — running demo sample (GALAXY-like).")
            sample = {"g": 20.0, "r": 19.0, "i": 18.5, "z": 18.0, "redshift": 0.05}
        else:
            print(
                "Error: provide all five flags (--g --r --i --z --redshift) or --input.",
                file=sys.stderr,
            )
            sys.exit(1)
    else:
        sample = {"g": args.g, "r": args.r, "i": args.i, "z": args.z, "redshift": args.redshift}

    prediction = predictor.predict(sample)[0]
    logger.info(f"Prediction: {prediction}")


if __name__ == "__main__":
    main()
