"""Score the three combined models with and without the simulated buildings, on real months only."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.evaluation.simulated_data import main
if __name__ == '__main__':
    main()
