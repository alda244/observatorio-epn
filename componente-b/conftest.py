"""Load workspace packages before importlib collects their sibling test folders.

This prevents pytest from creating namespace placeholders named ``etl``/``api``
for the repository directories, which would hide the installed src packages.
"""

import api as api  # noqa: F401
import etl as etl  # noqa: F401
