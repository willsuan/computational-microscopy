"""Keep the command printed in the Sparse STEM paper runnable from the root."""
import runpy
from pathlib import Path

if __name__ == "__main__":
    checker = Path(__file__).parent / "studies/sparse-stem-defect-detection/check_results.py"
    runpy.run_path(str(checker), run_name="__main__")
