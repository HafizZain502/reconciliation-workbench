"""Write data/playground/reconciliation.json and manifest.json from the scenarios and the sample.

    python scripts/export_playground.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from recon.fixtures import write  # noqa: E402

if __name__ == "__main__":
    for path in write():
        print(f"wrote {path}")
