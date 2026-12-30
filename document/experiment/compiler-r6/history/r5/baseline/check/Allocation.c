// RV64I interpreter with a heap-lifetime observer. GCC on little-endian 64-bit Linux.
// Build and run through Allocation.py to locate the current kernel events.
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
#define BUDGET UINT64_C(5000000000)
#define BAD UINT32_MAX
#define unlikely(v) __builtin_expect(!!(v),0)
static unsigned char *page[TOP >> PAGE_BITS], zero[PAGE_SIZE];
static unsigned pages;
static _Noreturn void fail(const char *why) {
    fprintf(stderr,"observe: %s\n",why); exit(125);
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
#include <Sites.h>
enum { INPUT, RESERVE, PAIR, BACK, DELAY, KINDS };
static const char *kind_names[]={"input","reserve","pair","pairBack","delay"};
#define METRICS(X) \
    X(slots) X(atPeak) X(neverReadAtPeak) X(doneAtPeak) X(acrossPeak) X(unstartedAtPeak) X(pendingAtPeak) X(printedAtPeak) X(printed) X(fresh) X(reused) X(freed) X(liveAtExit) X(freedFirstScan) X(survivedScan) X(survivedTwo) \
    X(read0) X(read1) X(readMany) X(read0Copy0) X(read0CopyOnly) X(reads) X(tags) X(heads) X(tails) \
    X(tagOnly) X(headOnly) X(tailOnly) X(bothChildren) X(headOnce) X(tailOnce) X(oneEach) \
    X(copies) X(copyReads) X(forces) X(forcedOnce) X(forcedMany) X(published) X(republished) X(postReads) \
    X(firstLag) X(lastLag) X(readSpan) X(afterLast) X(age) X(ageFreed) X(ageAtExit) \
    X(usedBeforeScan) X(usedWithin32) X(usedWithin256) X(usedWithin4096) X(lastBeforeScan)
typedef struct {
#define FIELD(k) uint64_t k;
    METRICS(FIELD)
#undef FIELD
} Metrics;
typedef struct { uint32_t pc,kind; uint64_t active; Metrics m; } Site;
typedef struct {
    uint64_t born,first,last,lastUse;
    Site *site;
    uint32_t reads[3],copies,forces,publish,post,scans,lastScan,firstScan;
    uint32_t firstPC,lastPC,printed;
} Slot;
static Slot *records[TOP>>PAGE_BITS];
static Site **origins;
static size_t origin_cap;
static uint64_t live,maximum,claimed,returned,claimsAgain,snapshot,peakAt;
static uint32_t scans,origin;
static uint64_t take;
static FILE *trace;
static inline Slot *record(uint64_t p) {
    if(unlikely(p<HEAP||p>=TOP))fail("slot address");
    unsigned i=p>>PAGE_BITS;
    if(unlikely(!records[i])) {
        records[i]=calloc(PAGE_SIZE/32,sizeof(Slot));
        if(!records[i])fail("record memory");
    }
    return &records[i][(p&(PAGE_SIZE-1))/32];
}
static void acquire(uint64_t p,uint64_t n,uint32_t pc,uint32_t kind) {
    if((p&31)||kind>=KINDS||(pc&3)||pc/4>=origin_cap||(!pc&&kind!=INPUT))fail("bad claim");
    Slot *s=record(p);
    if(s->site)fail("duplicate claim");
    if(take && take!=p)fail("wrong free list position");
    Site **bucket=origins+pc/4;
    if(!*bucket) {
        *bucket=calloc(1,sizeof(Site));
        if(!*bucket)fail("site memory");
        (*bucket)->pc=pc;(*bucket)->kind=kind;
    }
    if((*bucket)->kind!=kind)fail("ambiguous origin");
    if(take){
        if(!s->born)fail("new slot taken from free list");
        ++(*bucket)->m.reused;take=0;
    } else {
        if(s->born)fail("old slot marked fresh");
        ++(*bucket)->m.fresh;
    }
    *s=(Slot){.born=n,.site=*bucket,.scans=scans};
    ++claimed;
    ++s->site->active;
    if(++live>maximum){maximum=live;peakAt=n;}
}
// Occupancy can only decrease during a scan. Freeze the first global
// maximum just before the scan that follows it, or at exit.
static void snapshotPeak(void) {
    if(maximum==snapshot)return;
    if(live!=maximum)fail("missed peak");
    uint64_t total=0;
    for(size_t j=0;j<origin_cap;j++)if(origins[j]){
        Site *s=origins[j];s->m.atPeak=s->active;total+=s->active;
        // Claims released before this new maximum do not belong to its
        // cohort. The first following release can only occur after Scan.
        s->m.neverReadAtPeak=s->m.doneAtPeak=s->m.acrossPeak=0;
        s->m.unstartedAtPeak=s->m.pendingAtPeak=s->m.printedAtPeak=0;
    }
    if(total!=maximum)fail("peak mismatch");
    snapshot=maximum;
}
static inline void inspect(uint32_t pc,uint64_t p,uint64_t n) {
    unsigned mode=pc>=SITE_END?1:loads[pc/4];
    if(unlikely(!mode||(p&31)==24))return;
    // Returning to a root whose tail has completed only recovers the link.
    if(unlikely(pc==SITE_POP && (u64(memory(p,0))>>63)))return;
    Slot *s=record(p);
    if(unlikely(!s->site))fail("read unallocated slot");
    if(pc==SITE_PRINT && s->printed++)fail("same output pair printed twice");
    s->lastUse=n;
    if(mode==2){++s->copies;return;}
    if(!s->first){s->first=n;s->firstScan=scans;s->firstPC=pc+BASE;}
    s->last=n;s->lastScan=scans;s->lastPC=pc+BASE;
    ++s->reads[(p&31)>>3];
    if(s->publish)++s->post;
}
static void finish(uint64_t p,uint64_t n,int released) {
    Slot *s=record(p);
    if(!s->site||!live)fail("release of inactive slot");
    Metrics *m=&s->site->m;
    uint32_t t=s->reads[0],h=s->reads[1],r=s->reads[2];
    uint64_t times=t+(uint64_t)h+r;
    unsigned crossed=scans-s->scans;
    if(!s->site->active)fail("origin underflow");
    --s->site->active;
    ++m->slots; m->printed+=s->printed;
    if(s->born<=peakAt) {
        if(!s->first)++m->neverReadAtPeak;
        else if(s->last<=peakAt)++m->doneAtPeak;
        else if(s->first>peakAt)++m->unstartedAtPeak;
        else ++m->acrossPeak;
        m->pendingAtPeak+=s->lastUse>peakAt;
        m->printedAtPeak+=s->printed;
    }
    if(released){
        ++m->freed;++returned;--live;
        m->freedFirstScan+=(crossed==1);
        m->ageFreed+=n-s->born;
    } else {
        ++m->liveAtExit;
        m->ageAtExit+=n-s->born;
    }
    m->age+=n-s->born;
    m->survivedScan+=crossed>(unsigned)released;
    m->survivedTwo+=crossed>(unsigned)released+1;
    m->reads+=times;m->tags+=t;m->heads+=h;m->tails+=r;
    m->read0+=!times;m->read1+=times==1;m->readMany+=times>1;
    m->read0Copy0+=!times&&!s->copies;m->read0CopyOnly+=!times&&s->copies;
    m->tagOnly+=t&&!h&&!r;m->headOnly+=h&&!r;m->tailOnly+=!h&&r;m->bothChildren+=h&&r;
    m->headOnce+=h==1;m->tailOnce+=r==1;m->oneEach+=h==1&&r==1;
    if(s->copies%3)fail("partial copy");
    m->copies+=s->copies/3;m->copyReads+=s->copies;
    m->forces+=s->forces;m->forcedOnce+=s->forces==1;m->forcedMany+=s->forces>1;
    m->published+=!!s->publish;m->republished+=s->publish>1;m->postReads+=s->post;
    if(times) {
        m->firstLag+=s->first-s->born;m->lastLag+=s->last-s->born;m->readSpan+=s->last-s->first;
        m->afterLast+=n-s->last;
        m->usedBeforeScan+=s->firstScan==s->scans;m->lastBeforeScan+=s->lastScan==s->scans;
        m->usedWithin32+=s->first-s->born<=32;m->usedWithin256+=s->first-s->born<=256;
        m->usedWithin4096+=s->first-s->born<=4096;
    }
    if(trace)fprintf(trace,"%"PRIu64"\t%"PRIu64"\t%u\t%s\t%"PRIu64"\t%u\t%"PRIu64"\t%u\t%"PRIu64"\t%d\t%u\t%u\t%u\t%u\t%u\t%u\n",
        s->born,p,s->site->pc,kind_names[s->site->kind],s->first,s->firstPC,s->last,s->lastPC,n,released,crossed,t,h,r,s->copies/3,s->forces);
    s->site=NULL;
}
static inline void storeEvent(uint32_t pc,uint64_t p,uint64_t n,const uint64_t *r) {
    if(pc==SITE_INPUT)acquire(p,n,0,INPUT);
    else if(pc==SITE_CLAIM){
        uint32_t k=r[SITE_CALLER]-BASE-4;
        uint32_t kind=k==SITE_RESERVE?RESERVE:k==SITE_MAKE?PAIR:k==SITE_BACK?BACK:k==SITE_DELAY?DELAY:KINDS;
        acquire(p-24,n,origin,kind);
    } else if(pc==SITE_SCAN){snapshotPeak();++scans;}
    else if(pc==SITE_RELEASE_NEW||pc==SITE_RELEASE_FREE)finish(p,n,1);
    else if(pc==SITE_PUBLISH||pc==SITE_SHARE) {
        Slot *s=record(p);
        if(!s->site)fail("publish on inactive slot");
        if(s->site->kind==DELAY)++s->publish;
    }
}
static void report(uint64_t n,uint64_t frontier,uint64_t stack,uint32_t out) {
    snapshotPeak();
    uint64_t remain=0;
    for(uint64_t p=HEAP;p<frontier;p+=32)if(record(p)->site) {
        finish(p,n,0);++remain;
    }
    if(claimed!=returned+live||remain!=live||take||HEAP+32*(claimed-claimsAgain)!=frontier)fail("heap balance");
    if(trace&&(fflush(trace)||fclose(trace)))fail("trace write");
    fprintf(stderr,"{\"steps\":%"PRIu64",\"allocated\":%"PRIu64",\"peak\":%"PRIu64",\"heap\":%"PRIu64",\"stack\":%"PRIu64",\"size\":%u,\"collections\":%u,\"peakAt\":%"PRIu64",\"sites\":[",
            n,32*claimed,32*maximum,frontier-HEAP,stack,out,scans,peakAt);
    int first=1;
    uint64_t printed=0;
    for(size_t j=0;j<origin_cap;j++)if(origins[j]){
        Site *s=origins[j];Metrics m=s->m;
        printed+=m.printed;
        if(m.printedAtPeak>m.printed || m.printedAtPeak>m.atPeak ||
           m.atPeak!=m.neverReadAtPeak+m.doneAtPeak+m.acrossPeak+m.unstartedAtPeak ||
           m.pendingAtPeak>m.atPeak || m.pendingAtPeak<m.unstartedAtPeak+m.acrossPeak ||
           s->active || m.atPeak>m.slots || m.slots!=m.read0+m.read1+m.readMany||m.slots!=m.freed+m.liveAtExit||
           m.slots!=m.fresh+m.reused||m.reads!=m.tags+m.heads+m.tails||
           m.slots!=m.read0+m.tagOnly+m.headOnly+m.tailOnly+m.bothChildren)fail("event totals");
        fprintf(stderr,"%s{\"pc\":%u,\"kind\":\"%s\"",first?"":",",s->pc,kind_names[s->kind]);
        first=0;
#define PRINT(k) fprintf(stderr,",\"" #k "\":%"PRIu64,m.k);
        METRICS(PRINT)
#undef PRINT
        fputc('}',stderr);
    }
    if(printed!=out)fail("output count");
    fprintf(stderr,"]}\n");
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
int main(int argc,char **argv) {
    if(argc!=2&&argc!=3)fail("usage: ./observe guest [trace.tsv] < input > output");
    if(argc==3){
        trace=fopen(argv[2],"wx");
        if(!trace)fail("trace creation");
        fputs("birth\taddress\tpc\tkind\tfirst\tfirstPC\tlast\tlastPC\tend\treleased\tscans\ttags\theads\ttails\tcopies\tforces\n",trace);
    }
    signal(SIGPIPE,SIG_IGN);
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
    origin_cap=BASE/4+count;
    origins=calloc(origin_cap,sizeof(Site*));
    if(!origins)fail("origin allocation");
    Ins *code=malloc(count*sizeof(*code));
    if(!code) fail("code allocation");
    for(uint32_t j=0;j<count;j++) code[j]=decode(u32(elf+4*j),BASE+4*j,end);
    free(elf);
    // Register 32 discards writes to x0. Source indices can never reach it.
    uint64_t r[33]={0},steps=0,peak=0,p,v;
    uint32_t in=0,out=0;
    r[2]=TOP-4096;
    const Ins *s;
    static void *const op[]={&&trap,&&addi,&&slli,&&srli,&&add,&&lui,&&beq,&&bne,
                             &&bltu,&&jal,&&jalr,&&ld,&&lwu,&&sd,&&ecall};
#define DISPATCH() do { if(unlikely(i>=count || ++steps>BUDGET)) goto trap; \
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
jalr: if(i*4>=SITE_END)origin=BASE+i*4;
      p=(r[s->a]+s->k)&~UINT64_C(1); SET(BASE+4*i+4);
      i=target(p,end); DISPATCH();
ld:   ADDR();
      if(p>=HEAP){
          if(i*4==SITE_TAKE){if(take||record(p)->site)fail("invalid take");take=p;++claimsAgain;}
          else if(i*4==SITE_OPEN){
              Slot *slot=record(p);
              if(!slot->site||slot->site->kind!=DELAY)fail("invalid delay opening");
              slot->lastUse=steps; ++slot->forces;
          }else inspect(i*4,p,steps);
      }
      SET(u64(memory(p,0))); NEXT();
lwu:  ADDR(); if(p>=HEAP)inspect(i*4,p,steps); SET(u32(memory(p,0))); NEXT();
sd:   p=r[s->a]+s->k;
      if(unlikely((p&7)||p<RW||p>=TOP)) goto trap;
      if(i*4<SITE_END)storeEvent(i*4,p,steps,r);
      memcpy(memory(p,1),r+s->b,8); NEXT();
ecall:
    if(r[17]==93) {
        unsigned status=r[10]&255;
        int marker=status ? (int)(peek(peek(peek(peek((uint32_t)r[subject]+UINT64_C(16))+UINT64_C(8))+UINT64_C(8))+UINT64_C(8))>>8)&255 : -1;
        if(fflush(stdout)!=0 || ferror(stdout)) fail("stdout flush error");
        if(!status){report(steps,r[heap],peak-STACK,out);return 0;}
        fprintf(stderr,"{\"status\":%u,\"marker\":%d,\"steps\":%"PRIu64",\"heap\":%"PRId64
                ",\"stack\":%"PRId64",\"size\":%u}\n",status,marker,steps,
                (int64_t)(r[heap]-HEAP),(int64_t)(peak-STACK),out);
        return (int)status;
    }
    p=r[11];
    if(p<RW || p>=TOP || r[12]!=1) goto trap;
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
    fprintf(stderr,"observe: guest trap, steps=%"PRIu64" pc=%"PRIu64" op=%u\n",
            steps,BASE+4*(uint64_t)i,i<count?code[i].op:TRAP);
    return 125;
}
