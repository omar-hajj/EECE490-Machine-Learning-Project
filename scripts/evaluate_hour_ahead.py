"""Train the coming-hour models on simulated buildings and score them on simulated and real readings."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.evaluation.hour_ahead import main
if __name__ == '__main__':
    main()
