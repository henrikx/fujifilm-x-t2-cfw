"""What a frame of UltraTrack would cost on the camera, counted by hand per step for ARMv7 with the 4-byte instructions (UQSUB8, USADA8,
SEL), no NEON. Estimates, made before the C code existed. Loads, sums, divisions and loop ends are in; waiting for memory is not: instructions, not cycles.

Per sample unless it says otherwise:
"""
PLAIN = 2.25        # truncated difference of two lines, 4 at a time: 2 loads, 2 UQSUB8, ORR, USUB8 + SEL for the limit, USADA8, a quarter of the loop
APART = 5.5         # the same on every second sample: nothing to do 4 at a time (2 loads, difference, sign, limit, sum)
SHIFT = 25          # per shift or place: addresses, mean, comparison with the best so far
LEVEL = .75         # the mean of an area first, for the brightness offset: load, USADA8
OFFSET = 2.75       # truncated difference after that offset: one more UQADD8 and UQSUB8
PATCH = 14          # per patch: means, noise floor and contrast for brightness and colour; the division is a multiplication
JOIN = 5            # per patch: moved or left behind, whichever fits better, weighted sum
PLACE = 40          # per place: distance cost, both looks, comparison
RUNNING = 5         # running sum in both directions: load, 2 additions, store
BOX = 8             # sum of a box from four corners, times the inverse of its size
WEIGHT = 16         # per sample of 3 bytes: difference from the surroundings, product with the tone, limits
TONE = 12           # per sample of 3 bytes: number of its tone, look into the table
COUNTED = 6         # one more in a table
ENTRY = 45          # per entry of the 1024 tones: smoothing in 3 directions, weight with a division (SDIV)
FRAME = 30_000      # everything that is not per sample

def surface(places, n, patches):
    """An area of n x n samples, colour at every second one, compared at so many places."""
    return int(places * (n * n * (LEVEL + OFFSET) + n * n // 2 * PLAIN + patches * PATCH + SHIFT))
