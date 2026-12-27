/* A rough Cortex-A7 beside Unicorn, for speed.py: instructions and cycles per function, L1 misses by a cache of 32 KB in 4 ways of 64-byte lines for data,
   32 KB in 2 ways of 32-byte lines for code, both with random replacement (Cortex-A7 MPCore manual, DDI 0464F), and its prefetcher in outline. */
#include <stdint.h>
#include <string.h>

enum { FUNCTIONS = 1200, DEEP = 64, KINDS = 10, SETS = 128, WAYS = 4, CODE_SETS = 512, CODE_WAYS = 2, STREAMS = 4 };
enum { COUNT, CYCLES, PICTURE, OTHER, AHEAD, SOFT, WRITTEN, FETCHED, DATA, CALLS };      /* instructions; tenths of a cycle; lines that had to be waited for, of the camera's pictures and
                                                                                   others; that the prefetcher had begun; that a PLD had begun; written back; code lines; loads and stores; calls */
struct insn { uint16_t function; uint8_t tenths, branch, base, index, shift, bytes, store; int16_t offset; };       /* function: + 0x8000 its first; branch: 1 conditional, 2 not. base: Unicorn's number
                                                                                   of a register, of a load, store or PLD, 0 none; index: the same; bytes: 0 PLD */

struct model {
    uint32_t code, words;               /* one entry for each 2 bytes */
    const struct insn *insn;
    int (*read)(void *uc, int reg, void *value);
    uint64_t of[FUNCTIONS][KINDS], whole[FUNCTIONS][KINDS], total[KINDS];
    uint32_t line[SETS][WAYS], fetched[CODE_SETS][CODE_WAYS];
    uint8_t dirty[SETS][WAYS], begun[SETS][WAYS];
    struct { uint32_t last; int32_t stride; int seen; } miss;
    struct { uint16_t function; uint32_t back; uint64_t at[KINDS]; } stack[DEEP];
    int32_t deep; uint32_t now, random, before, last, pictures, pictures_end; uint8_t was_branch, guess[4096];
};

static uint32_t any(struct model *m) { m->random ^= m->random << 13; m->random ^= m->random >> 17; m->random ^= m->random << 5; return m->random; }
static void add(struct model *m, int kind, uint32_t n) { m->total[kind] += n; m->of[m->now][kind] += n; }

static int find(struct model *m, uint32_t line)
{
    for (int w = 0; w < WAYS; w++)
        if (m->line[line % SETS][w] == line + 1)
            return w;
    return -1;
}

static int put(struct model *m, uint32_t line, int begun)
{
    const int s = line % SETS;
    int w = 0;
    while (w < WAYS && m->line[s][w])
        w++;
    if (w == WAYS)
        w = any(m) % WAYS;
    if (m->line[s][w] && m->dirty[s][w])
        add(m, WRITTEN, 1);
    m->line[s][w] = line + 1;
    m->dirty[s][w] = 0;
    m->begun[s][w] = begun;
    return w;
}

static void touch(struct model *m, uint32_t line, int store)
{
    int w = find(m, line);
    const int begun = w >= 0 ? m->begun[line % SETS][w] : 0;
    if (w < 0 || begun == 1) {          /* the prefetcher counts its own lines as part of the pattern */
        const int32_t stride = line - m->miss.last;
        if (stride && stride == m->miss.stride && stride >= -4 && stride <= 4)
            m->miss.seen++;
        else
            m->miss.seen = 1, m->miss.stride = stride;
        m->miss.last = line;
        if (w < 0) {
            add(m, line >= m->pictures >> 6 && line < m->pictures_end >> 6 ? PICTURE : OTHER, 1);
            w = put(m, line, 0);
        } else
            add(m, AHEAD, 1);
        if (m->miss.seen >= 2)
            for (int k = 1; k <= 3; k++)
                if (find(m, line + k * m->miss.stride) < 0)
                    put(m, line + k * m->miss.stride, 1);
        w = find(m, line);
        if (w < 0)
            w = put(m, line, 0);
    } else if (begun == 2)
        add(m, SOFT, 1);
    m->begun[line % SETS][w] = 0;
    m->dirty[line % SETS][w] |= store;
}

static void reach(struct model *m, uint32_t at, int bytes, int store)
{
    add(m, DATA, 1);
    for (uint32_t line = at >> 6; line <= (at + bytes - 1) >> 6; line++)
        touch(m, line, store);
}

enum { LR = 10 };

/* The places of loads and stores are taken from the instructions: with its hooks for them Unicorn 2.1.4 goes astray in our Thumb code. */
void on_code(void *uc, uint64_t at, uint32_t size, struct model *m)
{
    (void)size;
    const uint32_t pc = at;
    while (m->deep && m->stack[m->deep - 1].back == pc) {
        m->deep--;
        for (int k = 0; k < KINDS; k++)
            m->whole[m->stack[m->deep].function][k] += m->total[k] - m->stack[m->deep].at[k];
    }
    if (pc - m->code >= m->words * 2)
        return;
    const struct insn *i = &m->insn[(pc - m->code) >> 1];
    if (i->function & 0x8000 && m->deep < DEEP) {               /* a function begins */
        uint32_t back = 0;
        m->read(uc, LR, &back);
        m->stack[m->deep].function = i->function & 0x7fff;
        m->stack[m->deep].back = back & ~1u;
        memcpy(m->stack[m->deep].at, m->total, sizeof m->total);
        m->deep++;
        m->now = i->function & 0x7fff;
        add(m, CALLS, 1);
    }
    m->now = i->function & 0x7fff;
    add(m, COUNT, 1);
    add(m, CYCLES, i->tenths);
    if (m->was_branch) {                                       /* taken: a cycle; wrongly guessed: 8 */
        const int taken = pc != m->before;
        uint8_t *g = &m->guess[m->last];
        if (m->was_branch == 1 && (*g >= 2) != taken)
            add(m, CYCLES, 80);
        else if (taken)
            add(m, CYCLES, 10);
        *g = taken ? (*g < 3 ? *g + 1 : 3) : (*g ? *g - 1 : 0);
    }
    m->was_branch = i->branch;
    m->last = pc >> 1 & 4095;
    m->before = pc + size;
    if (i->base) {                                             /* one that is not done because of its condition counts too */
        uint32_t base = 0, index = 0;
        if (i->base == 11)                                      /* the program counter */
            base = (pc & ~3u) + 4;
        else
            m->read(uc, i->base, &base);
        if (i->index)
            m->read(uc, i->index, &index);
        base += i->offset + (index << i->shift);
        if (i->bytes)
            reach(m, base, i->bytes, i->store);
        else if (find(m, base >> 6) < 0)
            put(m, base >> 6, 2);
    }
    const uint32_t line = pc >> 5, s = line % CODE_SETS;
    if (m->fetched[s][0] != line && m->fetched[s][1] != line) {
        m->fetched[s][m->fetched[s][0] ? m->fetched[s][1] ? any(m) & 1 : 1 : 0] = line;
        add(m, FETCHED, 1);
    }
}

/* The firmware empties both caches before a frame reaches us. */
void empty(struct model *m) { memset(m->line, 0, sizeof m->line); memset(m->dirty, 0, sizeof m->dirty); memset(m->fetched, 0, sizeof m->fetched); }
