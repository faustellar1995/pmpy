# -*- coding: utf-8 -*-
"""左侧 Category 面板：复选框筛选 + All + CRUD。"""

from __future__ import annotations

from typing import List, Optional, Set

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QDragEnterEvent, QDropEvent
from PyQt5.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from models import UNCATEGORIZED
from store import DataStore


class CategoryListWidget(QListWidget):
    """接受从中间列拖来的 Project，归属到对应分类。"""

    project_dropped = pyqtSignal(str, str)  # path, category_name

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setDragDropMode(QListWidget.DropOnly)
        self.setDefaultDropAction(Qt.MoveAction)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasFormat("application/x-pmpy-project"):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasFormat("application/x-pmpy-project"):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        item = self.itemAt(event.pos())
        if not item:
            event.ignore()
            return
        cat = item.data(Qt.UserRole)
        if not cat or cat == "__ALL__":
            event.ignore()
            return
        raw = bytes(event.mimeData().data("application/x-pmpy-project")).decode("utf-8")
        for path in raw.split("\n"):
            path = path.strip()
            if path:
                self.project_dropped.emit(path, cat)
        event.acceptProposedAction()


class CategoryPanel(QWidget):
    selection_changed = pyqtSignal()  # 筛选条件变化
    categories_changed = pyqtSignal()

    def __init__(self, store: DataStore, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.store = store
        self._all_mode = True
        self._checked: Set[str] = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.btn_all = QPushButton("All")
        self.btn_all.setCheckable(True)
        self.btn_all.setChecked(True)
        self.btn_all.clicked.connect(self._on_all_clicked)
        layout.addWidget(self.btn_all)

        self.list = CategoryListWidget()
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._context_menu)
        self.list.itemChanged.connect(self._on_item_changed)
        self.list.project_dropped.connect(self._on_project_dropped)
        layout.addWidget(self.list, 1)

        row = QHBoxLayout()
        self.btn_add = QPushButton("添加")
        self.btn_rename = QPushButton("重命名")
        self.btn_del = QPushButton("删除")
        self.btn_add.clicked.connect(self.add_category)
        self.btn_rename.clicked.connect(self.rename_selected)
        self.btn_del.clicked.connect(self.delete_selected)
        row.addWidget(self.btn_add)
        row.addWidget(self.btn_rename)
        row.addWidget(self.btn_del)
        layout.addLayout(row)

        self.refresh()

    def refresh(self) -> None:
        self.list.blockSignals(True)
        self.list.clear()
        names = [UNCATEGORIZED] + list(self.store.category_order)
        for name in names:
            item = QListWidgetItem(name)
            item.setFlags(
                Qt.ItemIsEnabled
                | Qt.ItemIsSelectable
                | Qt.ItemIsUserCheckable
                | Qt.ItemIsDropEnabled
            )
            item.setData(Qt.UserRole, name)
            if self._all_mode:
                item.setCheckState(Qt.Unchecked)
            else:
                item.setCheckState(
                    Qt.Checked if name in self._checked else Qt.Unchecked
                )
            self.list.addItem(item)
        self.list.blockSignals(False)
        self.btn_all.setChecked(self._all_mode)

    def selected_filter(self) -> Optional[Set[str]]:
        """None 表示 All；否则为勾选的 category 名集合。"""
        if self._all_mode:
            return None
        return set(self._checked)

    def _on_all_clicked(self) -> None:
        self._all_mode = True
        self._checked.clear()
        self.refresh()
        self.selection_changed.emit()

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        name = item.data(Qt.UserRole)
        if not name:
            return
        if item.checkState() == Qt.Checked:
            self._checked.add(name)
            self._all_mode = False
            self.btn_all.setChecked(False)
        else:
            self._checked.discard(name)
            if not self._checked:
                self._all_mode = True
                self.btn_all.setChecked(True)
        self.selection_changed.emit()

    def _current_category(self) -> Optional[str]:
        item = self.list.currentItem()
        if not item:
            return None
        return item.data(Qt.UserRole)

    def _context_menu(self, pos) -> None:
        menu = QMenu(self)
        menu.addAction("添加分类", self.add_category)
        menu.addAction("重命名", self.rename_selected)
        menu.addAction("删除", self.delete_selected)
        menu.exec_(self.list.mapToGlobal(pos))

    def add_category(self) -> None:
        name, ok = QInputDialog.getText(self, "添加分类", "分类名:")
        if not ok or not name.strip():
            return
        if not self.store.add_category(name.strip()):
            QMessageBox.warning(self, "失败", "分类名无效或已存在。")
            return
        self.categories_changed.emit()
        self.refresh()

    def rename_selected(self) -> None:
        old = self._current_category()
        if not old or old == UNCATEGORIZED:
            QMessageBox.information(self, "提示", "无法重命名 UnCategorized。")
            return
        new, ok = QInputDialog.getText(self, "重命名分类", "新名称:", text=old)
        if not ok or not new.strip():
            return
        if not self.store.rename_category(old, new.strip()):
            QMessageBox.warning(self, "失败", "重命名失败（名称冲突或非法）。")
            return
        if old in self._checked:
            self._checked.discard(old)
            self._checked.add(new.strip())
        self.categories_changed.emit()
        self.refresh()
        self.selection_changed.emit()

    def delete_selected(self) -> None:
        name = self._current_category()
        if not name or name == UNCATEGORIZED:
            QMessageBox.information(self, "提示", "无法删除 UnCategorized。")
            return
        reply = QMessageBox.question(
            self,
            "确认删除",
            f"删除分类「{name}」？其中的项目将移入 UnCategorized。",
        )
        if reply != QMessageBox.Yes:
            return
        self.store.remove_category(name)
        self._checked.discard(name)
        self.categories_changed.emit()
        self.refresh()
        self.selection_changed.emit()

    def _on_project_dropped(self, path: str, category: str) -> None:
        p = self.store.find_by_path(path)
        if not p:
            return
        self.store.move_project_to_category(p, category)
        self.categories_changed.emit()
        self.selection_changed.emit()
