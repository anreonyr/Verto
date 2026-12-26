// Linux byte transport. Only the compiler chooses which inputs to request,
// how to bind them, and which RV64I programs to apply to which arguments.
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

typedef unsigned char Byte;
typedef struct { Byte *p; size_t n; } Bytes;
int run_image(const char *, int (*)(void), int (*)(int));
static int directory;
static const char *target;

static void fail(const char *what) {
    fprintf(stderr, "supply %s: %s\n", target, what);
    exit(1);
}
static FILE *temporary(void) {
    FILE *f = tmpfile();
    if (!f) fail("cannot create temporary file");
    return f;
}
static void put(FILE *f, Bytes b) {
    if (b.n && fwrite(b.p, 1, b.n, f) != b.n) fail("short write");
}
static Bytes string(const char *p) { return (Bytes){(Byte *)p, strlen(p)}; }
static void record(FILE *f, Bytes b) {
    if (fprintf(f, "%zu:", b.n) < 0) fail("length");
    put(f, b);
    if (fputc(',', f) == EOF) fail("terminator");
}
static Bytes read_all(FILE *f) {
    struct stat st;
    if (fstat(fileno(f), &st) || !S_ISREG(st.st_mode) || st.st_size < 0)
        fail("expected regular file");
    Bytes b = {malloc((size_t)st.st_size + 1), (size_t)st.st_size};
    if (!b.p || fseek(f, 0, SEEK_SET) || fread(b.p, 1, b.n, f) != b.n)
        fail("cannot read input");
    b.p[b.n] = 0;
    return b;
}
static int segment(const char *name) {
    const char *alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-.";
    return *name && *name != '.' && !name[strspn(name, alphabet)];
}
// Every component is literal. Intermediate directories carry no semantics.
static Bytes load(const char *key) {
    char *path = strdup(key);
    if (!path) fail("memory");
    int base = directory;
    char *leaf = path, *next;
    while ((next = strchr(leaf, '/'))) {
        *next++ = 0;
        if (!segment(leaf) || strchr(leaf, '.') || (*leaf >= '0' && *leaf <= '9')
            || !strcmp(leaf, "_")) fail(key);
        int child = openat(base, leaf, O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        if (child < 0) fail(key);
        if (base != directory) close(base);
        base = child;
        leaf = next;
    }
    if (!segment(leaf)) fail(key);
    int fd = openat(base, leaf, O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC);
    if (base != directory) close(base);
    FILE *f = fd < 0 ? NULL : fdopen(fd, "rb");
    if (!f) fail(key);
    Bytes b = read_all(f);
    fclose(f);
    free(path);
    return b;
}
// Keep anonymous input and output streams. Generated ELF bytes only enter
// the repository's RV64I runner, never the system's executable loader.
static Bytes generate(const char *image, FILE *input) {
    FILE *output = temporary();
    if (fseek(input, 0, SEEK_SET)) fail("rewind");
    pid_t child = fork();
    if (child < 0) fail("fork");
    if (!child) {
        if (dup2(fileno(input), 0) < 0 || dup2(fileno(output), 1) < 0) _exit(126);
        execl("build/run", "run", image, (char *)NULL);
        _exit(127);
    }
    int status;
    while (waitpid(child, &status, 0) < 0) if (errno != EINTR) fail("waitpid");
    if (!WIFEXITED(status) || WEXITSTATUS(status)) fail("guest rejected input");
    Bytes answer = read_all(output);
    fclose(output);
    return answer;
}
static char *key_of(Bytes *b) {
    Byte *end = memchr(b->p, 0, b->n);
    if (!end || end == b->p) fail("invalid key");
    char *key = (char *)b->p;
    b->n -= (size_t)(end + 1 - b->p);
    b->p = end + 1;
    return key;
}
static Bytes apply(Bytes b) {
    FILE *in = temporary(), *exe = temporary();
    size_t i = 0;
    for (;;) {
        if (i >= b.n) fail("unterminated input");
        int c = b.p[i++];
        if (!c) {
            if (i >= b.n || b.p[i] > 1) fail("bad input escape");
            if (!b.p[i++]) break;
        }
        if (fputc(c, in) == EOF) fail("argument write");
    }
    put(exe, (Bytes){b.p+i, b.n-i});
    if (fflush(exe)) fail("generator write");
    char name[64];
    snprintf(name, sizeof name, "/proc/self/fd/%d", fileno(exe));
    Bytes result = generate(name, in);
    fclose(in);
    fclose(exe);
    return result;
}
// Check an intact transcript against today's inputs through the same loader.
// Generated answers are a deterministic function of the compiler, runner and
// earlier reads. Never interpret a generated slot as a host path.
static Bytes take(Bytes *packet) {
    size_t n = 0, i = 0;
    while (i < packet->n && packet->p[i] >= '0' && packet->p[i] <= '9') {
        if (n > packet->n / 10) fail("record length");
        n = 10 * n + (packet->p[i++] - '0');
    }
    if (!i || i >= packet->n || packet->p[i++] != ':' ||
        n >= packet->n - i || packet->p[i+n] != ',') fail("bad transcript");
    Bytes item = {packet->p+i, n};
    packet->p += i+n+1;
    packet->n -= i+n+1;
    return item;
}
static int equal(Bytes a, Bytes b) {
    return a.n == b.n && !memcmp(a.p, b.p, a.n);
}
static int current(const char *name) {
    FILE *file = fopen(name, "rb");
    if (!file) return 0;
    Bytes data = read_all(file);
    fclose(file);
    if (data.n == 0 || data.p[0] != 1) fail("bad transcript");
    Bytes packet = {data.p+1, data.n-1};
    Bytes script = load("Build.vt");
    int ok = equal(take(&packet), string(target)) && equal(take(&packet), script);
    free(script.p);
    while (ok && packet.n) {
        Bytes key = take(&packet);
        Bytes value = take(&packet);
        if (key.n >= 2 && !memcmp(key.p, "@/", 2)) continue;
        if (memchr(key.p, 0, key.n)) fail("invalid key");
        key.p[key.n] = 0;
        Bytes input = load((char *)key.p);
        ok = equal(value, input);
        free(input.p);
    }
    free(data.p);
    return ok;
}
// A write builds one message. Its first following read obtains exactly one
// response. EOF ends that response, including a zero-byte file. Only the
// optional audit stream keeps a copy, and the guest never reads that stream.
static FILE *audit;
static Bytes input, output;
static size_t cursor, capacity, exchanges, requests, replies;

static int send_byte(int c) {
    if (input.p) fail("input still open");
    if (output.n == capacity) {
        capacity = capacity ? 2 * capacity : 4096;
        output.p = realloc(output.p, capacity);
        if (!output.p) fail("memory");
    }
    output.p[output.n++] = (Byte)c;
    return c;
}
static int receive_byte(void) {
    if (!input.p) {
        if (!output.n) fail("missing request");
        int mode = output.p[0];
        Bytes body = {output.p + 1, output.n - 1};
        char *key = key_of(&body);
        if ((mode != 1 && mode != 2) || (mode == 1 && body.n))
            fail("expected one file or generator");
        fprintf(stderr, "%s %s\n", mode == 1 ? "read" : "run", key);
        input = mode == 1 ? load(key) : apply(body);
        if (audit) {
            record(audit, string(key));
            record(audit, input);
        }
        exchanges++;
        requests += output.n;
        replies += input.n;
        output.n = 0;
    }
    if (cursor < input.n) return input.p[cursor++];
    free(input.p);
    input = (Bytes){0};
    cursor = 0;
    return EOF;
}
int main(int argc, char **argv) {
    if ((argc != 4 && argc != 5) || (argc == 4 && !strcmp(argv[1], "--check"))) {
        fprintf(stderr, "usage: supply compiler.elf source target [audit.src] > output\n"
                        "       supply --check source target audit.src\n");
        return 2;
    }
    target = argv[3];
    if (!segment(target)) fail("invalid target");
    directory = open(argv[2], O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    if (directory < 0) fail(argv[2]);
    if (!strcmp(argv[1], "--check")) return !current(argv[4]);

    char *start;
    size_t initial;
    FILE *packet = open_memstream(&start, &initial);
    if (!packet || fputc(1, packet) == EOF) fail("start");
    record(packet, string(target));
    Bytes script = load("Build.vt");
    record(packet, script);
    free(script.p);
    if (fclose(packet)) fail("start");
    input = (Bytes){(Byte *)start, initial};
    if (argc == 5) {
        audit = fopen(argv[4], "wb");
        if (!audit) fail(argv[4]);
        put(audit, input);
    }

    if (run_image(argv[1], receive_byte, send_byte)) fail("guest rejected input");
    if (input.p || !output.n || (output.p[0] != 0 && output.p[0] != 3))
        fail("invalid result");
    if (audit && fclose(audit)) fail("audit");
    fprintf(stderr, "stream exchanges=%zu initial=%zu requests=%zu replies=%zu result=%zu\n",
            exchanges, initial, requests, replies, output.n);
    put(stdout, (Bytes){output.p + 1, output.n - 1});
    if (fflush(stdout)) fail("output");
    free(output.p);
    close(directory);
    return 0;
}
