"""Decode the external Spatial compiler packet format."""
from itertools import accumulate

# Input packet addresses only. Placement uses interconnect.fabric.TILES.
NATIVE = 'mesh_3x5_edgeio_d_grid15_dual'
LAYOUT = (
    'L0 L1 T5 T4 S10',
    'T8 L2 T3 S9 S13',
    'S6 S7 T12 T11 T14',
)
ROWS, COLS = len(LAYOUT), 5
TILES = tuple(tile for row in LAYOUT for tile in row.split())
OWNER = tuple(int(tile[1:]) for tile in TILES)
POSITION = tuple(OWNER.index(c) for c in range(len(TILES)))
KIND = {'L': 'logic', 'T': 'timer', 'S': 'shifter'}
KINDS = tuple(KIND[TILES[p][0]] for p in POSITION)
MAIN, AUX = 7, 3
NORTH_TAP = MAIN + COLS - 1
WORD_PORT = 6

# Direction pairs are opposites. Lane numbers stay fixed across a hop.
STEP = (1, -1, -COLS, COLS)
START = (0, 3, 6, 10, 14)
LANES = tuple(range(a, b) for a, b in zip(START, START[1:]))


def linked(site, direction):
    y, x = divmod(site, COLS)
    return (x < COLS - 1, x > 0, y > 0, y < ROWS - 1)[direction]


def active(site):
    return [s for d, lanes in enumerate(LANES) if linked(site, d) for s in lanes]


def injection_mask(site):
    """Two stored bits per live connection block, zero means through."""
    crc = site in (MAIN, AUX)
    shifter = KINDS[OWNER[site]] == 'shifter'
    return sum(3 << (2*s) for s in active(site)
               if crc or (shifter and (s < START[2] or (site == NORTH_TAP and s in LANES[2]))))


# Two selector nibbles per byte. Each switch starts on a byte boundary.
BASE = tuple(accumulate(((len(active(p))+1)//2 for p in range(len(TILES))), initial=1026))
