/* Counts instructions for ultratrack/sim/fast.py: called by Unicorn at the start of each block, in place of chase.instructions and the lines around it in Python. ultratrack/sim/count.sh builds it. */
#include <stdint.h>
struct counter { uint64_t n; uint32_t lowest, lost; int32_t (*reg)(void *uc, int reg, void *value); int32_t (*mem)(void *uc, uint64_t at, void *to, uint64_t bytes); int32_t cpsr, sp; };
void on_block(void *uc, uint64_t at, uint32_t size, struct counter *c)
{
    uint32_t cpsr = 0, sp = 0;
    if (c->reg(uc, c->cpsr, &cpsr) || c->reg(uc, c->sp, &sp)) c->lost++;
    if (sp < c->lowest) c->lowest = sp;
    if (!(cpsr & 32)) { c->n += size / 4; return; }
    uint8_t code[4096];
    if (size > sizeof code || c->mem(uc, at, code, size)) { c->lost++; return; }
    for (uint32_t k = 0; k < size; k += code[k + 1] >= 0xe8 ? 4 : 2) c->n++;
}
