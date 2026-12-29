// Bounded RV64I straight-line test runner. Reuse the exact Guest.c decoder.
// stdin: x0..x31 as 32 little-endian words, then the 4096 bytes at RW.
// stdout: the final state in the same format. No program-specific behavior.
#define main verto_program_main
#include "../work/Guest.c"
#undef main
enum {WINDOW=4096, MAX_INSTRUCTIONS=1024};

int main(int argc, char **argv) {
    if (argc!=2) fail("usage: raw code.bin < state.in > state.out");
    FILE *f=fopen(argv[1],"rb");
    if(!f) fail("cannot open code");
    unsigned char raw[4*MAX_INSTRUCTIONS+1];
    size_t n=fread(raw,1,sizeof raw,f);
    if (ferror(f) || fclose(f) || !n || n%4) fail("invalid code length");
    uint64_t reg[33]={0};
    unsigned char *window=memory(RW,1);
    if(fread(reg,8,32,stdin)!=32 || reg[0] || fread(window,1,WINDOW,stdin)!=WINDOW ||
       fgetc(stdin)!=EOF || ferror(stdin)) fail("invalid initial state");
    for (size_t pos=0;pos<n;pos+=4) {
        Ins s=decode(u32(raw+pos), BASE+pos, BASE+n);
        uint64_t addr=reg[s.a]+s.k;
        if(s.op==ADDI) {
            reg[s.d]=addr;
        } else if (s.op==LD || s.op==SD) {
            if (addr<RW || addr>RW+WINDOW-8 || (addr&7)) fail("out-of-bounds or unaligned");
            if (s.op==LD) reg[s.d]=u64(memory(addr,0));
            else memcpy(memory(addr,1),reg+s.b,8);
        } else fail("unsupported instruction");
    }
    if (fwrite(reg,8,32,stdout)!=32 || fwrite(window,1,WINDOW,stdout)!=WINDOW ||
            fflush(stdout)) fail("cannot write final state");
    return 0;
}
