"""Modules of mkit that a copy of it may not ship."""
import importlib
import importlib.util


def load(name):
    """`mkit.<name>`, or None when this copy does not have it. Only an absent module is None:
    an import error inside a present one is raised."""
    full = f'{__package__}.{name}'
    if importlib.util.find_spec(full) is None:
        return None
    return importlib.import_module(full)
