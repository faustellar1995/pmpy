# -*- coding: utf-8 -*-
"""中间 Project 列表：搜索、拖放、最近打开加粗、CRUD。"""

from __future__ import annotations

import os
from typing import List, Optional, Set

from PyQt5.QtCore import QByteArray, QMimeData, Qt, pyqtSignal
from PyQt5.QtGui import QDrag, QFont, QDragEnterEvent, QDropEvent
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QFileDialog,
)

from models import UNCATEGORIZED, Project
from store import DataStore


class ProjectListWidget(QListWidget):
    """支持向外拖到 Category；接受外部文件夹拖入。"""

    folders_dropped = pyqtSignal(list)  # list[str] paths

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setSelectionMode(QListWidget.ExtendedSelection)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDefaultDropAction(Qt.CopyAction)

    def startDrag(self, supportedActions) -> None:
        items = self.selectedItems()
        if not items:
            return
        paths = []
        for it in items:
            p: Project = it.data(Qt.UserRole)
            if p:
                paths.append(p.path)
        if not paths:
            return
        mime = QMimeData()
        mime.setData(
            "application/x-pmpy-project",
            QByteArray("\n".join(paths).encode("utf-8")),
        )
        mime.setText("\n".join(paths))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec_(Qt.MoveAction)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() or event.mimeData().hasFormat(
            "application/x-pmpy-project"
        ):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls() or event.mimeData().hasFormat(
            "application/x-pmpy-project"
        ):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            dirs = []
            for url in event.mimeData().urls():
                path = url.toLocalFile()
                if path and os.path.isdir(path):
                    dirs.append(path)
            if dirs:
                self.folders_dropped.emit(dirs)
                event.acceptProposedAction()
                return
        event.ignore()


class ProjectPanel(QWidget):
    project_selected = pyqtSignal(object)  # Optional[Project]
    projects_changed = pyqtSignal()

    def __init__(self, store: DataStore, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.store = store
        self._filter_categories: Optional[Set[str]] = None  # None = All
        self._search = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.search = QLineEdit()
        self.search.setPlaceholderText("搜索项目名 / 路径…")
        self.search.textChanged.connect(self._on_search)
        layout.addWidget(self.search)

        self.list = ProjectListWidget()
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.itemSelectionChanged.connect(self._on_selection)
        self.list.itemDoubleClicked.connect(self._on_double_click)
        self.list.folders_dropped.connect(self.add_folders)
        layout.addWidget(self.list, 1)

        row = QHBoxLayout()
        self.btn_browse = QPushButton("浏览添加…")
        self.btn_browse.clicked.connect(self.browse_add)
        row.addWidget(self.btn_browse)
        layout.addLayout(row)

    def set_category_filter(self, categories: Optional[Set[str]]) -> None:
        self._filter_categories = categories
        self.refresh()

    def refresh(self) -> None:
        current_path = None
        cur = self.current_project()
        if cur:
            current_path = cur.path

        recent = self.store.recent_paths()
        q = self._search.strip().lower()

        projects = list(self.store.projects)
        if self._filter_categories is not None:
            projects = [
                p
                for p in projects
                if (p.category or UNCATEGORIZED) in self._filter_categories
            ]
        if q:
            projects = [
                p
                for p in projects
                if q in (p.name or "").lower() or q in (p.path or "").lower()
            ]

        # 最近打开靠前，其余按名称
        def sort_key(p: Project):
            key = os.path.normcase(os.path.abspath(p.path))
            is_recent = key in recent
            return (0 if is_recent else 1, -p.last_opened if is_recent else 0, p.name.lower())

        projects.sort(key=sort_key)

        self.list.blockSignals(True)
        self.list.clear()
        bold = QFont()
        bold.setBold(True)
        restore_item = None
        for p in projects:
            missing = not os.path.isdir(p.path)
            label = p.name
            if missing:
                label = f"{p.name}  [缺失]"
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, p)
            item.setToolTip(p.path)
            key = os.path.normcase(os.path.abspath(p.path))
            if key in recent:
                item.setFont(bold)
            if missing:
                item.setForeground(Qt.gray)
            self.list.addItem(item)
            if current_path and os.path.normcase(
                os.path.abspath(p.path)
            ) == os.path.normcase(os.path.abspath(current_path)):
                restore_item = item
        self.list.blockSignals(False)
        if restore_item:
            self.list.setCurrentItem(restore_item)
        else:
            self.project_selected.emit(None)

    def current_project(self) -> Optional[Project]:
        item = self.list.currentItem()
        if not item:
            return None
        return item.data(Qt.UserRole)

    def selected_projects(self) -> List[Project]:
        return [it.data(Qt.UserRole) for it in self.list.selectedItems() if it.data(Qt.UserRole)]

    def _on_search(self, text: str) -> None:
        self._search = text
        self.refresh()

    def _on_selection(self) -> None:
        self.project_selected.emit(self.current_project())

    def _on_double_click(self, item: QListWidgetItem) -> None:
        p: Project = item.data(Qt.UserRole)
        if p:
            self.store.touch_opened(p)
            self.refresh()

    def _context_menu(self, pos) -> None:
        menu = QMenu(self)
        menu.addAction("浏览添加…", self.browse_add)
        menu.addAction("重命名", self.rename_selected)
        menu.addAction("重新定位…", self.relocate_selected)
        menu.addAction("删除", self.delete_selected)
        menu.addSeparator()
        # 快速改分类
        move_menu = menu.addMenu("移到分类")
        for name in [UNCATEGORIZED] + list(self.store.category_order):
            move_menu.addAction(name, lambda n=name: self.move_selected_to(n))
        menu.exec_(self.list.mapToGlobal(pos))

    def browse_add(self) -> None:
        path = QFileDialog.getExistingDirectory(self, "选择项目文件夹")
        if path:
            self.add_folders([path])

    def add_folders(self, paths: List[str]) -> None:
        # 若有筛选且单选分类，则归入该分类；否则 UnCategorized
        cat = UNCATEGORIZED
        if self._filter_categories and len(self._filter_categories) == 1:
            cat = next(iter(self._filter_categories))
        added = 0
        for path in paths:
            if self.store.add_project(path, cat):
                added += 1
        if added:
            self.projects_changed.emit()
            self.refresh()
        else:
            QMessageBox.information(self, "提示", "未添加新项目（可能已存在或路径无效）。")

    def rename_selected(self) -> None:
        p = self.current_project()
        if not p:
            return
        name, ok = QInputDialog.getText(self, "重命名项目", "项目名:", text=p.name)
        if ok and name.strip():
            self.store.rename_project(p, name.strip())
            self.projects_changed.emit()
            self.refresh()

    def relocate_selected(self) -> None:
        p = self.current_project()
        if not p:
            return
        path = QFileDialog.getExistingDirectory(self, "重新定位项目文件夹", p.path)
        if not path:
            return
        other = self.store.find_by_path(path)
        if other and other is not p:
            QMessageBox.warning(self, "失败", "该路径已被其他项目使用。")
            return
        p.path = os.path.abspath(path)
        self.projects_changed.emit()
        self.refresh()

    def delete_selected(self) -> None:
        projects = self.selected_projects()
        if not projects:
            return
        reply = QMessageBox.question(
            self, "确认删除", f"从列表移除 {len(projects)} 个项目？（不删除磁盘文件）"
        )
        if reply != QMessageBox.Yes:
            return
        for p in projects:
            self.store.remove_project(p)
        self.projects_changed.emit()
        self.refresh()

    def move_selected_to(self, category: str) -> None:
        for p in self.selected_projects():
            self.store.move_project_to_category(p, category)
        self.projects_changed.emit()
        self.refresh()
