"""Train Ridge, XGBoost and the neural network on every dataset combined, score them, and build the served bundle."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.models.combined_training import main
if __name__ == '__main__':
    main()
