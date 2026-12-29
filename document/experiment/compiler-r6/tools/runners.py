"""Compile the uninstrumented and observing runners, including both service devices."""
from pathlib import Path
import sys
from common import digest
from meter import build_tools

if __name__=='__main__':
    for name,exe in build_tools(Path(sys.argv[1])).items():
        print(digest(exe),name)
