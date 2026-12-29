"""Check a v2 publication against its modules and index the names in both."""
from argparse import ArgumentParser
from pathlib import Path, PurePosixPath
import sys

SHARED = Path(__file__).resolve().parents[1]
R6 = SHARED.parent / "compiler-r6"
sys.path.insert(0, str(R6 / "tools"))
from common import digest, record, require
from modules import SOURCE_LABEL, inventory, write_index


def module_paths(target):
    # r6/ is a source directory selector. The r6 auditor classifies
    # logical Runtime/ and Target/ paths independently of that selector.
    paths = {}
    for key in (target / "src/Modules").read_text("ascii").splitlines():
        path = PurePosixPath(key)
        require(path.suffix == ".vt" and not path.is_absolute() and ".." not in path.parts
                and str(path) == key and "\\" not in key and ":" not in key, "module key", key)
        name = key.removeprefix("r6/")
        roots = [R6] if name != key else [target, SHARED]
        matches = [root / "src" / name for root in roots if (root / "src" / name).is_file()]
        require(len(matches) == 1 and name not in paths, "ambiguous, missing or duplicate module", key)
        paths[name] = key, matches[0]
    return paths


def check_publication(paths, published):
    graph = inventory({name: path for name, (_, path) in paths.items()})
    lines = published.read_bytes().decode("ascii").splitlines(keepends=True)
    headers = [token for info in graph["files"].values() for token in info["headers"]]
    require(lines and lines[0] == " ".join(headers) + "\n", "external names or order")
    pos = 1
    for name, (key, path) in paths.items():
        # Verify literal bytes, including blank rows and final newlines.
        body = path.read_bytes().decode("ascii").splitlines(keepends=True)[1:]
        require(lines[pos:pos + 2] == ["\n", SOURCE_LABEL + key + "\n"], "source marker", key)
        pos += 2
        require(lines[pos:pos + len(body)] == body, "published body", key)
        graph["files"][name].update(start=pos, key=key)
        pos += len(body)
    require(pos == len(lines), "extra release content")
    for owner in graph["owners"].values():
        start = graph["files"][owner["file"]]["start"]
        owner["release"] = 1 if owner["kind"] == "identity" else start + owner["line"] - 1
    return graph


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("release/Verto.vt"))
    args = parser.parse_args()
    target = Path.cwd()
    paths = module_paths(target)
    graph = check_publication(paths, args.source)
    out = target / "build"
    out.mkdir(exist_ok=True)
    write_index(out, graph)
    summary = {"modules": len(paths), "owners": len(graph["owners"]),
               "relations": sum(len(items) for items in graph["relations"].values()),
               "runtime_reachable": len(graph["runtime"]["reachable"]),
               "runtime_outward": graph["runtime"]["outside_files"],
               "forbidden": graph["forbidden"], "source_sha256": digest(args.source), "result": "PASS"}
    record(out / "inventory.json", summary)
    print("PASS v2 modules, publication, ownership and runtime dependencies", summary["modules"],
          "modules,", summary["owners"], "names")


if __name__ == "__main__":
    main()
