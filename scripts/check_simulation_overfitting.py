"""Check that the models did not memorise the simulated buildings or depend on one family of them."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.evaluation.simulation_overfitting import main
if __name__ == '__main__':
    main()
