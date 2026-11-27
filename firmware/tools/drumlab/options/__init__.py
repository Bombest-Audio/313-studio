"""Every drum option, collected from the modules in this package (each defines OPTIONS: list[common.Option])."""
import importlib
import pkgutil


def all_options():
    out = []
    for m in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        mod = importlib.import_module(f"{__name__}.{m.name}")
        out.extend(getattr(mod, "OPTIONS", []))
    ids = [o.id + "/" + o.drum for o in out]
    assert len(ids) == len(set(ids)), "duplicate option ids"
    return out
