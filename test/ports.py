"""Process boundary test. No external command may participate in a build."""
import os
import subprocess
import sys
from pathlib import Path

import host


def restrict_children():
    if sys.platform == "linux":
        import resource
        # The tester can start the seed. The seed cannot fork, even by absolute path.
        return dict(preexec_fn=lambda: resource.setrlimit(resource.RLIMIT_NPROC, (0, 0)))

    import ctypes as c
    k = c.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = c.c_void_p
    job = c.c_void_p(k.CreateJobObjectW(None, None))
    # JOBOBJECT_BASIC_LIMIT_INFORMATION on Win64. Allow just this test
    # and the one seed under observation in a nested job.
    limits = (c.c_uint32 * 16)()
    limits[4], limits[10] = 8, 2
    if not (job and k.SetInformationJobObject(job, 2, c.byref(limits), c.sizeof(limits))
            and k.AssignProcessToJobObject(job, c.c_void_p(-1))):
        raise c.WinError(c.get_last_error())
    return {}


def main():
    assert list(Path("tool").glob("seed-*")) == [host.SEED.relative_to(host.ROOT)]
    restrictions = restrict_children()

    def run(*args):
        subprocess.run([host.SEED, *args], check=True, timeout=930,
                       env=dict(os.environ, PATH=""), **restrictions)

    run("--target", "RV64I", "--goal", "Reverse")
    assert not host.COMPILER.exists()
    assert (host.OUT / "RV64I/Reverse.elf").read_bytes().startswith(b"\x7fELF")
    run("--reproduce")
    assert not host.COMPILER.exists()
    run("--verify", "--goal", "Reverse")
    assert host.SEED.read_bytes() == host.COMPILER.read_bytes()
    example = host.OUT / host.HOST / ("Reverse" + host.SUFFIX)
    assert host.execute(example, b"\0\xffA") == b"A\xff\0"
    print("PASS native build, reproduction, bootstrap and Reverse with empty PATH and child limits")


if __name__ == "__main__":
    main()
