import sys
from pathlib import Path

# Let tests import agent.py and tools.py from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
