"""PyInstaller entry point for the Tool 1 executable."""

import argparse

from src.tool1.service import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Tool 1: transcribe and identify ALTAS_SARA_FP rows pending validation"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="read and write the test database instead of production",
    )
    args = parser.parse_args()
    run(debug=args.debug)
