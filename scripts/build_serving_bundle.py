"""Build the served bundle (the combined model) without re-running the evaluation."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.models.combined_training import main
if __name__ == '__main__':
    if '--skip-evaluation' not in sys.argv:
        sys.argv.append('--skip-evaluation')
    main()
