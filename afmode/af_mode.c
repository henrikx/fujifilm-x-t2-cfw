/* AF-S and AF-C each with their own AF mode: the firmware's reading and writing of nine settings goes through here.
 * The bytes the firmware has are the ones of S and M; the ones of C are at NEW, value + 1, 0 = never chosen (then as S). */
typedef unsigned char u8;

#define RECORD ((u8 *)0x119287c)            /* working copy of the stored settings, two banks */
#define UNDO ((u8 *)0xffd0a0)               /* the values before the last change of bank 0 */
#define RECORD_LEN 0x1724
#define NEW 0x6e0                           /* unused in 4.41; below 0xe84, so it is stored with the rest */
#define MOST 7                              /* the largest mode is 6 */
#define AF_C 0x18                           /* 0x17 is S, 0x19 is M */
int focus_switch(void);                     /* the firmware's; knows the focus lock setting and remote control too */

/* AF mode, ALL, AF mode within ALL; each for the camera held level and upright (90 and 270 degrees) */
static const unsigned short OLD[9] = {0x131, 0x61b, 0x61c, 0x133, 0x693, 0x694, 0x134, 0x695, 0x696};

static int standard(int k) { return k / 3 == 1 ? 0 : 2; }       /* single point, ALL off */
static int chosen(const u8 *record, int k) { return record[NEW + k] - 1u < MOST; }

int get(int k, int bank, int reset)
{
    const u8 *record = RECORD + bank * RECORD_LEN;
    if (reset == 1)
        return standard(k);
    if (chosen(record, k) && focus_switch() == AF_C)
        return record[NEW + k] - 1;
    return record[OLD[k]];
}

static void store(int bank, int offset, int value)
{
    u8 *at = RECORD + bank * RECORD_LEN + offset;
    if (!bank)
        UNDO[offset] = *at;
    *at = value;
}

void set(int k, int value, int bank, int reset)
{
    const u8 *record = RECORD + bank * RECORD_LEN;
    if (reset) {
        store(bank, NEW + k, 0);
        value = standard(k);
    } else if (focus_switch() == AF_C) {
        store(bank, NEW + k, value + 1);
        return;
    } else if (!chosen(record, k)) {
        store(bank, NEW + k, record[OLD[k]] + 1);       /* from now on C no longer follows S */
    }
    store(bank, OLD[k], value);
}
