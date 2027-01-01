"""Registry: every sources/<key>.py that defines KEY is picked up."""
import importlib
import pkgutil
import traceback

SOURCES = {}
for _m in pkgutil.iter_modules(__path__):
    if _m.name == "base" or _m.name.startswith("_"):
        continue
    try:
        _mod = importlib.import_module(f"{__name__}.{_m.name}")
        if hasattr(_mod, "KEY"):
            SOURCES[_mod.KEY] = _mod
    except Exception:
        traceback.print_exc()
