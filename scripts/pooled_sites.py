"""Train one model on all sites together and compare it with one model per site."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.models.pooled import main
if __name__ == '__main__':
    main()
