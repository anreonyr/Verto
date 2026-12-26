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
typedef struct Seen { char *name; struct Seen *next; } Seen;
static Seen *seen;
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
// The compiler has already selected the physical address. Only a real
// Project.vt introduces an owner and the extra source/ step. A directory
// without a marker can hold fragments only below a real source/ root.
static int descend(int base, const char *part, const char *key, int *owner) {
    if (!segment(part) || strchr(part, '.') || (*part >= '0' && *part <= '9')
        || !strcmp(part, "_")) fail(key);
    int fd = openat(base, part, O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if (fd < 0) fail(key);
    struct stat st;
    if (!fstatat(fd, "Project.vt", &st, AT_SYMLINK_NOFOLLOW)) {
        if (!S_ISREG(st.st_mode)) fail(key);
        *owner = 1;
    } else {
        // Never enter an orphaned implementation or a test fixture as a group.
        if (errno != ENOENT || !strcmp(part, "source") || !strcmp(part, "test")) fail(key);
        *owner = 0;
    }
    return fd;
}
static Bytes load(const char *key) {
    char *path = strdup(key);
    if (!path) fail("memory");
    int base = directory;
    int in_source = 0;
    char *leaf = path, *next;
    while ((next = strchr(leaf, '/'))) {
        *next++ = 0;
        int marked;
        int owner = descend(base, leaf, key, &marked);
        if (base != directory) close(base);
        leaf = next;
        if (!marked) {
            if (!strcmp(leaf, "Project.vt") || (!in_source && !strchr(leaf, '/'))) fail(key);
            base = owner;
            continue;
        }
        if (!strcmp(leaf, "Project.vt")) {
            base = owner;
            break;
        }
        base = openat(owner, "source", O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
        // Old flat projects can supply local files, never nested projects.
        if (base < 0) {
            if (errno != ENOENT || strchr(leaf, '/')) fail(key);
            base = owner;
        } else {
            close(owner);
            in_source = 1;
        }
    }
    if (!segment(leaf) || (base == directory && strcmp(leaf, "Build.vt"))) fail(key);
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
static Bytes evaluate(const char *image, FILE *input) {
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
    for (Seen *s = seen; s; s = s->next)
        if (!strcmp(key, s->name)) fail("repeated request without progress");
    Seen *s = malloc(sizeof *s);
    if (!s || !(s->name = strdup(key))) fail("memory");
    s->next = seen;
    seen = s;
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
    Bytes result = evaluate(name, in);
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
int main(int argc, char **argv) {
    if (argc != 5) {
        fprintf(stderr, "usage: supply compiler.elf|--check source target transcript > output\n");
        return 2;
    }
    target = argv[3];
    if (!segment(target)) fail("invalid target");
    directory = open(argv[2], O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    if (directory < 0) fail(argv[2]);
    if (!strcmp(argv[1], "--check")) return !current(argv[4]);
    FILE *request = fopen(argv[4], "w+b");
    if (!request) fail(argv[4]);
    fputc(1, request);
    record(request, string(target));
    Bytes script = load("Build.vt");
    record(request, script);
    free(script.p);
    for (;;) {
        Bytes result = evaluate(argv[1], request);
        if (!result.n) fail("empty response");
        int mode = *result.p;
        Bytes body = {result.p + 1, result.n - 1};
        if (mode == 0 || mode == 3) {
            if (fclose(request)) fail("transcript");
            put(stdout, body);
            if (fflush(stdout)) fail("output");
            free(result.p);
            break;
        }
        if ((mode != 1 && mode != 2) || !body.n) fail("invalid response");
        if (fseek(request, 0, SEEK_END)) fail("append");
        do {
            char *key = key_of(&body);
            fprintf(stderr, "%s %s\n", mode == 1 ? "read" : "run", key);
            Bytes data = mode == 1 ? load(key) : apply(body);
            record(request, string(key));
            record(request, data);
            free(data.p);
        } while (mode == 1 && body.n);
        free(result.p);
    }
    close(directory);
    while (seen) {
        Seen *s = seen;
        seen = s->next;
        free(s->name);
        free(s);
    }
    return 0;
}
