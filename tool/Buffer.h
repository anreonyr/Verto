/* Fixture for the memory-only byte service. Supply storage and script
 * words before guest entry, collect committed output after exit.
 * No knowledge of Verto rules, candidate order or service control flow. */
enum {
    WINDOW=0x4000000, READ_SCRIPT=WINDOW+256, WRITE_SCRIPT=WINDOW+4352,
    IN_WORDS=0x4010000, OUT_WORDS=0x9000000, END_WORDS=0xffff000,
    SYMBOLS=0x3000000
};
static uint64_t staged_load(uint64_t p) { return u64(memory(p,0)); }
static void staged_store(uint64_t p,uint64_t word) { memcpy(memory(p,1),&word,8); }

static void script_init(const char *key,uint64_t at) {
    const char *s=getenv(key);
    if(!s)return;
    unsigned n=0;
    while(*s) {
        char *next;
        int64_t amount=strtoll(s,&next,10);
        if(next==s||n>=511||amount>1024||amount< -1024||(*next&&*next!=','))fail("bad service script");
        staged_store(at+8*n++,(uint64_t)amount);
        s=next+(*next==',');
    }
}
static void buffer_init(void) {
    uint64_t at=IN_WORDS;
    for(int c;(c=fgetc(stdin))!=EOF;) {
        if(at>=OUT_WORDS)fail("buffer input full");
        staged_store(at,SYMBOLS+(unsigned)c*256u);
        at+=8;
    }
    if(ferror(stdin))fail("buffer input error");
    staged_store(WINDOW,IN_WORDS);
    staged_store(WINDOW+8,at);
    staged_store(WINDOW+16,OUT_WORDS);
    staged_store(WINDOW+24,END_WORDS);
    staged_store(WINDOW+32,READ_SCRIPT);
    staged_store(WINDOW+40,WRITE_SCRIPT);
    script_init("VERTO_READS",READ_SCRIPT);
    script_init("VERTO_WRITES",WRITE_SCRIPT);
}
static unsigned buffer_finish(void) {
    uint64_t read_at=staged_load(WINDOW),at=staged_load(WINDOW+16);
    if(read_at<IN_WORDS||read_at>staged_load(WINDOW+8)||at<OUT_WORDS||
       at>END_WORDS||((read_at|at)&7))fail("buffer cursor");
    for(uint64_t p=OUT_WORDS;p<at;p+=8) {
        uint64_t value=staged_load(p)-SYMBOLS;
        if(value>65535 || (value&255) || fputc((int)(value>>8),stdout)==EOF)
            fail("invalid buffered output");
    }
    const char *path=getenv("VERTO_CURSORS");
    if(path) {
        FILE *f=fopen(path,"w");
        if(!f)fail("buffer report");
        fprintf(f,"{\"read\":%"PRIu64",\"written\":%"PRIu64",\"read_script\":%"PRIu64
            ",\"write_script\":%"PRIu64"}\n",(read_at-IN_WORDS)/8,(at-OUT_WORDS)/8,
            (staged_load(WINDOW+32)-READ_SCRIPT)/8,(staged_load(WINDOW+40)-WRITE_SCRIPT)/8);
        if(fclose(f)!=0)fail("buffer report flush");
    }
    return (unsigned)((at-OUT_WORDS)/8);
}
