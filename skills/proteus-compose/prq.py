"""Run the checkout directly, including with embedded Windows Python."""
import sys
from pathlib import Path

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from proteus_compose.cli import main

    raise SystemExit(main())
