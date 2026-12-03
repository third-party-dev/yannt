"""A walker that remembers what it has visited.

`seen` is a *method* here, but a plain *local variable* in `count_unique`.
gtags would link every `seen` to the method; the listing generator does not.
"""
from shapes import Circle, total_area


class Walker:
    def __init__(self) -> None:
        self._visited = set()

    def seen(self, obj) -> bool:
        """True if obj was visited before; records the visit."""
        key = id(obj)
        if key in self._visited:
            return True
        self._visited.add(key)
        return False


def count_unique(items: list) -> int:
    seen = set()              # local variable, NOT Walker.seen
    for item in items:
        seen.add(id(item))
    return len(seen)


def demo() -> float:
    walker = Walker()
    c = Circle(2.0)
    walker.seen(c)            # attribute access: links to Walker.seen
    return total_area([c])
