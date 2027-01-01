"""Train Ridge, XGBoost and the neural network on simulated buildings only and score unseen simulated buildings."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.evaluation.simulated_benchmark import main
if __name__ == '__main__':
    main()
