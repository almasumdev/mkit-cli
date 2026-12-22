"""Importing this package registers every command."""
from . import meta, doctor, init, dev, release, store, money, insight, aso, art, firebase_cmds, selfcmd, guide, company_cmds  # noqa: F401
from .. import optional

if _local := optional.load('local_extras'):
    _local.load_commands()   # families a copy may not ship, registered at this place in the list

from . import ios, ui, use  # noqa: E402,F401
