from pathlib import Path
import os

DATA = Path(os.getenv("PPRP_DATA_DIR") or Path(__file__).parent).resolve()
DATA.mkdir(parents=True, exist_ok=True)
