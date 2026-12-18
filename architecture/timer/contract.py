"""Revision D timer capabilities. The compiler consumes a standalone copy."""

MIXED = {3: 0, 4: 0, 5: 2, 8: 1, 11: 1, 12: 2, 14: 1}


def timer_requirement(mode):
    """0 ordinary timer/counter, 1 unlimited phase adjustment, 2 bounded."""
    if mode & 7 != 3:
        return 0
    return 2 if mode & 0xff00 else 1
