"""Single source of truth for the published TESSRYX version.

The facade's flat v1 surface is frozen at this version. A shape change that
adds or removes a public name bumps the version; ``tessryx.release`` checks
that ``pyproject.toml``, this module and the Zone 2 baseline agree.
"""

__version__ = "1.0.0"

#: The exact pin a Zone 2 production consumer must carry.
ZONE2_PIN = "tessryx==" + __version__

__all__ = ["__version__", "ZONE2_PIN"]
