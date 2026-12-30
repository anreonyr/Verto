// Offline RV64I interpreter for Verto guests. GCC on little-endian 64-bit Linux.
// gcc -O3 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -std=gnu11 -Wall -Wextra -o guest Guest.c
// ./guest guest.elf < input > output. Diagnostics go to stderr.
// There are no host syscall forwards. One read-only image, stdin, stdout.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <inttypes.h>
#include <limits.h>
#include <signal.h>

#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__ || UINTPTR_MAX != UINT64_MAX
#error "64-bit little-endian host required"
#endif
enum { BASE=65536, RW=33554432, STACK=33554688, HEAP=268435456,
       PAGE_BITS=20, PAGE_SIZE=1u<<PAGE_BITS, MAX_PAGES=512,
       MAX_IMAGE=8u<<20, MAX_STREAM=16u<<20 };
#define TOP (UINT64_C(1)<<33)
#ifndef BUDGET
#define BUDGET UINT64_C(5000000000)
#endif
#define BAD UINT32_MAX
#define unlikely(v) __builtin_expect(!!(v),0)
static unsigned char *page[TOP >> PAGE_BITS], zero[PAGE_SIZE];
static unsigned pages;
static _Noreturn void fail(const char *why) {
    fprintf(stderr,"guest: %s\n",why); exit(125);
}
static __attribute__((noinline)) unsigned char *new_page(uint64_t n) {
    if(n>=TOP>>PAGE_BITS || pages>=MAX_PAGES) fail("guest memory limit");
    unsigned char *p=calloc(1,PAGE_SIZE);
    if(!p) fail("memory allocation");
    ++pages; page[n]=p;
    return p;
}
static inline unsigned char *memory(uint64_t p,int write) {
    // Caller has verified the full access range. Aligned words never cross pages.
    unsigned char *m=page[p>>PAGE_BITS];
    if(unlikely(!m)) m=write ? new_page(p>>PAGE_BITS) : zero;
    return m+(p&(PAGE_SIZE-1));
}
static inline uint32_t u32(const void *m) {uint32_t v; memcpy(&v,m,4); return v;}
static inline uint64_t u64(const void *m) {uint64_t v; memcpy(&v,m,8); return v;}
static uint32_t peek(uint64_t p) {
    return p>=TOP ? 0 : u32(memory(p&~UINT64_C(3),0));
}
enum op { TRAP, ADDI, SLLI, SRLI, ADD, LUI, BEQ, BNE, BLTU, JAL, JALR,
          LD, LWU, SD, ECALL };
typedef struct { uint8_t op,d,a,b; int32_t k; } Ins;
static inline uint32_t target(uint64_t p,uint64_t end) {
    return ((p&3) || p<BASE || p>=end) ? BAD : (uint32_t)((p-BASE)>>2);
}
static Ins decode(uint32_t w,uint32_t pc,uint64_t end) {
    unsigned f=(w>>12)&7, d=(w>>7)&31;
    int32_t k=(int32_t)w>>20;
    Ins t={TRAP, d?d:32, (w>>15)&31, (w>>20)&31, k};
    switch(w&127) {
    case 19:
        if(f==0)t.op=ADDI;
        else if((unsigned)k<64)t.op=f==1?SLLI:f==5?SRLI:TRAP;
        break;
    case 51: if(!f && !(w>>25))t.op=ADD; break;
    case 55: t.op=LUI; t.k=(int32_t)(w&~4095u); break;
    case 99:
        t.op=f==0?BEQ:f==1?BNE:f==6?BLTU:TRAP;
        k=(w>>31?-4096:0) | ((w<<4)&2048) | ((w>>20)&2016) | ((w>>7)&30);
        t.k=(int32_t)target((uint64_t)pc+k,end);
        break;
    case 111:
        t.op=JAL;
        k=(w>>31?-1048576:0) | (w&1044480) | ((w>>9)&2048) | ((w>>20)&2046);
        t.k=(int32_t)target((uint64_t)pc+k,end);
        break;
    case 103: if(!f)t.op=JALR; break;
    case 3: t.op=f==3?LD:f==6?LWU:TRAP; break;
    case 35: if(f==3) {t.op=SD; t.k=((int32_t)w>>25)*32+(int32_t)d;} break;
    case 115: if(w==115)t.op=ECALL; break;
    }
    return t;
}
static unsigned probe(const unsigned char *elf,uint32_t start,uint32_t n,unsigned k) {
    for(uint32_t i=start;i<n;i++) {
        uint32_t w=u32(elf+4*i);
        if((w&0xfff0707f)==((k<<20)|0x3003)) {
            if(k==192) return i ? (u32(elf+4*(i-1))>>15)&31 : 0;
            return (w>>7)&31;
        }
    }
    return 0;
}
#ifdef INJECT_IO
/* A test-only device can interrupt or reject the next one-byte call.
 * A normal call still reaches the original byte source or sink. */
static const char *read_plan,*write_plan;
static int completion(const char **plan) {
    if(!*plan||!**plan)return 1;
    char *tail;
    long value=strtol(*plan,&tail,10);
    if(tail==*plan||(*tail&&*tail!=',')||
       (value!=1&&value!=-1&&value!=-2&&value!=-4))fail("bad I/O fault script");
    *plan=tail+(*tail==',');
    return value==-2?0:(int)value;
}
#endif
#ifdef BUFFERED
#include "Buffer.h"
#endif
#ifdef OBSERVER
#include "Observe.h"
#else
#define OBSERVE_PC() ((void)0)
#define OBSERVE_READ() ((void)0)
#define OBSERVE_WRITE() ((void)0)
#endif
int main(int argc,char **argv) {
    if(argc!=2) fail("usage: ./guest guest.elf < input > output");
    signal(SIGPIPE,SIG_IGN);
#ifdef INJECT_IO
    read_plan=getenv("VERTO_READS");
    write_plan=getenv("VERTO_WRITES");
#endif
    FILE *image=fopen(argv[1],"rb");
    if(!image) fail("open guest image");
    unsigned char *elf=malloc(MAX_IMAGE+1);
    if(!elf) fail("image allocation");
    size_t len=fread(elf,1,MAX_IMAGE+1,image);
    if(ferror(image) || fclose(image)!=0) fail("image read error");
    if(len<200 || len>MAX_IMAGE || (len&3) || u32(elf)!=0x464c457f ||
       elf[4]!=2 || elf[5]!=1 || elf[18]!=243 || elf[19]!=0) fail("invalid RV64 ELF");
    const uint64_t end=BASE+len;
    const uint32_t count=len>>2;
    unsigned head=8,tail=16;
    if(len>=296 && !memcmp(elf+272,"VR6\1",4)) {
        head=elf[277]; tail=elf[278];
        if(!((head==8&&tail==16)||(head==16&&tail==8)))fail("bad node offsets");
    }
    uint32_t i=target(u64(elf+24),end);
    if(i==BAD) fail("invalid entry");
    unsigned stack=probe(elf,i,count,176), heap=probe(elf,i,count,184), subject=probe(elf,i,count,192);
    if(!stack||!heap||!subject) fail("missing Verto probes");
    for(size_t off=0;off<len;) {
        size_t p=BASE+off, n=PAGE_SIZE-(p&(PAGE_SIZE-1));
        if(n>len-off)n=len-off;
        memcpy(memory(p,1),elf+off,n);
        off+=n;
    }
    Ins *code=malloc(count*sizeof(*code));
    if(!code) fail("code allocation");
    for(uint32_t j=0;j<count;j++) code[j]=decode(u32(elf+4*j),BASE+4*j,end);
#ifdef BUFFERED
    buffer_init();
#endif
#ifdef OBSERVER
    observer_init(elf,count,stack,heap,subject);
#endif
    free(elf);
    // Register 32 discards writes to x0. Source indices can never reach it.
    uint64_t r[33]={0},steps=0,peak=0,p,v;
    uint32_t in=0,out=0;
    r[2]=TOP-4096;
    const Ins *s;
    static void *const op[]={&&trap,&&addi,&&slli,&&srli,&&add,&&lui,&&beq,&&bne,
                             &&bltu,&&jal,&&jalr,&&ld,&&lwu,&&sd,&&ecall};
#define DISPATCH() do { if(unlikely(i>=count || ++steps>BUDGET)) goto trap; \
                         OBSERVE_PC(); \
                         s=code+i; goto *op[s->op]; } while(0)
#define NEXT() do { ++i; DISPATCH(); } while(0)
#define SET(value) do { v=(value); r[s->d]=v; \
    if(unlikely(s->d==stack && v>peak))peak=v; } while(0)
#define BRANCH(cond) do { i=(cond)?(uint32_t)s->k:i+1; DISPATCH(); } while(0)
#define ADDR() do { p=r[s->a]+s->k; if(unlikely((p&7) || p>=TOP || \
    (p<RW && (p<BASE || p>end-8)))) goto trap; } while(0)
    DISPATCH();
addi: SET(r[s->a]+s->k); NEXT();
slli: SET(r[s->a]<<s->k); NEXT();
srli: SET(r[s->a]>>s->k); NEXT();
add:  SET(r[s->a]+r[s->b]); NEXT();
lui:  SET((uint64_t)s->k); NEXT();
beq:  BRANCH(r[s->a]==r[s->b]);
bne:  BRANCH(r[s->a]!=r[s->b]);
bltu: BRANCH(r[s->a]<r[s->b]);
jal:  SET(BASE+4*i+4); i=(uint32_t)s->k; DISPATCH();
jalr: p=(r[s->a]+s->k)&~UINT64_C(1); SET(BASE+4*i+4);
      i=target(p,end); DISPATCH();
ld:   ADDR(); OBSERVE_READ(); SET(u64(memory(p,0))); NEXT();
lwu:  ADDR(); OBSERVE_READ(); SET(u32(memory(p,0))); NEXT();
sd:   p=r[s->a]+s->k;
      if(unlikely((p&7)||p<RW||p>=TOP)) goto trap;
      OBSERVE_WRITE();
      memcpy(memory(p,1),r+s->b,8); NEXT();
ecall:
#ifdef OBSERVER
    observer_syscall(r);
#endif
    if(r[17]==93) {
        unsigned status=r[10]&255;
        int marker=status ? (int)(peek(peek(peek(peek((uint32_t)r[subject]+(uint64_t)tail)+head)+head)+head)>>8)&255 : -1;
#ifdef MARKER_PATH
        if(status) {
            uint32_t a=r[subject],b=peek(a+tail),c=peek(b+head),d=peek(c+head),e=peek(d+head);
            fprintf(stderr,"[%u,%u,%u,%u,%u]\n",a,b,c,d,e);
        }
#endif
#ifdef BUFFERED
        out=buffer_finish();
#endif
#ifdef OBSERVER
        observer_finish(r,steps,out,status);
#endif
        if(fflush(stdout)!=0 || ferror(stdout)) fail("stdout flush error");
        fprintf(stderr,"{\"status\":%u,\"marker\":%d,\"steps\":%"PRIu64",\"heap\":%"PRId64
                ",\"stack\":%"PRId64",\"size\":%u}\n",status,marker,steps,
                (int64_t)(r[heap]-HEAP),(int64_t)(peak-STACK),out);
        return (int)status;
    }
#ifdef BUFFERED
    fail("memory service attempted an I/O syscall");
#endif
    p=r[11];
    if(p<RW || p>=TOP || r[12]!=1) goto trap;
#ifdef INJECT_IO
    if((r[17]==63&&r[10]==0)||(r[17]==64&&r[10]==1)){
        int answer=completion(r[17]==63?&read_plan:&write_plan);
        if(answer!=1){r[10]=(uint64_t)answer; NEXT();}
    }
#endif
    if(r[17]==63 && r[10]==0) {
        int c=fgetc(stdin);
        if(c==EOF) {if(ferror(stdin)) fail("stdin read error"); r[10]=0; NEXT();}
        if(in>=MAX_STREAM) fail("input limit");
        ++in; *memory(p,1)=(unsigned char)c;
    } else if(r[17]==64 && r[10]==1) {
        if(out>=MAX_STREAM) fail("output limit");
        if(fputc(*memory(p,0),stdout)==EOF) fail("stdout write error");
        ++out;
    } else goto trap;
    r[10]=1; NEXT();
trap:
    fprintf(stderr,"guest: guest trap, steps=%"PRIu64" pc=%"PRIu64" op=%u\n",
            steps,BASE+4*(uint64_t)i,i<count?code[i].op:TRAP);
    return 125;
}
