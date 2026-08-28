# -*- coding: utf-8 -*-
"""核心数据模型：Project 为持久化源，Category 为运行时聚合。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


UNCATEGORIZED = "UnCategorized"
RECENT_LIMIT = 10


@dataclass
class Project:
    path: str
    name: str = ""
    category: str = UNCATEGORIZED
    last_opened: float = 0.0  # unix timestamp, 0 = never

    def __post_init__(self) -> None:
        if not self.name:
            import os

            self.name = os.path.basename(os.path.normpath(self.path)) or self.path
        if not self.category:
            self.category = UNCATEGORIZED

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "name": self.name,
            "category": self.category or UNCATEGORIZED,
            "last_opened": self.last_opened,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Project":
        return cls(
            path=data.get("path", ""),
            name=data.get("name", ""),
            category=data.get("category") or UNCATEGORIZED,
            last_opened=float(data.get("last_opened") or 0),
        )


@dataclass
class Category:
    name: str
    projects: List[Project] = field(default_factory=list)

    def add_project(self, project: Project) -> None:
        if project not in self.projects:
            self.projects.append(project)
        project.category = self.name

    def remove_project(self, project: Project) -> None:
        if project in self.projects:
            self.projects.remove(project)


@dataclass
class AppSettings:
    cursor_path: str = ""
    vs_path: str = ""
    left_visible: bool = True
    splitter_sizes: Optional[List[int]] = None
    right_splitter_sizes: Optional[List[int]] = None
    geometry: Optional[bytes] = None  # base64 stored separately in store
    window_state: Optional[bytes] = None

    def to_dict(self) -> dict:
        import base64

        d = {
            "cursor_path": self.cursor_path,
            "vs_path": self.vs_path,
            "left_visible": self.left_visible,
            "splitter_sizes": self.splitter_sizes,
            "right_splitter_sizes": self.right_splitter_sizes,
        }
        if self.geometry:
            d["geometry"] = base64.b64encode(self.geometry).decode("ascii")
        if self.window_state:
            d["window_state"] = base64.b64encode(self.window_state).decode("ascii")
        return d

    @classmethod
    def from_dict(cls, data: dict) -> "AppSettings":
        import base64

        geo = data.get("geometry")
        state = data.get("window_state")
        return cls(
            cursor_path=data.get("cursor_path", ""),
            vs_path=data.get("vs_path", ""),
            left_visible=bool(data.get("left_visible", True)),
            splitter_sizes=data.get("splitter_sizes"),
            right_splitter_sizes=data.get("right_splitter_sizes"),
            geometry=base64.b64decode(geo) if geo else None,
            window_state=base64.b64decode(state) if state else None,
        )
