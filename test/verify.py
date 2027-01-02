"""Run the same bootstrap, regression suites and cross builds on either x64 host."""
import argparse
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import host
from runtime import variant
import compatibility
import definitions
import examples
import fixedpoint
import heap
import language
import octets
import layout
import project
import reproduce
import service
import targets


def main():
    if not __debug__:
        sys.exit("Assertions are required")
    tests = dict(smoke=examples.main, language=language.main, octets=octets.main, projects=project.main,
                 layout=layout.main, service=service.main, heap=heap.main,
                 definitions=definitions.main)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", nargs="?", default="verify",
                        choices=[*tests, "verify", "fixedpoint", "reproduce", "matrix"])
    suite = parser.parse_args().suite
    if suite in ("fixedpoint", "verify"):
        fixedpoint.main()
    if suite == "fixedpoint":
        return
    if suite == "reproduce":
        host.build("--reproduce")
        reproduce.reproduce()
        return
    if suite in ("verify", "matrix"):
        host.build("--verify")
    else:
        host.build()
    if suite not in ("smoke", "service", "definitions"):
        with TemporaryDirectory() as tmp:
            variant.observe(Path(tmp))
    for name, test in tests.items():
        if suite in ("verify", name):
            print("Running", name, flush=True)
            test()
    if suite in ("verify", "matrix"):
        builds, transcript = targets.matrix()
        if suite == "verify":
            reproduce.reproduce(transcript)
        packets = compatibility.main()
        if "GITHUB_OUTPUT" in os.environ:
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as out:
                print(host.HOST + "=" + builds + packets, file=out)


if __name__ == "__main__":
    main()
