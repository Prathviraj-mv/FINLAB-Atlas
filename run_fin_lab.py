"""Start the relocated Fin Lab project from its original entry point."""

from pathlib import Path
import runpy


if __name__ == "__main__":
    launcher = Path(__file__).resolve().parent / "tracking" / "run_fin_lab.py"
    runpy.run_path(str(launcher), run_name="__main__")
