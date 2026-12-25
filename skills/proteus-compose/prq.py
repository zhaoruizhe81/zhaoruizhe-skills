"""Run the checkout directly, including with embedded Windows Python."""
import sys
from pathlib import Path

if __name__ == '__main__':
    if sys.platform == 'win32' and hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from proteus_compose.cli import main

    raise SystemExit(main())
