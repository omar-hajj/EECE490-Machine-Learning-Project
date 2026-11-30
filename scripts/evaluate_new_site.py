"""Evaluate the project's method on a new site's hourly data (default: the Souraya building)."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.evaluation.new_site import main
if __name__ == '__main__':
    main()
