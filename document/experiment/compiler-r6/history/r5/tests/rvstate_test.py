#!/usr/bin/env python3
"""Independent decoder checks, fixed ISA words and differential execution."""
import argparse
import json
from pathlib import Path
import random
import struct
import subprocess
import tempfile

from machine import (ROOT, WINDOW, BASE, check, compile_source, execute,
                     parse_state, read_elf)
from rvstate import execute_code, Trap, MASK


def microtests():
    r,m,_,_=parse_state({})
    stats={'positive':0,'negative':0}

    def run(*words, registers=r, memory=m, limit=64):
        # Constant ISA test vectors only. No input program is assembled here.
        image=struct.pack('<'+'I'*len(words),*words)
        out=execute_code(0x10000,0x10000,image,registers,memory,trace=True,limit=limit)
        check(out.status==0 and len(out.trace)==out.steps,out.trace)
        stats['positive']+=1
        return out

    def invalid(action,kind):
        try:
            action()
        except Trap as err:
            check(kind in str(err),kind,err)
            stats['negative']+=1
            return
        raise ValueError(('undetected trap',kind))

    finish=(0x05d00893,0x00000073)       # addi x17,x0,93 / ecall
    q=run(0xfff00013,0xfff00293,0x00128313,0x005283b3,0x03f29493,
          0x0054d593,0x0054d633,0x0072f693,*finish)
    check(q.regs[0]==0 and q.regs[5:8]==[MASK,0,MASK-1] and q.regs[9]==1<<63 and
          q.regs[11:14]==[1<<58,1,7],'arithmetic and shift limits',q.trace)
    r[5]=0xfedcba98c7659aff
    q=run(0xfe543c23,0xff843303,0x00540023,0x00044303,0x00541123,0x00245383,
          0x00542223,0x00446483,*finish)
    k=WINDOW//2
    check(q.memory[k-8:k+8].hex()=='ff9a65c798badcfeff00ff9aff9a65c7' and
          q.regs[6]==0xff and q.regs[7]==0x9aff and q.regs[9]==0xc7659aff and
          q.trace[1]['result']==hex(r[5]),'endian, signed offset, narrow reads',q.trace)
    for word,equal,less in [(0x00628463,True,False),(0x00629463,False,True),
                            (0x0062e463,False,True),(0x0080006f,True,True)]:
        for a,b,skip in [(19,19,equal),(0,MASK,less)]:
            r[5],r[6]=a,b
            q=run(word,0x00f00393,*finish)
            check(q.regs[7]==(0 if skip else 15),'branch',q.trace)
    for words,reason in [
        ((0x00143303,*finish),'unaligned'),        # LD +1
        ((0x005430a3,*finish),'unaligned'),        # SD +1
        ((0x00003283,*finish),'out of range'),     # LD through x0
        ((0x00503023,*finish),'out of range'),     # SD through x0
        ((0x00000073,),'ecall'),
        ((0x0000006f,),'budget'),
        ((0x0080006f,),'bad PC'),
        ((0x0020006f,*finish),'bad PC'),
        ((0xffffffff,),'unhandled'),
        ((0x00007083,*finish),'memory op'),
        ((0x04001093,*finish),'immediate op')]:
        invalid(lambda:run(*words),reason)
    invalid(lambda:run(*finish,registers=r[:8]),'32 unsigned')
    invalid(lambda:run(*finish,registers=[1]+r[1:]),'x0')
    invalid(lambda:run(*finish,registers=r[:8]+[0]+r[9:]),'x8')
    invalid(lambda:run(*finish,memory=b''),'window')
    invalid(lambda:read_elf(b''),'expected RV64')
    invalid(lambda:parse_state({'registers':{'x32':0}}),'register name')
    invalid(lambda:parse_state({'memory_start':0}),'outside')
    print('PASS fixed-word and state checks',stats)
    return stats


def differential(args,tmp):
    raw=tmp/'raw'
    subprocess.run(['gcc','-std=gnu11','-O3',ROOT/'accept/Raw.c','-o',raw],check=True)
    rng=random.Random(20261129)
    result={}
    for path in ['targets/Swap.vt','examples/Remap.vt','examples/machine/rr.vt',
                 'examples/machine/mr.vt','examples/machine/rm.vt','examples/machine/mm.vt',
                 'examples/machine/snapshot.vt','examples/machine/broadcast.vt']:
        image,info=compile_source(args.guest.resolve(),args.compiler.resolve(),(ROOT/path).read_bytes())
        entry,base,segment=read_elf(image)
        words=segment[entry-base:]
        stop=next(j for j in range(0,len(words),4) if words[j:j+4]==b'\x73\x00\x00\x00')
        straight=tmp/'line.bin'
        straight.write_bytes(words[:stop])
        for _ in range(args.rounds):
            r=[0]+[rng.getrandbits(64) for j in range(1,32)]
            r[8]=BASE
            m=rng.randbytes(WINDOW)
            state=struct.pack('<32Q',*r)+m
            ref=subprocess.run([raw,straight],input=state,capture_output=True,timeout=5,check=True)
            out=execute(image,r,m,trace=True)
            check(out.status==0 and struct.pack('<32Q',*out.regs)+out.memory==ref.stdout,
                  path,'register or byte mismatch')
        for bad in (image[:64], image[:-8], b'BAD!'+image[4:]):
            try:
                read_elf(bad)
            except Trap:
                continue
            raise ValueError('accepted malformed ELF')
        result[path]=dict(elf_sha256=info['elf_sha256'],words_before_ecall=stop//4,rounds=args.rounds)
    print('PASS Raw.c differential,',len(result)*args.rounds,'executions, 32 registers and 4096 bytes each')
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('guest',type=Path)
    ap.add_argument('compiler',type=Path)
    ap.add_argument('--rounds',type=int,default=64)
    ap.add_argument('--report',type=Path)
    args=ap.parse_args()
    with tempfile.TemporaryDirectory() as temp:
        report=dict(micro=microtests(),differential=differential(args,Path(temp)))
    if args.report:
        args.report.write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    main()
