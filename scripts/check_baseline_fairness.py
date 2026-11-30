"""Check whether the ML gain survives a baseline given the same holiday information and safety margin."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.evaluation.fairness import main
if __name__ == '__main__':
    main()
