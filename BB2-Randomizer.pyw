# Double-click this file to open the Boundless Black 2 Randomizer (needs Python 3.9+).
# Also the entry point used to build BB2-Randomizer.exe.
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from bb2rando.gui import main

main()
