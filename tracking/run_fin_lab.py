"""One-click PyCharm launcher for the Fin Lab COM7 dashboard."""

from pathlib import Path
import runpy
import sys


if __name__ == "__main__":
    project = Path(__file__).resolve().parent
    bridge = project / "bridge" / "read_mpu_com7.py"
    sys.argv = [str(bridge), "--port", "COM7"]
    runpy.run_path(str(bridge), run_name="__main__")
