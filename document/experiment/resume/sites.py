"""Probe the actual suspended cells in a temporary runner. No image edits."""
from pathlib import Path
import subprocess as sp
import sys, tempfile, re

probe = r"""
    static U cell, floor;
    if (pc == base + 672) fprintf(stderr, "begin\n");
    if (pc == base + 740 && x[4] != base + 1484) {
      // Exchange: the top frame returns to Share. The frame below it
      // holds the suspended call and its observer. GetArg, Complete and
      // Send take three packets, so x4 points 24 bytes past the label.
      if (cell || read64(x[18]-8) != base+1608) stop("unshared send");
      cell = read64(x[18]-32);
      if (read64(cell) != base+1020 || read64(cell+16)+24 != x[4])
        stop("expected a suspended exchange");
      floor = x[19];
      fprintf(stderr, "send %llu %llu\n", (unsigned long long)cell,
              (unsigned long long)floor);
    }
    if (cell && pc == base + 1644) {
      // Last instruction of Share. x6 is the destination, x10 the result.
      if (x[6] != cell || x[19] < floor ||
          (read64(cell) != base+936 && read64(cell) != base+964))
        stop("lost cell");
      for (U i = 0; i < 24; i += 8)
        if (read64(cell+i) != read64(x[10]+i)) stop("bad copy");
      fprintf(stderr, "share %llu %llu\n", (unsigned long long)cell,
              (unsigned long long)x[19]);
      cell = 0;
    }
"""
def trace(goal):
    text=Path('tool/run.c').read_text()
    marker='    W u;'
    assert text.count(marker)==1
    with tempfile.TemporaryDirectory() as tmp:
        binary=Path(tmp)/'supply'
        sp.run(['cc','-O3','-std=c11','-DSUPPLY','-D_GNU_SOURCE','tool/supply.c','-x','c','-','-o',binary],
               input=text.replace(marker,probe+marker).encode(),check=True)
        p=sp.run([binary,'build/core.elf','source',goal],capture_output=True)
        assert not p.returncode,p.stderr[-900:]
        assert p.stdout==Path('build',goal+'.elf').read_bytes()
    log=p.stderr.decode()
    assert log.splitlines().count('begin')==1
    assert re.findall(r'^exit=0 steps=(\d+)',log,re.M)==re.findall(
        r'^exit=0 steps=(\d+)',Path('build',goal+'.log').read_text(),re.M)
    out=set()
    prev=0
    for start,heap,key,end,after in re.findall(
            r'^send (\d+) (\d+)\n(?:read|run) (\S+)\n(?:exit=0 .*\n)?share (\d+) (\d+)$',log,re.M):
        assert start==end and start not in out and prev<=int(heap)<=int(after)
        out.add(start)
        print(goal,key,start,end,heap,after,sep='\t')
        prev=int(after)
    assert len(out)==int(re.search(r'exchanges=(\d+)',log)[1])
if __name__=='__main__':
    if not __debug__: raise RuntimeError('enable assertions')
    print('goal','key','before','after','heapBefore','heapAfter',sep='\t')
    for goal in sys.argv[1:]: trace(goal)
