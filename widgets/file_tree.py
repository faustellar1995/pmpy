# -*- coding: utf-8 -*-
"""右侧文件树：默认只展开一级；双击打开（.py 用 pythonw）。"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Optional

from PyQt5.QtCore import QDir, Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QFileSystemModel,
    QLabel,
    QMessageBox,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from models import Project


class FileTreePanel(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._project: Optional[Project] = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.title = QLabel("未选择项目")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)

        self.model = QFileSystemModel()
        self.model.setRootPath("")
        self.model.setFilter(QDir.AllEntries | QDir.NoDotAndDotDot | QDir.AllDirs)
        self.tree = QTreeView()
        self.tree.setModel(self.model)
        self.tree.setAnimated(False)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.AscendingOrder)
        # 默认只显示名称列
        for col in range(1, 4):
            self.tree.hideColumn(col)
        self.tree.doubleClicked.connect(self._on_double_click)
        layout.addWidget(self.tree, 1)

    def set_project(self, project: Optional[Project]) -> None:
        self._project = project
        if not project or not os.path.isdir(project.path):
            self.title.setText("未选择项目" if not project else f"{project.name}（路径无效）")
            self.tree.setRootIndex(self.model.index(""))
            return
        self.title.setText(f"{project.name}\n{project.path}")
        root = self.model.setRootPath(project.path)
        self.tree.setRootIndex(root)
        # 默认只显示一级：折叠所有子节点
        self.tree.collapseAll()

    def _on_double_click(self, index) -> None:
        path = self.model.filePath(index)
        if not os.path.isfile(path):
            return
        if path.lower().endswith(".py"):
            pythonw = shutil.which("pythonw")
            if not pythonw:
                QMessageBox.warning(
                    self, "未找到 pythonw", "系统 PATH 中未找到 pythonw.exe。"
                )
                return
            subprocess.Popen(
                [pythonw, path],
                cwd=os.path.dirname(path) or None,
                shell=False,
            )
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))
