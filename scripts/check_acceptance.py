"""Check the generator advice against the acceptance condition and the operator's own choices."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.evaluation.acceptance import main
if __name__ == '__main__':
    main()
