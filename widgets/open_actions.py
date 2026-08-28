# -*- coding: utf-8 -*-
"""右下角：用 Explorer / Cursor / Visual Studio 打开项目目录。"""

from __future__ import annotations

import os
import shutil
import subprocess
from typing import Optional

from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QFileDialog,
)

from models import Project
from store import DataStore

# pyqc：用 pycreator 打开当前项目目录
PYQC_GUI = r"D:\2606b\cloudtool\pycreator\gui.py"

def _guess_csr() -> str:
    """优先系统 PATH 中的 csr（等价 Win+R 输入 csr）。"""
    for name in ("csr", "cursor"):
        found = shutil.which(name)
        if found:
            return found
    candidates = [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\cursor\Cursor.exe"),
        os.path.expandvars(r"%LOCALAPPDATA%\cursor\Cursor.exe"),
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


def _guess_vs() -> str:
    candidates = [
        r"C:\Program Files\Microsoft Visual Studio\2022\Professional\Common7\IDE\devenv.exe",
        r"C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\devenv.exe",
        r"C:\Program Files\Microsoft Visual Studio\2022\Enterprise\Common7\IDE\devenv.exe",
        r"C:\Program Files (x86)\Microsoft Visual Studio\2019\Professional\Common7\IDE\devenv.exe",
        r"C:\Program Files (x86)\Microsoft Visual Studio\2019\Community\Common7\IDE\devenv.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    return ""


def _find_sln(folder: str) -> Optional[str]:
    """当前目录下的 .sln：优先与文件夹同名，否则取排序后第一个。"""
    try:
        names = [f for f in os.listdir(folder) if f.lower().endswith(".sln")]
    except OSError:
        return None
    if not names:
        return None
    base = os.path.basename(os.path.normpath(folder)).lower()
    for n in names:
        if os.path.splitext(n)[0].lower() == base:
            return os.path.join(folder, n)
    names.sort(key=str.lower)
    return os.path.join(folder, names[0])


class OpenActionsPanel(QWidget):
    project_opened = pyqtSignal()  # last_opened 已更新，需刷新加粗

    def __init__(self, store: DataStore, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.store = store
        self._project: Optional[Project] = None

        # 自动探测空路径（Cursor 优先 csr）
        if not self.store.settings.cursor_path:
            self.store.settings.cursor_path = _guess_csr()
        if not self.store.settings.vs_path:
            self.store.settings.vs_path = _guess_vs()


        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)

        box = QGroupBox("打开方式")
        v = QVBoxLayout(box)

        row = QHBoxLayout()
        self.btn_explorer = QPushButton("资源管理器")
        self.btn_cursor = QPushButton("Cursor")
        self.btn_vs = QPushButton("Visual Studio")
        self.btn_pythonw = QPushButton("pythonw")
        self.btn_pyqc = QPushButton("pyqc")
        self.btn_explorer.clicked.connect(self.open_explorer)
        self.btn_cursor.clicked.connect(self.open_cursor)
        self.btn_vs.clicked.connect(self.open_vs)
        self.btn_pythonw.clicked.connect(self.open_pythonw)
        self.btn_pyqc.clicked.connect(self.open_pyqc)
        row.addWidget(self.btn_explorer)
        row.addWidget(self.btn_cursor)
        row.addWidget(self.btn_vs)
        row.addWidget(self.btn_pythonw)
        row.addWidget(self.btn_pyqc)
        v.addLayout(row)

        form = QFormLayout()
        self.edit_cursor = QLineEdit(self.store.settings.cursor_path)
        self.edit_vs = QLineEdit(self.store.settings.vs_path)
        btn_c = QPushButton("…")
        btn_v = QPushButton("…")
        btn_c.setFixedWidth(28)
        btn_v.setFixedWidth(28)
        btn_c.clicked.connect(lambda: self._browse_exe(self.edit_cursor))
        btn_v.clicked.connect(lambda: self._browse_exe(self.edit_vs))
        self.edit_cursor.editingFinished.connect(self._save_paths)
        self.edit_vs.editingFinished.connect(self._save_paths)

        crow = QHBoxLayout()
        crow.addWidget(self.edit_cursor)
        crow.addWidget(btn_c)
        vrow = QHBoxLayout()
        vrow.addWidget(self.edit_vs)
        vrow.addWidget(btn_v)
        form.addRow("csr/Cursor:", crow)
        form.addRow("VS:", vrow)
        self.edit_cursor.setPlaceholderText("留空则用 PATH 中的 csr")

        v.addLayout(form)

        root.addWidget(box)

    def set_project(self, project: Optional[Project]) -> None:
        self._project = project
        enabled = bool(project and os.path.isdir(project.path))
        self.btn_explorer.setEnabled(enabled)
        self.btn_cursor.setEnabled(enabled)
        self.btn_vs.setEnabled(enabled)
        self.btn_pythonw.setEnabled(enabled)
        self.btn_pyqc.setEnabled(enabled)

    def _save_paths(self) -> None:
        self.store.settings.cursor_path = self.edit_cursor.text().strip()
        self.store.settings.vs_path = self.edit_vs.text().strip()

    def _browse_exe(self, edit: QLineEdit) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "选择可执行文件", edit.text(), "可执行文件 (*.exe);;所有文件 (*.*)"
        )
        if path:
            edit.setText(path)
            self._save_paths()

    def _require_project(self) -> Optional[str]:
        if not self._project or not os.path.isdir(self._project.path):
            QMessageBox.warning(self, "提示", "请先选择有效项目。")
            return None
        self.store.touch_opened(self._project)
        self.project_opened.emit()
        return self._project.path

    def open_explorer(self) -> None:
        path = self._require_project()
        if not path:
            return
        os.startfile(path)  # noqa: S606 — Windows explorer

    def open_cursor(self) -> None:
        path = self._require_project()
        if not path:
            return
        configured = self.edit_cursor.text().strip()
        # 1) 配置了具体可执行文件
        if configured and os.path.isfile(configured):
            subprocess.Popen([configured, path], shell=False)
            return
        # 2) PATH 中的 csr（优先）或 cursor
        for name in ("csr", "cursor"):
            found = shutil.which(name)
            if found:
                subprocess.Popen([found, path], shell=False)
                return
        # 3) 接近 Win+R：由 cmd 解析 csr（含 PATH 里的 .lnk 等）
        check = subprocess.run(
            "where csr",
            shell=True,
            capture_output=True,
            text=True,
        )
        if check.returncode == 0:
            subprocess.Popen(f'csr "{path}"', shell=True)
            return
        QMessageBox.warning(
            self,
            "未找到 csr/Cursor",
            "请确认 PATH 中有 csr（或在下方配置 Cursor.exe）。",
        )

    def open_vs(self) -> None:
        path = self._require_project()
        if not path:
            return
        exe = self.edit_vs.text().strip() or _guess_vs()
        if not exe or not os.path.isfile(exe):
            QMessageBox.warning(self, "未找到 Visual Studio", "请在下方配置 devenv.exe 路径。")
            return
        target = _find_sln(path) or path
        subprocess.Popen([exe, target], shell=False)

    def open_pythonw(self) -> None:
        path = self._require_project()
        if not path:
            return
        main_py = os.path.join(path, "main.py")
        if not os.path.isfile(main_py):
            QMessageBox.warning(self, "提示", "当前目录下没有 main.py。")
            return
        pythonw = shutil.which("pythonw")
        if not pythonw:
            QMessageBox.warning(
                self, "未找到 pythonw", "系统 PATH 中未找到 pythonw.exe。"
            )
            return
        subprocess.Popen([pythonw, main_py], cwd=path, shell=False)

    def open_pyqc(self) -> None:
        path = self._require_project()
        if not path:
            return
        if not os.path.isfile(PYQC_GUI):
            QMessageBox.warning(self, "未找到 pyqc", f"不存在:\n{PYQC_GUI}")
            return
        pythonw = shutil.which("pythonw")
        if not pythonw:
            QMessageBox.warning(
                self, "未找到 pythonw", "系统 PATH 中未找到 pythonw.exe。"
            )
            return
        subprocess.Popen(
            [pythonw, PYQC_GUI, path],
            cwd=os.path.dirname(PYQC_GUI),
            shell=False,
        )
