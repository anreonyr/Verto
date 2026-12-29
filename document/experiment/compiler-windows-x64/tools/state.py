#!/usr/bin/env python3
"""Run a compiled x64 state program against a JSON input."""
from pathlib import Path
import sys

from host import run

# The distribution places the common adapter next to this entry point.
sys.path.append(str(Path(__file__).resolve().parents[2] / "compiler-x64/tools"))
from state_packet import main

if __name__ == "__main__":
    sys.exit(main(run))
