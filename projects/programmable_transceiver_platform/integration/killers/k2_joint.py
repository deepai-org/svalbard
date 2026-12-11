"""K2 same-layer continuity when a hook abuts the grid at a wire end."""
def shared_dbu(piece, grid):
    # Use the longest individual coincident segment. A point has zero length.
    # Caller has already ruled out positive-area intersections on all layers.
    return max((edge.length() for layer in piece
                for edge in (piece[layer].merged().edges() & grid[layer].merged().edges()).each()), default=0)


def status(cuts, area, shared, current, capacity, drop):
    if cuts == 0 and area == 0 and shared == 0:
        return 'NO JOINT'
    if current > capacity or drop > 10:
        return 'OVER'
    if cuts == 0 and area == 0:
        return 'edge'
    return 'plate' if area >= 1.0 else 'ok'
