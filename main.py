"""Convenience wrapper so `python main.py` still works without installing.

Equivalent to `msas run`. See README for all commands.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from msas.cli import main  # noqa: E402

if __name__ == "__main__":
    main(sys.argv[1:] or ["run"])
