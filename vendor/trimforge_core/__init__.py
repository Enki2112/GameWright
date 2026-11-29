"""TrimForge core: DCC-agnostic logic shared by the Blender add-on, the 3ds Max
plug-in and the Substance Painter round-trip plugin.

Pure Python 3.7+ (3ds Max 2022 ships 3.7). numpy is required for image work;
Pillow is optional and only used by the standalone CLI / tests.
"""

__version__ = "0.1.0"

from . import profile, texel, naming, scale, presets, highlow, refmodels, sizes, recognize, assembly, engine_send, systems  # noqa: F401  (no numpy needed)

try:  # image/UV modules need numpy
    from . import colorid, colorshift, classify, trimsheet, uvremap, composite, uvpack  # noqa: F401
    HAS_NUMPY = True
except ImportError:  # pragma: no cover - host without numpy
    HAS_NUMPY = False

from . import sbsar, painter_job, scanner, library  # noqa: F401,E402
