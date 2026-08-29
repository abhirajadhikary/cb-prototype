import sys
from pathlib import Path

# Ensure the project root (containing `app/`) is importable when running
# `pytest` from anywhere within the repo.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
