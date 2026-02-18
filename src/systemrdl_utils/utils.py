"""Analysis utilities for register nodes."""

from __future__ import annotations

from .nodes import Field, Register


def get_field_gaps(register: Register) -> list[tuple[int, int]]:
    """Return bit ranges not covered by any field in the register.

    Args:
        register: A Register node (or subclass).

    Returns:
        List of (high_bit, low_bit) tuples representing unoccupied ranges,
        sorted from MSB to LSB. Empty list if fully covered.
    """
    regwidth = register.regwidth
    # Build a coverage bitmap from fields
    covered = [False] * regwidth
    for field in register:
        for bit in range(field.low, field.high + 1):
            covered[bit] = True

    # Scan for gaps from MSB to LSB
    gaps: list[tuple[int, int]] = []
    i = regwidth - 1
    while i >= 0:
        if not covered[i]:
            high = i
            while i >= 0 and not covered[i]:
                i -= 1
            low = i + 1
            gaps.append((high, low))
        else:
            i -= 1

    return gaps


def fields_by_offset(register: Register, *, msb_first: bool = True) -> list[Field]:
    """Return the register's fields sorted by bit position.

    Args:
        register: A Register node.
        msb_first: If True (default), sort highest bit first.
            If False, sort lowest bit first.

    Returns:
        Sorted list of Field nodes.
    """
    return sorted(register, key=lambda f: f.low, reverse=msb_first)
