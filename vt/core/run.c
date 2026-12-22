/* RV64I user-mode runner: five operations for entry +416, six for the earlier
   entry +200. No Verto parsing, translation, allocation, matching or compiler
   services. Input and output buffered on the host, system call ABI Linux
   RISC-V. */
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
  const int five = pc == base + 416;
  if (!five && pc != base + 200)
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
      if (!five || fn || u >> 25)
        stop("not add");
      v = r + q;
      break;
    case 19:
      if (five || fn)
        stop("not addi");
      v = r + imm;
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
    case 99:
      if (five || fn)
        stop("not beq");
      if (r == q)
        next = pc + sx((u >> 31 << 12) | ((u >> 7 & 1) << 11) |
                           ((u >> 25 & 63) << 5) | ((u >> 8 & 15) << 1),
                       13);
      d = 0;
      break;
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
        fprintf(stderr,
                "exit=%" PRIu64 " steps=%" PRIu64 " add=%" PRIu64
                " addi=%" PRIu64 " ld=%" PRIu64 " sd=%" PRIu64 " beq=%" PRIu64
                " jalr=%" PRIu64 " ecall=%" PRIu64 " input=%" PRIu64
                " output=%" PRIu64 " heap=%" PRIu64 " stack=%" PRIu64
                " time=%.2fs\n",
                x[10], n, ops[51], ops[19], ops[3], ops[35], ops[99], ops[103],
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
