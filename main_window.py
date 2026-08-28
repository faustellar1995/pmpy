# -*- coding: utf-8 -*-
"""主窗口：三栏布局 + 持久化 + 导入导出。"""

from __future__ import annotations

from typing import Optional

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import (
    QAction,
    QFileDialog,
    QMainWindow,
    QMessageBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from models import Project
from store import DataStore
from widgets import CategoryPanel, FileTreePanel, OpenActionsPanel, ProjectPanel


class MainWindow(QMainWindow):
    def __init__(self, store: Optional[DataStore] = None) -> None:
        super().__init__()
        self.store = store or DataStore()
        self.store.load()

        self.setWindowTitle("pmpy — 项目管理")
        self.resize(1100, 700)

        self._build_ui()
        self._build_menu()
        self._restore_ui_state()
        self._wire()

        self.category_panel.refresh()
        self.project_panel.refresh()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(4, 4, 4, 4)

        self.main_splitter = QSplitter(Qt.Horizontal)

        self.category_panel = CategoryPanel(self.store)
        self.category_panel.setMinimumWidth(140)
        self.main_splitter.addWidget(self.category_panel)

        self.project_panel = ProjectPanel(self.store)
        self.project_panel.setMinimumWidth(200)
        self.main_splitter.addWidget(self.project_panel)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        self.right_splitter = QSplitter(Qt.Vertical)

        self.file_tree = FileTreePanel()
        self.open_actions = OpenActionsPanel(self.store)
        self.right_splitter.addWidget(self.file_tree)
        self.right_splitter.addWidget(self.open_actions)
        self.right_splitter.setStretchFactor(0, 3)
        self.right_splitter.setStretchFactor(1, 1)

        right_layout.addWidget(self.right_splitter)
        self.main_splitter.addWidget(right)

        self.main_splitter.setStretchFactor(0, 1)
        self.main_splitter.setStretchFactor(1, 2)
        self.main_splitter.setStretchFactor(2, 3)

        root.addWidget(self.main_splitter)

        # Ctrl+B 折叠左侧
        act = QAction(self)
        act.setShortcut(QKeySequence("Ctrl+B"))
        act.triggered.connect(self.toggle_left_panel)
        self.addAction(act)

        del_act = QAction(self)
        del_act.setShortcut(QKeySequence.Delete)
        del_act.triggered.connect(self.project_panel.delete_selected)
        self.addAction(del_act)

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("文件")
        file_menu.addAction("导入…", self.import_data)
        file_menu.addAction("导出…", self.export_data)
        file_menu.addSeparator()
        file_menu.addAction("保存", self.save_now)
        file_menu.addAction("退出", self.close)

        view_menu = self.menuBar().addMenu("视图")
        self.act_toggle_left = view_menu.addAction("显示/隐藏分类栏 (Ctrl+B)")
        self.act_toggle_left.triggered.connect(self.toggle_left_panel)

        help_menu = self.menuBar().addMenu("帮助")
        help_menu.addAction("关于", self._about)

    def _wire(self) -> None:
        self.category_panel.selection_changed.connect(self._on_category_filter)
        self.category_panel.categories_changed.connect(self._on_categories_changed)
        self.project_panel.project_selected.connect(self._on_project_selected)
        self.project_panel.projects_changed.connect(self._on_projects_changed)
        self.open_actions.project_opened.connect(self.project_panel.refresh)

    def _on_category_filter(self) -> None:
        self.project_panel.set_category_filter(self.category_panel.selected_filter())

    def _on_categories_changed(self) -> None:
        self.category_panel.refresh()
        self.project_panel.refresh()

    def _on_projects_changed(self) -> None:
        self.category_panel.refresh()
        # 打开动作可能 touch_opened，刷新加粗
        self.project_panel.refresh()

    def _on_project_selected(self, project: Optional[Project]) -> None:
        self.file_tree.set_project(project)
        self.open_actions.set_project(project)

    def toggle_left_panel(self) -> None:
        visible = not self.category_panel.isVisible()
        self.category_panel.setVisible(visible)
        self.store.settings.left_visible = visible

    def save_now(self) -> None:
        self._capture_ui_state()
        self.store.save()
        self.statusBar().showMessage("已保存", 2000)

    def import_data(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "导入项目数据", "", "JSON (*.json);;所有文件 (*.*)"
        )
        if not path:
            return
        try:
            added, skipped = self.store.import_from(path, merge=True)
            self.category_panel.refresh()
            self.project_panel.refresh()
            QMessageBox.information(
                self, "导入完成", f"新增 {added} 个，跳过/合并 {skipped} 个。"
            )
        except Exception as e:
            QMessageBox.critical(self, "导入失败", str(e))

    def export_data(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "导出项目数据", "pmpy-export.json", "JSON (*.json)"
        )
        if not path:
            return
        try:
            self.store.export_to(path)
            self.statusBar().showMessage(f"已导出: {path}", 3000)
        except Exception as e:
            QMessageBox.critical(self, "导出失败", str(e))

    def _about(self) -> None:
        QMessageBox.about(
            self,
            "关于 pmpy",
            "基于 PyQt5 的自用项目管理工具。\n"
            f"数据文件: {self.store.path}",
        )

    def _capture_ui_state(self) -> None:
        self.store.settings.left_visible = self.category_panel.isVisible()
        self.store.settings.splitter_sizes = self.main_splitter.sizes()
        self.store.settings.right_splitter_sizes = self.right_splitter.sizes()
        self.store.settings.geometry = bytes(self.saveGeometry())
        self.store.settings.window_state = bytes(self.saveState())
        self.open_actions._save_paths()

    def _restore_ui_state(self) -> None:
        s = self.store.settings
        if s.geometry:
            self.restoreGeometry(s.geometry)
        if s.window_state:
            self.restoreState(s.window_state)
        if s.splitter_sizes:
            self.main_splitter.setSizes(s.splitter_sizes)
        if s.right_splitter_sizes:
            self.right_splitter.setSizes(s.right_splitter_sizes)
        self.category_panel.setVisible(s.left_visible)

    def closeEvent(self, event) -> None:
        try:
            self._capture_ui_state()
            self.store.save()
        except Exception as e:
            QMessageBox.warning(self, "保存失败", str(e))
        event.accept()
