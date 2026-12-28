/* Execute the five RV64I operations used by the Verto compiler.
   Input and output use the Linux RISC-V system call ABI. Parsing, matching
   and code generation are implemented in the guest program. */
#include <elf.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
typedef uint64_t U;
typedef uint32_t W;
static U pc, x[32], n, ops[128], rdcalls, wrcalls, top;
static unsigned char *mem;
static const U base = 65536, rw = 0x2000000, size = 0x200000000ULL;
static U end;
static void stop(const char *s) {
  fprintf(stderr,
          "FAIL %s pc=%" PRIx64 " n=%" PRIu64 " hp=%" PRIx64 " stack=%" PRIx64
          " top=%" PRIx64 " arg=%" PRIx64 " res=%" PRIx64 "\n",
          s, pc, n, x[19], x[18], top, x[9], x[10]);
  exit(111);
}
static inline U sx(W val, unsigned bits) {
  W bit = 1u << (bits - 1);
  return (U)(val ^ bit) - bit;
}
static inline U read64(U p) {
  if ((p & 7) || !((p >= base && p <= end - 8) || (p >= rw && p <= size - 8)))
    stop("bad load");
  U v;
  memcpy(&v, mem + p, 8);
  return v;
}
/* On failure the backend leaves a return position in x31 and the
   continuation on its observation stack. Inspect only already materialized
   cells on a guest failure. An unknown or incomplete value is not a fault. */
static U peek(U p) {
  if ((p & 7) || p < rw || p > size - 8)
    return 0;
  U v;
  memcpy(&v, mem + p, 8);
  return v;
}
static U pair(U node) {
  /* Source cons = Pair(Nil, Pair(head, tail)). */
  if (peek(node) != base + 964 || peek(node + 8) != 0x2000040)
    return 0;
  U children = peek(node + 16);
  return peek(children) == base + 964 ? children : 0;
}
/* Evaluator.Fallback's second argument is the exhausted head's spelling.
   Never call Open to obtain missing bytes. Bound both traversal and output. */
static int second_argument(char *out, size_t limit) {
  static const char hex[] = "0123456789abcdef";
  U first = pair(x[9]), second = pair(peek(first + 16));
  U list = peek(second + 8);
  size_t i = 0;
  while (peek(list) != base + 936) {
    U cell = pair(list), head = peek(cell + 8);
    if (!cell || peek(head) != base + 992 || i + 2 >= limit)
      return 0;
    U key = peek(head + 8);
    if (key < 0x3000000 || key >= 0x3010000 || (key & 255))
      return 0;
    out[i++] = hex[(key >> 12) & 15];
    out[i++] = hex[(key >> 8) & 15];
    list = peek(cell + 16);
  }
  out[i] = 0;
  return i != 0;
}
/* List and element validation each retain their own continuation. */
static int output_return(U link) {
  return link == base + 1804 || link == base + 1880;
}
static void trace_failure(void) {
  const char *trace = getenv("VERTO_TRACE");
  if (!trace || strcmp(trace, "1"))
    return;
  const char *reason = "unknown", *arg = "-";
  char bytes[513];
  U link = x[31], site = 0, observer = 0;
  int demanded = 0, root = 0;
  /* Die is reached only after retries have ended. The link follows
     the first instruction of Abort or the second of a guard. Both
     identify the packet containing the instruction that set the link. */
  if (output_return(link)) {
    reason = "output";
  } else if (link > base + 1920 && link <= end && !(link & 3)) {
    reason = "no-rule";
    site = (link - 4) & ~(U)7;
    demanded = peek(x[18] - 8) == base + 1608;
    if (demanded) {
      observer = peek(x[18] - 24);
      /* Enter and OpenCall saved two words each. The observer's own
         return goes to Output only on the initial result, never when
         Serialize was itself suspended in the delayed tail. */
      root = peek(x[18] - 40) == base + 1736;
    }
    if (second_argument(bytes, sizeof bytes))
      arg = bytes;
  }
  fprintf(stderr, "verto reason=%s pc=%" PRIu64 " demanded=%d observer=%" PRIu64
          " root=%d output=%d arg2=%s\n", reason, site, demanded, observer,
          root, output_return(observer), arg);
}
int main(int argc, char **argv) {
  if (argc != 2)
    return 2;
  FILE *f = fopen(argv[1], "rb");
  if (!f)
    stop("open");
  mem = mmap(0, size, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
  if (mem == MAP_FAILED)
    stop("mmap");
  end = base + fread(mem + base, 1, rw - base, f);
  fclose(f);
  Elf64_Ehdr *h = (Elf64_Ehdr *)(mem + base);
  Elf64_Phdr *p = (Elf64_Phdr *)(mem + base + 64);
  if (memcmp(h->e_ident, "\177ELF\2\1\1", 7) || h->e_machine != EM_RISCV ||
      h->e_phnum != 2 || h->e_phoff != 64 || h->e_type != ET_EXEC ||
      p->p_vaddr != base || p->p_offset || p->p_filesz != end - base ||
      p->p_memsz != p->p_filesz || p->p_flags != 5 || p[1].p_vaddr != rw ||
      p[1].p_memsz != size - rw || p[1].p_filesz || p[1].p_flags != 6)
    stop("unsupported ELF");
  pc = h->e_entry;
  x[2] = size - 4096;
  U one = 1;
  memcpy(mem + x[2], &one, 8);
  if (pc != base + 416)
    stop("unexpected ELF entry");
  for (;;) {
    if ((pc & 3) || pc < base + 176 || pc > end - 4)
      stop("bad PC");
    W u;
    memcpy(&u, mem + pc, 4);
    W op = u & 127, d = (u >> 7) & 31, a = (u >> 15) & 31, b = (u >> 20) & 31,
      fn = (u >> 12) & 7;
    U next = pc + 4, imm = sx(u >> 20, 12), v = 0, r = x[a], q = x[b];
#ifdef BAN
    if (op == BAN)
      stop("removed operation");
#endif
    ++ops[op];
    ++n;
    if (!(n & 0x3fffffffULL)) {
      fprintf(stderr, "... %" PRIu64 " steps, heap %.2f MiB, %.2fs\n", n,
              (double)(x[19] - 0x10000000) / 1048576,
              clock() / (double)CLOCKS_PER_SEC);
      if (n > (U)100000000000)
        stop("fuel");
    }
    switch (op) {
    case 51:
      if (fn || u >> 25)
        stop("not add");
      v = r + q;
      break;
    case 3:
      if (fn != 3)
        stop("not ld");
      v = read64(r + imm);
      break;
    case 35: {
      if (fn != 3)
        stop("not sd");
      U loc = r + sx((u >> 25 << 5) | d, 12);
      if ((loc & 7) || loc < rw || loc > size - 8)
        stop("bad store");
      memcpy(mem + loc, &q, 8);
      d = 0;
      break;
    }
    case 103:
      if (fn)
        stop("not jalr");
      v = next;
      next = (r + imm) & ~(U)1;
      break;
    case 115:
      if (u != 115)
        stop("not ecall");
      if (x[17] == 93) {
        if (x[10] == 1)
          trace_failure();
        fprintf(stderr,
                "exit=%" PRIu64 " steps=%" PRIu64 " add=%" PRIu64
                " ld=%" PRIu64 " sd=%" PRIu64
                " jalr=%" PRIu64 " ecall=%" PRIu64 " input=%" PRIu64
                " output=%" PRIu64 " heap=%" PRIu64 " stack=%" PRIu64
                " time=%.2fs\n",
                x[10], n, ops[51], ops[3], ops[35], ops[103],
                ops[115], rdcalls - 1, wrcalls, x[19] - 0x10000000,
                top - 0x2000100, clock() / (double)CLOCKS_PER_SEC);
        return x[10] & 255;
      }
      if (x[12] != 1 || x[11] < rw || x[11] >= size)
        stop("IO address");
      if (x[17] == 63 && x[10] == 0) {
        int c = getchar();
        rdcalls++;
        if (c == EOF)
          x[10] = 0;
        else {
          mem[x[11]] = c;
          x[10] = 1;
        }
      } else if (x[17] == 64 && x[10] == 1) {
        if (putchar(mem[x[11]]) == EOF)
          stop("output");
        x[10] = 1;
        wrcalls++;
      } else
        stop("unexpected syscall");
      break;
    default:
      stop("unexpected opcode");
    }
    if (d)
      x[d] = v;
    if (x[18] > top)
      top = x[18];
    pc = next;
  }
}
