"""Run the same bootstrap, regression suites and cross builds on either x64 host."""
import argparse
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tool import bootstrap
from runtime import variant
import compatibility
import examples
import fixedpoint
import heap
import language
import layout
import project
import reproduce
import service
import targets


def main():
    if not __debug__:
        sys.exit("Assertions are required")
    tests = dict(smoke=examples.main, language=language.main, projects=project.main,
                 layout=layout.main, service=service.main, heap=heap.main)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", nargs="?", default="verify",
                        choices=[*tests, "verify", "fixedpoint", "reproduce", "matrix"])
    suite = parser.parse_args().suite
    if suite in ("fixedpoint", "verify"):
        fixedpoint.main()
    if suite == "fixedpoint":
        return
    if suite == "reproduce":
        reproduce.reproduce()
        return
    if suite in ("verify", "matrix"):
        transcript = bootstrap.selfhost()
        if suite == "verify":
            reproduce.reproduce(transcript)
    else:
        bootstrap.build()
    if suite not in ("smoke", "service"):
        with TemporaryDirectory() as tmp:
            variant.observe(Path(tmp))
    for name, test in tests.items():
        if suite in ("verify", name):
            print("Running", name, flush=True)
            test()
    if suite in ("verify", "matrix"):
        builds = targets.matrix()
        packets = compatibility.main()
        if "GITHUB_OUTPUT" in os.environ:
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as out:
                print(bootstrap.HOST + "=" + builds + packets, file=out)


if __name__ == "__main__":
    main()
