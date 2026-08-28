# -*- coding: utf-8 -*-
"""数据持久化：加载时由 Project 聚合 Category，保存时写回 Project.category。"""

from __future__ import annotations

import json
import os
from typing import Dict, List, Optional, Tuple

from models import UNCATEGORIZED, AppSettings, Category, Project


def default_data_path() -> str:
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    folder = os.path.join(appdata, "pmpy")
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, "data.json")


class DataStore:
    """运行时以 categories 为主；关闭时将归属写回 projects 再落盘。"""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or default_data_path()
        self.projects: List[Project] = []
        self.categories: Dict[str, Category] = {}
        self.category_order: List[str] = []  # 不含 UnCategorized；UnCategorized 固定首项
        self.settings = AppSettings()
        self._ensure_uncategorized()

    def _ensure_uncategorized(self) -> None:
        if UNCATEGORIZED not in self.categories:
            self.categories[UNCATEGORIZED] = Category(name=UNCATEGORIZED)

    def rebuild_categories_from_projects(self) -> None:
        """由 Project 列表重建 Category 聚合；保留 category_order 中的空分类。"""
        names_from_projects: List[str] = []
        for p in self.projects:
            cat = p.category or UNCATEGORIZED
            p.category = cat
            if cat != UNCATEGORIZED and cat not in names_from_projects:
                names_from_projects.append(cat)

        # category_order 是权威名单（含空分类）；再追加项目里新出现的分类
        ordered = [n for n in self.category_order if n and n != UNCATEGORIZED]
        for n in names_from_projects:
            if n not in ordered:
                ordered.append(n)
        self.category_order = ordered

        self.categories = {UNCATEGORIZED: Category(name=UNCATEGORIZED)}
        for name in self.category_order:
            self.categories[name] = Category(name=name)

        for p in self.projects:
            cat = p.category or UNCATEGORIZED
            if cat not in self.categories:
                self.categories[cat] = Category(name=cat)
                if cat != UNCATEGORIZED and cat not in self.category_order:
                    self.category_order.append(cat)
            self.categories[cat].projects.append(p)

    def sync_projects_from_categories(self) -> None:
        """关闭/保存前：把 category 归属写回每个 Project。"""
        for cat_name, cat in self.categories.items():
            for p in cat.projects:
                p.category = cat_name
        # 保持 projects 列表与 categories 一致（去重保序）
        seen = set()
        merged: List[Project] = []
        for name in [UNCATEGORIZED] + self.category_order:
            cat = self.categories.get(name)
            if not cat:
                continue
            for p in cat.projects:
                key = os.path.normcase(os.path.abspath(p.path))
                if key in seen:
                    continue
                seen.add(key)
                merged.append(p)
        self.projects = merged

    def load(self) -> None:
        if not os.path.isfile(self.path):
            self.projects = []
            self.category_order = []
            self.settings = AppSettings()
            self.rebuild_categories_from_projects()
            return
        with open(self.path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        self.projects = [Project.from_dict(d) for d in raw.get("projects", [])]
        # category_order 含空分类；兼容旧数据里单独存的 empty_categories
        self.category_order = [
            n for n in raw.get("category_order", []) if n and n != UNCATEGORIZED
        ]
        for n in raw.get("empty_categories", []):
            if n and n != UNCATEGORIZED and n not in self.category_order:
                self.category_order.append(n)
        self.settings = AppSettings.from_dict(raw.get("settings") or {})
        self.rebuild_categories_from_projects()

    def save(self) -> None:
        self.sync_projects_from_categories()
        empty = [
            n
            for n in self.category_order
            if n != UNCATEGORIZED
            and n in self.categories
            and len(self.categories[n].projects) == 0
        ]
        payload = {
            "projects": [p.to_dict() for p in self.projects],
            "category_order": self.category_order,
            "empty_categories": empty,
            "settings": self.settings.to_dict(),
        }
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def export_to(self, path: str) -> None:
        self.sync_projects_from_categories()
        payload = {
            "projects": [p.to_dict() for p in self.projects],
            "category_order": self.category_order,
            "empty_categories": [
                n
                for n in self.category_order
                if n in self.categories and not self.categories[n].projects
            ],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    def import_from(self, path: str, merge: bool = True) -> Tuple[int, int]:
        """导入 projects。返回 (新增数, 跳过重复数)。"""
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        incoming = [Project.from_dict(d) for d in raw.get("projects", [])]
        existing = {
            os.path.normcase(os.path.abspath(p.path)): p for p in self.projects if p.path
        }
        added, skipped = 0, 0
        for p in incoming:
            if not p.path:
                continue
            key = os.path.normcase(os.path.abspath(p.path))
            if key in existing:
                if merge:
                    # 更新名称/分类/最近打开（取较新）
                    old = existing[key]
                    if p.name:
                        old.name = p.name
                    if p.category:
                        old.category = p.category
                    if p.last_opened > old.last_opened:
                        old.last_opened = p.last_opened
                skipped += 1
                continue
            self.projects.append(p)
            existing[key] = p
            added += 1
        for n in raw.get("category_order", []) + raw.get("empty_categories", []):
            if n and n != UNCATEGORIZED and n not in self.category_order:
                self.category_order.append(n)
        self.rebuild_categories_from_projects()
        return added, skipped

    # ---- Category CRUD ----

    def add_category(self, name: str) -> bool:
        name = name.strip()
        if not name or name == UNCATEGORIZED or name in self.categories:
            return False
        self.categories[name] = Category(name=name)
        self.category_order.append(name)
        return True

    def rename_category(self, old: str, new: str) -> bool:
        new = new.strip()
        if old == UNCATEGORIZED or not new or new == UNCATEGORIZED:
            return False
        if old not in self.categories or new in self.categories:
            return False
        cat = self.categories.pop(old)
        cat.name = new
        for p in cat.projects:
            p.category = new
        self.categories[new] = cat
        self.category_order = [new if n == old else n for n in self.category_order]
        return True

    def remove_category(self, name: str) -> bool:
        if name == UNCATEGORIZED or name not in self.categories:
            return False
        cat = self.categories.pop(name)
        unc = self.categories[UNCATEGORIZED]
        for p in list(cat.projects):
            p.category = UNCATEGORIZED
            unc.projects.append(p)
        self.category_order = [n for n in self.category_order if n != name]
        return True

    def move_project_to_category(self, project: Project, category_name: str) -> None:
        if category_name not in self.categories:
            self.add_category(category_name)
        old_name = project.category or UNCATEGORIZED
        if old_name in self.categories and project in self.categories[old_name].projects:
            self.categories[old_name].projects.remove(project)
        project.category = category_name
        dest = self.categories[category_name]
        if project not in dest.projects:
            dest.projects.append(project)

    # ---- Project CRUD ----

    def find_by_path(self, path: str) -> Optional[Project]:
        key = os.path.normcase(os.path.abspath(path))
        for p in self.projects:
            if os.path.normcase(os.path.abspath(p.path)) == key:
                return p
        return None

    def add_project(self, path: str, category: str = UNCATEGORIZED) -> Optional[Project]:
        path = os.path.abspath(path)
        if not os.path.isdir(path):
            return None
        if self.find_by_path(path):
            return None
        if category not in self.categories:
            if category == UNCATEGORIZED:
                self._ensure_uncategorized()
            else:
                self.add_category(category)
        p = Project(path=path, category=category)
        self.projects.append(p)
        self.categories[category].projects.append(p)
        return p

    def remove_project(self, project: Project) -> None:
        cat_name = project.category or UNCATEGORIZED
        if cat_name in self.categories and project in self.categories[cat_name].projects:
            self.categories[cat_name].projects.remove(project)
        if project in self.projects:
            self.projects.remove(project)

    def rename_project(self, project: Project, new_name: str) -> None:
        new_name = new_name.strip()
        if new_name:
            project.name = new_name

    def touch_opened(self, project: Project) -> None:
        import time

        project.last_opened = time.time()

    def recent_paths(self) -> set:
        ranked = sorted(
            (p for p in self.projects if p.last_opened > 0),
            key=lambda x: x.last_opened,
            reverse=True,
        )
        from models import RECENT_LIMIT

        return {os.path.normcase(os.path.abspath(p.path)) for p in ranked[:RECENT_LIMIT]}
