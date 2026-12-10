"""Pure, cycle-safe traversal of a reverse data-block graph.

The adjacency map points from a referenced ID to its users. Scene and editor
boundaries are terminal, not bridges to other unrelated scene resources.
"""
from collections import deque


def walk_users(graph, roots, terminal=lambda item: False, sort_key=None):
    """Return one shortest predecessor tree per root (including the root).

    Counts are independent of UI pagination or path display limits. Multiple
    roots retain separate predecessor trees, so a shared user is counted once
    in a union but still has a path from each root.
    """
    result = {}
    for root in dict.fromkeys(roots):
        parents = {root: None}
        queue = deque([root])
        while queue:
            source = queue.popleft()
            if terminal(source):
                continue
            neighbors = graph.get(source, ())
            if sort_key is not None:
                neighbors = sorted(neighbors, key=sort_key)
            for owner in neighbors:
                if owner not in parents:
                    parents[owner] = source
                    queue.append(owner)
        result[root] = parents
    return result


def path_to(parents, destination):
    """Reconstruct the shortest stored path. Return empty for unreachable IDs."""
    if destination not in parents:
        return ()
    path = []
    while destination is not None:
        path.append(destination)
        destination = parents[destination]
    return tuple(reversed(path))


def union_users(paths):
    """Unique reachable users, excluding a root from its own traversal."""
    return {owner for root, parents in paths.items() for owner in parents if owner != root}
