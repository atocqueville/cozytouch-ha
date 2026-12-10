"""Charge `auth` et `dhw` sans exécuter `__init__.py` (qui exige Home Assistant) : ces modules n'en dépendent pas."""

import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "custom_components"
for name, path in (("custom_components", ROOT), ("custom_components.cozytouch_ha", ROOT / "cozytouch_ha")):
    module = types.ModuleType(name)
    module.__path__ = [str(path)]
    sys.modules[name] = module
