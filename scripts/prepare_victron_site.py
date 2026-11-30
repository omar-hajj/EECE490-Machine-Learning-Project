"""Turn a Victron VRM data export (ZIP) into time-weighted hourly data."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from lebanon_energy.data.victron import main
if __name__ == '__main__':
    main()
