"""TrimForge Game Configurator: GDD -> GameSpec -> systems -> 2D plan -> engine build."""
import os
import sys

_V = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vendor")
if os.path.isdir(os.path.join(_V, "trimforge_core")) and _V not in sys.path:
    sys.path.insert(0, _V)

__version__ = "0.1.0"
