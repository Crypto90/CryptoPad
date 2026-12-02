"""
CryptoPad - a live controller overlay for OBS, with free colours and ControlTogether's skins.

Author: Crypto90
Repository: https://github.com/Crypto90/CryptoPad
License: GNU AGPL 3.0 (the code, from 0.3.4 on; MIT up to 0.3.3); the controller skins are licensed separately (see README.md)
"""

import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from cryptopad.app import main

    sys.exit(main())
