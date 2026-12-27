/* The two loops over pixels. NEON=1 (build.sh): the same with the vector unit; both give the same numbers. */
#include "follow.h"

#if !NEON
/* detail * gain in 1/32 level, as vqrdmulh rounds */
void scale_detail(int16_t *to, const int16_t *detail, uint32_t gain, int count)
{
    const int32_t g = 2 * gain;
    for (const int16_t *end = detail + count; detail != end; )
        *to++ = (*detail++ * g + 0x8000) >> 16;
}

/* Weighted sum of |pixel - mean - detail| over n x n pixels, 1/32 level; the middle quarter counts 8 times. */
uint32_t compare_pixels(const uint8_t *p, int stride, const int16_t *detail, int mean, int n)
{
    uint32_t all = 0, inner = 0;
    const int q = n / 4;
    for (int y = 0; y < n; y++, p += stride - n) {
        const int middle = y >= q && y < 3 * q;
        for (int part = 0; part < 3; part++) {
            uint32_t sum = 0;
            for (const uint8_t *end = p + (part == 1 ? 2 * q : q); p != end; ) {
                const int32_t x = (*p++ << 5) - mean - *detail++;
                sum += x < 0 ? -x : x;
            }
            all += sum;
            if (middle && part == 1)
                inner += sum;
        }
    }
    return all + 7 * inner;
}
#else
#include <arm_neon.h>

void scale_detail(int16_t *to, const int16_t *detail, uint32_t gain, int count)
{
    for (int i = 0; i < count; i += 8)
        vst1q_s16(to + i, vqrdmulhq_n_s16(vld1q_s16(detail + i), gain));
}

static inline uint16x8_t off(uint8x8_t p, const int16_t *detail, int16x8_t mean)
{
    return vreinterpretq_u16_s16(vabdq_s16(vsubq_s16(vreinterpretq_s16_u16(vshll_n_u8(p, 5)), mean), vld1q_s16(detail)));
}

uint32_t compare_pixels(const uint8_t *p, int stride, const int16_t *detail, int mean, int n)
{
    const int16x8_t m = vdupq_n_s16(mean);
    uint32x4_t all = vdupq_n_u32(0), inner = all;
    for (int y = 0; y < n; y++, p += stride, detail += n) {
        const uint16x8_t a = off(vld1_u8(p), detail, m);
        all = vpadalq_u16(all, a);
        if (n == 8) {
            if (y >= 2 && y < 6)
                inner = vaddw_u16(inner, vget_low_u16(vextq_u16(a, a, 2)));
            continue;
        }
        const uint16x8_t b = off(vld1_u8(p + 8), detail + 8, m);
        all = vpadalq_u16(all, b);
        if (y >= 4 && y < 12)
            inner = vaddq_u32(inner, vaddl_u16(vget_high_u16(a), vget_low_u16(b)));
    }
    all = vaddq_u32(all, vsubq_u32(vshlq_n_u32(inner, 3), inner));
    const uint32x2_t sum = vadd_u32(vget_low_u32(all), vget_high_u32(all));
    return vget_lane_u32(vpadd_u32(sum, sum), 0);
}
#endif
