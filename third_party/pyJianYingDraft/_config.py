"""capcut-mcp shim: the engine always targets CapCut (international).
The platform block is written by capcut_mcp from the installed CapCut, not here."""
from types import SimpleNamespace

IS_CAPCUT_ENV = True
_PROFILE = SimpleNamespace(is_capcut_env=True, platform=None)


def get_draft_profile(name=None):
    return _PROFILE
