def busy_time(intervals: list[tuple[int, int]], parent_start: int) -> int:
    """How long at least one child ran. Children overlap, so it is a union and not a sum."""
    # Every child ended while its parent was open, so only the start needs clamping.
    total, reached = 0, parent_start
    for child_start, child_end in sorted(intervals):
        start = max(child_start, reached)
        if child_end > start:
            total += child_end - start
            reached = child_end
    return total
