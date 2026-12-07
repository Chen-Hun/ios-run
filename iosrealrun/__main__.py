# SPDX-License-Identifier: MPL-2.0

"""支持 ``python -m iosrealrun``。"""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
