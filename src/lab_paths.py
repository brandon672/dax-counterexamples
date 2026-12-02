"""Repository paths shared by the CLI, collectors and offline reports."""
from pathlib import Path
import sys


SOURCE_DIR = Path(__file__).resolve().parent
ROOT = SOURCE_DIR.parent

# Direct script runs start with src/ on sys.path. The public task definitions
# live beside it in benchdata/, alongside the frozen prompts consumed by the models.
if str(ROOT) not in sys.path:
    sys.path.insert(1, str(ROOT))
