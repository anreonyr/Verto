/* Optional observation of a Verto stream image. Nothing here writes guest RAM,
 * chooses a branch, affects registers or advances a guest instruction.
 * The root check walks the pre-collection graph independently of MarkLink.
 * All offsets below are offsets of the read-only trace directory, never
 * instruction addresses. Reject an unknown directory or a mismatched PC. */
enum Event {
    NONE, CLAIM, FROM_FREE, FROM_FRONTIER, READY, SCAN, TRACE_OBJECT, SWEEP,
    RELEASE, LIVING, EXHAUSTED, GROW, PAIR, REVERSED_PAIR, SUSPEND,
    FORCE, PUBLISH_PAIR, PUBLISH_VALUE, RESTORE, INSPECT, COMPARE, NESTED,
    WALK, RETURN_VALUE, INPUT_NEXT, VALIDATE, READ_BYTES, READ_RESULT,
    WRITE_BYTES, WRITE_RESULT, DONE, FAILURE, RUNTIME, NEXT_SWEEP, PUSH_ROOT,
    RETURN_PAIR, INPUT_END, EVENT_END
};
enum Role {
    LIST, SLOT, CANDIDATE, FRONTIER, LIMIT, CLAIM_LINK, ARENA, STACK_TOP,
    VALUE, FIRST, DEST, SUBJECT, CURSOR, OFFER, DELIVERED, CONTINUATION, LOCAL
};
enum { FREE_SLOT, PRIVATE_SLOT, SETTLED, FORCING, INSTALLING, PUBLISHED };
static const char *names[EVENT_END]={
    "none","ClaimSlot","FromFree","FromFrontier","SlotReady","Scan","TraceObject",
    "Sweep","Release","LivingSlot","AllocationFailure","GrowRegion","ConstructPair",
    "PairWithTail","NewSuspension","OpenDelay","PublishPair","PublishValue",
    "RestoreDelay","InspectValue","CompareValues","CompareNodes","WalkTree",
    "ReturnValue","InputNext","ValidateOutput","ReadBytes","ReadReply","WriteBytes",
    "WriteReply","Done","ServiceFailure","RuntimeEntry","AdvanceSweep","PushRoot",
    "ReturnPair","InputEnd"
};
typedef struct {
    uint64_t generation, link, seen;
    uint32_t reachable, published;
    uint8_t state, fields;
} Lifetime;
enum { PER_PAGE=PAGE_SIZE/32 };
static Lifetime *slots[TOP>>PAGE_BITS];
static uint64_t events[EVENT_END],*pc_count,*pending;
static uint32_t pc_index[EVENT_END], code_count;
static uint8_t *event_id,role[LOCAL+1],head_field,tail_field;
static uint64_t nil_tag,pair_tag,atom_tag,delay_tag;
static uint64_t claims,fresh,recycled,returned,held,high_water,next_free,stack_top;
static uint64_t due,following,trace_loads,trace_stores,collection_live,stack_pc,stack_step;
static uint64_t roots_checked,marked_total,live_count,dead_count,peak_step;
static uint64_t reads,writes,exits,completed,across,seen_after,child_writes;
static uint64_t direct_pairs,suspensions,generated_input,alloc_pairs;
static size_t depth;
static unsigned epoch,collecting;
static FILE *audit,*services,*trace;
static uint64_t trace_limit,trace_start;
static int trace_reuse;
#define R(key) (r[role[key]])
#define ENSURE(c,msg) do { if(unlikely(!(c)))fail(msg); } while(0)

static FILE *output_file(const char *variable) {
    const char *path=getenv(variable);
    if(!path||!*path)return NULL;
    FILE *f=fopen(path,"wb");
    if(!f)fail("observer output");
    return f;
}
static inline uint64_t sample(uint64_t p) {
    ENSURE(!(p&7)&&p<TOP,"observer address");
    return u64(memory(p,0));
}
static inline Lifetime *lifetime(uint64_t slot) {
    ENSURE(slot>=HEAP&&slot<TOP&&!(slot&31),"invalid slot");
    unsigned k=(unsigned)(slot>>PAGE_BITS);
    if(unlikely(!slots[k])) {
        slots[k]=calloc(PER_PAGE,sizeof(Lifetime));
        if(!slots[k])fail("lifetime memory");
    }
    return &slots[k][(slot>>5)&(PER_PAGE-1)];
}
static void observer_init(const unsigned char *elf,uint32_t n,unsigned stk,unsigned heap_reg,unsigned subject) {
    ENSURE(n>146 && !memcmp(elf+272,"VR6\1",4) && elf[276]==32 && elf[279]==24,
           "missing observation directory");
    code_count=n;
    pc_count=calloc(n,sizeof(*pc_count));
    event_id=calloc(n,1);
    if(!pc_count||!event_id)fail("observer PC memory");
    head_field=elf[277]; tail_field=elf[278];
    for(unsigned j=0;j<LOCAL;j++){
        role[j]=elf[280+j];
        ENSURE(role[j] && role[j]<32,"invalid role");
    }
    ENSURE(role[SUBJECT]==subject && role[STACK_TOP]==stk && role[FRONTIER]==heap_reg,
           "entry probes disagree with the directory");
    for(unsigned j=1;j<EVENT_END;j++) {
        uint64_t pc=u64(elf+296+8*(j-1));
        ENSURE(pc>=u64(elf+24)&&!(pc&3)&&pc<BASE+4*n,"invalid observed address");
        pc_index[j]=(uint32_t)((pc-BASE)/4);
        ENSURE(!event_id[pc_index[j]],"aliased observer labels");
        event_id[pc_index[j]]=(uint8_t)j;
    }
    // InputEnd restores the Nil local. Decode this transfer independently.
    uint32_t local=u32(elf+4*pc_index[INPUT_END]);
    ENSURE((local&127)==19||(local&127)==51,"missing local restoration");
    role[LOCAL]=(local>>7)&31;
    ENSURE(role[LOCAL]&&role[LOCAL]!=role[SUBJECT],"local overlaps subject");
    nil_tag=u64(elf+240); pair_tag=u64(elf+248);
    atom_tag=u64(elf+256); delay_tag=u64(elf+264);
    ENSURE(nil_tag==BASE+240&&pair_tag==BASE+248&&atom_tag==BASE+256&&delay_tag==BASE+264,
           "unknown tag layout");
    audit=output_file("VERTO_AUDIT");
    services=output_file("VERTO_SERVICES");
    trace=output_file("VERTO_TRACE");
    const char *limit=getenv("VERTO_TRACE_LIMIT");
    trace_limit=limit?strtoull(limit,NULL,10):250000;
    trace_reuse=getenv("VERTO_FIRST_REUSE")!=NULL;
    trace_start=trace_reuse?0:1;
    if(audit)fprintf(audit,"step,event,slot,generation,collection,kind,head,tail\n");
    if(services)fprintf(services,"step,event,cursor,offered,result\n");
}
static void visit(const char *which,uint64_t steps,uint64_t p,const Lifetime *t) {
    if(!audit)return;
    fprintf(audit,"%"PRIu64",%s,%"PRIu64",%"PRIu64",%u,%"PRIu64",%"PRIu64",%"PRIu64"\n",
        steps,which,p,t->generation,epoch,sample(p)&UINT32_MAX,sample(p+head_field),sample(p+tail_field));
}

/* Enumerate each reachable generation once. The mutator has no interior
 * heap pointers. Stack cells can also contain Nil, frame and code pointers. */
static void enqueue(uint64_t p) {
    if(p<HEAP)return;
    Lifetime *t=lifetime(p);
    ENSURE(t->state!=FREE_SLOT && t->state!=PRIVATE_SLOT,"root is unclaimed or unpublished");
    if(t->reachable==epoch)return;
    t->reachable=epoch;
    ENSURE(depth<held,"unexpectedly large root set");
    pending[depth++]=p;
    ++roots_checked;
}
static void trace_graph(const uint64_t *r) {
    ENSURE(!collecting&&!due&&!next_free&&!R(LIST)&&R(ARENA)==HEAP&&
           R(FRONTIER)==R(LIMIT)&&fresh==held,"collection started too early");
    ++epoch;
    collecting=1;
    collection_live=held;
    live_count=dead_count=0;
    pending=realloc(pending,(held+1)*sizeof(*pending));
    if(!pending)fail("observer worklist");
    enqueue(R(SUBJECT)); enqueue(R(VALUE)); enqueue(R(FIRST)); enqueue(R(LOCAL));
    ENSURE(R(STACK_TOP)>=STACK&&R(STACK_TOP)<HEAP&&!(R(STACK_TOP)&7),"bad root stack");
    for(uint64_t p=STACK;p<R(STACK_TOP);p+=8)enqueue(sample(p));
    while(depth) {
        uint64_t p=pending[--depth];
        uint64_t tag=sample(p)&UINT32_MAX;
        ENSURE(sample(p+24)==0,"dirty tracing word at entry");
        if(tag==pair_tag) {
            enqueue(sample(p+head_field)); enqueue(sample(p+tail_field));
        } else if(tag==delay_tag)enqueue(sample(p+head_field));
        else ENSURE(tag==atom_tag||tag==nil_tag,"invalid live kind");
    }
}
static void end_collection(void) {
    if(!collecting)return;
    ENSURE(live_count+dead_count==collection_live && live_count==held &&
           marked_total==roots_checked,"sweep disagrees with independent root walk");
    collecting=0;
}

static void location(unsigned event,const uint64_t *r,uint64_t steps) {
    uint64_t p;
    Lifetime *t;
    ++events[event];
    switch(event) {
    case SCAN:
        trace_graph(r);
        return;
    case LIVING:
        p=R(CANDIDATE); t=lifetime(p);
        ENSURE(collecting&&t->reachable==epoch&&sample(p+24)!=0,"kept an unreachable object");
        ++live_count; ++marked_total;
        return;
    case RELEASE:
        p=R(CANDIDATE); t=lifetime(p);
        ENSURE(collecting&&held&&t->state!=FREE_SLOT&&t->state!=FORCING&&
               t->state!=INSTALLING&&t->reachable!=epoch&&sample(p+24)==0&&
               R(LIST)==next_free,"freed a live or unowned slot");
        visit("release",steps,p,t);
        t->state=FREE_SLOT;
        t->link=next_free;
        next_free=p;
        --held; ++returned; ++dead_count;
        return;
    case EXHAUSTED: case GROW:
        end_collection();
        return;
    case FROM_FREE:
        if(trace_reuse&&!trace_start)trace_start=steps;
        end_collection();
        p=R(LIST); t=lifetime(p);
        ENSURE(!due&&next_free==p&&t->state==FREE_SLOT&&t->link==sample(p),"damaged free list");
        due=p; following=t->link;
        visit("take",steps,p,t);
        ++recycled;
        return;
    case FROM_FRONTIER:
        end_collection();
        ENSURE(!due&&!R(LIST)&&!next_free&&R(FRONTIER)==HEAP+fresh*32&&
               R(FRONTIER)<R(LIMIT),"frontier overlaps a slot");
        due=R(FRONTIER);
        following=0;
        ++fresh;
        return;
    case READY:
        p=R(SLOT); t=lifetime(p);
        ENSURE(p==due&&t->state==FREE_SLOT&&R(LIST)==following&&R(FRONTIER)==HEAP+fresh*32,
               "duplicate or reordered claim");
        next_free=following; due=0;
        *t=(Lifetime){.generation=++claims,.state=PRIVATE_SLOT};
        if(++held>high_water){high_water=held;peak_step=steps;}
        visit("claim",steps,p,t);
        return;
    case FORCE:
        p=R(VALUE);t=lifetime(p);
        ENSURE(t->state==SETTLED&&(sample(p)&UINT32_MAX)==delay_tag,"duplicate force");
        t->state=FORCING;
        visit("force",steps,p,t);
        return;
    case PUBLISH_PAIR: case PUBLISH_VALUE:
        p=R(DEST);t=lifetime(p);
        ENSURE(t->state==FORCING,"publish without pending reader");
        t->state=INSTALLING;
        t->fields=0;
        visit("install",steps,p,t);
        return;
    case RESTORE:
        p=R(DEST);t=lifetime(p);
        ENSURE(t->state==PUBLISHED&&sample(R(STACK_TOP)-8)==p,"return changed delay destination");
        visit("restore",steps,p,t);
        return;
    case READ_BYTES: case WRITE_BYTES: case READ_RESULT: case WRITE_RESULT:
        if(services)fprintf(services,"%"PRIu64",%s,%"PRIu64",%"PRIu64",%"PRId64"\n",
            steps,names[event],R(CURSOR),R(OFFER),(int64_t)R(DELIVERED));
        return;
    default:return;
    }
}
static inline void load_slot(uint64_t p,uint64_t steps) {
    uint64_t start=p&~UINT64_C(31);
    Lifetime *t=lifetime(start);
    ++trace_loads;
    if(t->state==FREE_SLOT){
        ENSURE(p==due,"read from freed or unclaimed slot");
        return;
    }
    ENSURE(t->state!=PRIVATE_SLOT,"observed incomplete node");
    if(!collecting && p==start && t->state==PUBLISHED) {
        ++seen_after;
        if(t->published<epoch && !t->seen) {
            t->seen=steps;
            ++across;
            visit("reobserve",steps,p,t);
        }
    }
}
static inline void store_slot(uint64_t p,uint64_t value,uint64_t steps) {
    uint64_t start=p&~UINT64_C(31);
    Lifetime *t=lifetime(start);
    unsigned field=(unsigned)(p-start);
    ++trace_stores;
    if(collecting) {
        if(t->state==FREE_SLOT)ENSURE(!field&&value==t->link,"wrong successor");
        else ENSURE(field==24,"collector changed live contents");
        return;
    }
    ENSURE(t->state!=FREE_SLOT,"write after release");
    if(field==24){
        ENSURE(t->state==PRIVATE_SLOT&&!value,"mutator wrote collector link");
        return;
    }
    if(field) {
        if(field==head_field)t->fields|=1;
        if(field==tail_field)t->fields|=2;
        ++child_writes;
        return;
    }
    unsigned kind=(unsigned)value;
    if(t->state!=INSTALLING&&t->state!=PRIVATE_SLOT) {
        ENSURE((sample(p)&UINT32_MAX)==pair_tag&&kind==pair_tag,"unowned publication");
        return;
    }
    ENSURE(kind==pair_tag||kind==atom_tag||kind==nil_tag||kind==delay_tag,"bad tag");
    unsigned needed=kind==nil_tag?0:kind==atom_tag?1:3;
    ENSURE((t->fields&needed)==needed,"tag visible before payload");
    if(t->state==PRIVATE_SLOT) {
        ENSURE(kind==pair_tag||kind==delay_tag,"constructor outside pair or delay");
        t->state=SETTLED;
        if(kind==delay_tag)++suspensions;
        else ++alloc_pairs;
    } else {
        ENSURE(kind!=delay_tag,"published another suspension");
        // Neither the captured input nor the code pointer belongs to a
        // completed Nil. An Atom retains only its interned identity.
        if(kind==nil_tag || kind==atom_tag)
            ENSURE(!sample(start+tail_field) && (kind==atom_tag || !sample(start+head_field)),
                   "stale delay payload");
        t->state=PUBLISHED;
        t->published=epoch;
        ++completed;
        if(kind==pair_tag)++direct_pairs;
    }
    if(audit)fprintf(audit,"%"PRIu64",%s,%"PRIu64",%"PRIu64",%u,%u,%"PRIu64",%"PRIu64"\n",
       steps,t->state==PUBLISHED?"published":"construct",p,t->generation,epoch,kind,
       sample(p+head_field),sample(p+tail_field));
}
static void observer_syscall(const uint64_t *r) {
    switch(r[17]) {
        case 63:++reads; break;
        case 64:++writes; break;
        case 93:++exits; break;
        default:fail("unknown syscall");
    }
}
static void write_trace(uint64_t steps,uint64_t pc,const uint64_t *r) {
    if(!trace_start||steps-trace_start>=trace_limit)return;
    if(fwrite(&steps,8,1,trace)!=1 || fwrite(&pc,8,1,trace)!=1 || fwrite(r,8,32,trace)!=32)
        fail("instruction trace write");
}
static void close_output(FILE *f) {if(f&&fclose(f)!=0)fail("observer output error");}

static void observer_finish(const uint64_t *r,uint64_t steps,unsigned size,unsigned status) {
    FILE *log=output_file("VERTO_REPORT");
    FILE *pcs=output_file("VERTO_PCS");
    uint64_t dispatches=0;
    for(unsigned i=0;i<code_count;i++)dispatches+=pc_count[i];
    ENSURE(dispatches==steps,"missing PC counter");
    ENSURE(stack_top>=STACK&&stack_top<0x3000000,"stack grew into atom table");
    ENSURE(!collecting&&!due&&claims==fresh+recycled&&claims==returned+held&&
           fresh*32==R(FRONTIER)-HEAP&&next_free==R(LIST),"allocation balance");
    ENSURE(claims==suspensions+alloc_pairs && completed==events[PUBLISH_VALUE]+events[PUBLISH_PAIR],
           "incomplete final publication");
    ENSURE(status||completed==events[FORCE],"pending readers on success");
    ENSURE(status||events[DONE]==1,"success did not come from Done");
    ENSURE(exits==1,"bad exit accounting");
    if(pcs)ENSURE(fwrite(pc_count,8,code_count,pcs)==code_count,"PC output");
    generated_input=events[INPUT_NEXT];
    if(log) {
#define METRIC(name,x) fprintf(log,"\"" name "\":%"PRIu64",",(uint64_t)(x))
        fprintf(log,"{");
        METRIC("trace_start",trace_start);METRIC("steps",steps);METRIC("size",size);METRIC("status",status);
        METRIC("stack",stack_top-STACK);
        METRIC("stack_at_pc",stack_pc);METRIC("stack_at_step",stack_step);
        METRIC("allocated",claims*32);METRIC("peak",high_water*32);
        METRIC("heap",fresh*32);METRIC("peak_step",peak_step);
        METRIC("claims",claims);METRIC("fresh",fresh);METRIC("reused",recycled);
        METRIC("released",returned);METRIC("live",held);METRIC("input_nodes",generated_input);
        METRIC("collections",epoch);METRIC("survivors",marked_total);
        METRIC("reachable_independent",roots_checked);METRIC("pair_nodes",alloc_pairs);
        METRIC("delays",suspensions);METRIC("published",completed);METRIC("pair_results",direct_pairs);
        METRIC("reads_after_publish",seen_after);METRIC("generations_read_after_gc",across);
        METRIC("heap_loads",trace_loads);METRIC("heap_stores",trace_stores);
        METRIC("payload_stores",child_writes);
        METRIC("read_calls",reads);METRIC("write_calls",writes);METRIC("exit_calls",exits);
        fprintf(log,"\"events\":{");
        for(unsigned j=1;j<EVENT_END;j++)
            fprintf(log,"%s\"%s\":{\"pc\":%u,\"visits\":%"PRIu64"}",
                j==1?"":",",names[j],BASE+4*pc_index[j],events[j]);
        fprintf(log,"}}\n");
#undef METRIC
    }
    close_output(log);close_output(pcs);close_output(audit);close_output(services);close_output(trace);
}
#define OBSERVE_PC() do { ++pc_count[i]; if(unlikely(R(STACK_TOP)>stack_top)){ \
    stack_top=R(STACK_TOP);stack_pc=BASE+4*i;stack_step=steps;} \
    if(unlikely(event_id[i]))location(event_id[i],r,steps); \
    if(unlikely(trace!=NULL))write_trace(steps,BASE+4*i,r); } while(0)
#define OBSERVE_READ() do { if(unlikely(p>=HEAP)) load_slot(p,steps); } while(0)
#define OBSERVE_WRITE() do { if(unlikely(p>=HEAP)) store_slot(p,r[s->b],steps); } while(0)
