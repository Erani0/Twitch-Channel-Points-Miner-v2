"""One-time switch of ``watch_event_transport`` to "gql".

"gql" is the default for everybody.  Existing installations get it once: a missing
key or any older value ("spade") in ``MINE_CONFIG`` becomes "gql".  A marker file
next to config.py remembers that the switch ran, so a later deliberate change back
to "spade" in the settings is never overwritten.
"""

import ast
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

MARKER_NAME = ".eranio_transport_gql"
KEY = "watch_event_transport"


def current_value(config_path):
    """The literal value in MINE_CONFIG, or None when missing."""

    from TwitchChannelPointsMiner.config_editor import _assignment

    tree = ast.parse(Path(config_path).read_text(encoding="utf-8"))
    node = _assignment(tree, "MINE_CONFIG")
    if not isinstance(node, ast.Dict):
        return None
    for key, value in zip(node.keys, node.values):
        if isinstance(key, ast.Constant) and key.value == KEY and isinstance(value, ast.Constant):
            return value.value
    return None


def migrate(config_path):
    """True when the value was changed; False when nothing was to do or it failed."""

    config_path = Path(config_path)
    marker = config_path.parent / MARKER_NAME
    if marker.exists() or not config_path.is_file():
        return False
    changed = False
    try:
        if current_value(config_path) != "gql":
            from TwitchChannelPointsMiner.config_editor import _set_dict_items

            _set_dict_items(config_path, "MINE_CONFIG", {KEY: '"gql"'})
            changed = True
        marker.write_text("watch_event_transport wurde einmalig auf gql gestellt\n", encoding="utf-8")
    except Exception:
        logger.debug("watch_event_transport nicht umgestellt", exc_info=True)
        return False
    if changed:
        logger.info('watch_event_transport steht jetzt auf "gql" (neuer Standard).')
    return changed
