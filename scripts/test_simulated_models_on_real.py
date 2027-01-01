"""Score the simulated-only models on real readings, next to the app model, on the same hours."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.evaluation.simulated_on_real import main
if __name__ == '__main__':
    main()
