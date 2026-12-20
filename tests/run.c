/* Small little-endian RV64I runner for these static test images.
   The non-SEED path accepts only read(0), write(1), exit; no compiler services. */
#include <elf.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#ifdef PROFILE_CELLS
#define RUNNER_CELLS 134217728
#else
#define RUNNER_CELLS 33554432
#endif
enum { BASE=65536, WINDOW=524288, SOURCE=1048576, TEMP=4194304,
       CELLS=67108864, LIMIT=33554432, END=CELLS+RUNNER_CELLS*8 };
static unsigned char ram[END];
static uint64_t x[32],pc=BASE,steps;
static void fail(const char *s){
    fprintf(stderr,"run: %s pc=%#" PRIx64 " step=%" PRIu64 "\n",s,pc,steps);
    for(int j=0;j<32;j++)fprintf(stderr,"x%d=%" PRIx64 "%c",j,x[j],j%4==3?'\n':' ');
    exit(1);
}
static unsigned input(const char *path,unsigned p,unsigned n){
    FILE *f=fopen(path,"rb");if(!f)fail(path);
    unsigned used=fread(ram+p,1,n,f);
    if(ferror(f)||fgetc(f)!=EOF)fail("input size");
    fclose(f);return used;
}
static inline uint64_t sx(uint64_t v,unsigned n){uint64_t m=1ull<<(n-1);return (v^m)-m;}
static unsigned chunk=~0u;
static int system_call(void){
    uint64_t p=x[11],n=x[12];
    if(x[17]==93){
#ifdef PROFILE_CELLS
        fprintf(stderr,"final_cells=%" PRIu64 " ",x[6]);
#endif
        fprintf(stderr,"steps=%" PRIu64 " exit=%" PRIu64 "\n",steps,x[10]);
        if(x[10])fail("guest rejected input");
        return 1;
    }
    if(n>chunk)n=chunk;
    if(p<SOURCE||p>=END||n>END-p)fail("syscall span");
    if(x[17]==63&&x[10]==0&&p>=SOURCE){
        x[10]=fread(ram+p,1,n,stdin);
        if(ferror(stdin))fail("read");
    }else if(x[17]==64&&x[10]==1){
        x[10]=fwrite(ram+p,1,n,stdout);
        if(ferror(stdout))fail("write");
    }else fail("unexpected ecall");
    return 0;
}
static void run(unsigned end,int seed){
    while(++steps<UINT64_C(12000000000)){
        if(pc<BASE||pc>=end||(pc&3))fail("pc");
        uint32_t u;memcpy(&u,ram+pc,4);
        unsigned d=u>>7&31,f=u>>12&7;
        uint64_t a=x[u>>15&31],b=x[u>>20&31],i=sx(u>>20,12),next=pc+4,v=0;
        switch(u&127){
        case 3:{
            uint64_t p=a+i;
            if(p>END-8||(!seed&&p<end))fail("load address or reading executable bytes");
            if(f==3&&!(p&7))memcpy(&v,ram+p,8);
            else if(f==4)v=ram[p];else fail("load");
            break;
        }
        case 35:{
            uint64_t p=a+sx((u>>25<<5)|d,12);
            if(p<SOURCE||p>END-8)fail("store address");
            if(f==3&&!(p&7))memcpy(ram+p,&b,8);
            else if(f==2&&!(p&3))memcpy(ram+p,&b,4);
            else if(f==0)ram[p]=(unsigned char)b;else fail("store");
            d=0;break;
        }
        case 19:
            if(f==0)v=a+i;
            else if(f==3)v=a<i;
            else if(f==1&&!(u>>26))v=a<<(i&63);
            else if(f==5&&!(u>>26))v=a>>(i&63);
            else fail("immediate");
            break;
        case 51:
            if(!f && u>>25==32)v=a-b;
            else if(u>>25)fail("funct7");
            else if(!f)v=a+b;
            else if(f==1)v=a<<(b&63);
            else if(f==3)v=a<b;
            else if(f==4)v=a^b;
            else if(f==5)v=a>>(b&63);
            else if(f==6)v=a|b;
            else if(f==7)v=a&b;
            else fail("register");
            break;
        case 23:v=pc+sx(u&0xfffff000,32);break;
        case 111:v=next;next=pc+sx((u>>31<<20)|(u&0xff000)|((u>>20&1)<<11)|((u>>21&1023)<<1),21);break;
        case 103:if(f)fail("jalr");v=next;next=(a+i)&~UINT64_C(1);break;
        case 99:
            if(f!=0&&f!=1&&f!=6&&f!=7)fail("branch");
            if(f==0?a==b:f==1?a!=b:f==6?a<b:a>=b)
                next=pc+sx((u>>31<<12)|((u>>7&1)<<11)|((u>>25&63)<<5)|((u>>8&15)<<1),13);
            d=0;break;
        case 115:
            if(seed&&u==0x00100073)return;
            if(seed||u!=0x00000073)fail("trap");
            if(system_call())return;
            d=0;break;
        default:fail("unsupported instruction");
        }
        if(d)x[d]=v;
        pc=next;
    }
    fail("budget");
}
#ifdef SEED
int main(int argc,char **argv){
    if(argc!=4)fail("seed-run core.bin source.pat memory");
    unsigned code=input(argv[1],BASE,WINDOW);
    unsigned src=SOURCE+input("seed/pool.bin",SOURCE,65536);
    unsigned n=input(argv[2],src,TEMP-src);
    x[2]=SOURCE;x[3]=SOURCE+2048;x[4]=CELLS;x[5]=TEMP*2;x[7]=TEMP;x[9]=LIMIT;
    x[10]=(UINT64_C(1)<<62)|((uint64_t)n<<32)|(src-x[3]);
    run(BASE+code,1);
    if(x[31]||x[9]!=LIMIT||x[7]!=TEMP||x[6]>LIMIT)fail("seed failure");
    FILE *f=fopen(argv[3],"wb");if(!f)fail(argv[3]);
    fwrite(x,8,32,f);fwrite(ram+x[3],1,src+n-x[3],f);
    fwrite(ram+CELLS,8,x[6],f);
    if(ferror(f)||fclose(f))fail("seed output");
}
#else
int main(int argc,char **argv){
    if(argc!=2)fail("usage: run program.elf < input > output");
    if(getenv("IO_CHUNK"))chunk=strtoul(getenv("IO_CHUNK"),NULL,0);
    unsigned n=input(argv[1],BASE,SOURCE-BASE);
    Elf64_Ehdr h;memcpy(&h,ram+BASE,sizeof h);
    if(n<sizeof h||memcmp(h.e_ident,ELFMAG,SELFMAG)||h.e_machine!=EM_RISCV||
       h.e_ident[EI_CLASS]!=ELFCLASS64||h.e_ident[EI_DATA]!=ELFDATA2LSB||
       h.e_type!=ET_EXEC||h.e_phentsize!=sizeof(Elf64_Phdr)||
       h.e_phoff>n||h.e_phnum*sizeof(Elf64_Phdr)>n-h.e_phoff)fail("ELF header");
    unsigned end=0;
    for(unsigned j=0;j<h.e_phnum;j++){
        Elf64_Phdr p;memcpy(&p,ram+BASE+h.e_phoff+j*sizeof p,sizeof p);
        if(p.p_type!=PT_LOAD)continue;
        if(p.p_offset>n||p.p_filesz>n-p.p_offset||p.p_vaddr>=END||
           p.p_memsz>END-p.p_vaddr||p.p_memsz<p.p_filesz||
           (p.p_filesz&&p.p_vaddr!=BASE+p.p_offset))fail("ELF load span");
        if(p.p_flags&PF_X)end=p.p_vaddr+p.p_filesz;
    }
    pc=h.e_entry;
    run(end,0);
    if(fflush(stdout))fail("output");
}
#endif
