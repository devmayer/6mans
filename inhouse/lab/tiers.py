"""How many wins away the next Rocket League rank is. Shared with the 6mans version."""
import math

GAIN = 9  # MMR for a usual ranked win
# Where each rank starts, by players a side: {tier: MMR}. Worked out from ranks seen in real matches, so they're close, not exact.
STARTS = {"1": {4: 269, 5: 328, 6: 386, 7: 445, 8: 504, 9: 565, 10: 626, 11: 687, 12: 750, 13: 810, 14: 857, 15: 927, 16: 980, 17: 1039},
          "2": {9: 592, 10: 651, 11: 710, 12: 769, 13: 832, 14: 902, 15: 991, 16: 1068, 17: 1188, 18: 1304, 19: 1429, 20: 1570},
          "3": {7: 468, 8: 528, 9: 588, 10: 656, 11: 703, 12: 764, 13: 833, 14: 918, 15: 988, 16: 1060, 17: 1195, 18: 1312, 19: 1440}}


def to_next(rank, starts, gain=GAIN):
    """[next tier, wins to get there] for [tier, division, MMR, ...], or None when it isn't known."""
    start = starts.get(rank[0] + 1) if rank[0] else None
    return start and [rank[0] + 1, max(1, math.ceil((start - rank[2]) / gain))]
