"""Tiny sample module used by the source listing generator."""
import math


class Shape:
    """Base class for shapes."""

    def area(self) -> float:
        raise NotImplementedError


class Circle(Shape):
    def __init__(self, radius: float) -> None:
        self.radius = radius

    def area(self) -> float:
        return math.pi * self.radius ** 2


def total_area(shapes: list) -> float:
    """Sum the areas of all shapes."""
    return sum(s.area() for s in shapes)
