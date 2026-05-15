from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WindowInfo:
    """Cross-platform window descriptor."""

    id: str
    title: str
    left: int
    top: int
    width: int
    height: int
    platform: str
    owner: str = ""  # macOS 进程名 / 用于置前窗口

    @property
    def right(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height

    def contains_point(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom
