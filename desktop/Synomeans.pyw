"""Start Synomeans (double-click this file, or run: pythonw Synomeans.pyw)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from synomeans.main import main  # noqa: E402

sys.exit(main())
