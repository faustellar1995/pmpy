# -*- coding: utf-8 -*-
"""pmpy 入口。"""

from __future__ import annotations

import sys
import os

# 保证以脚本运行时能找到包内模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PyQt5.QtWidgets import QApplication

from main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("pmpy")
    app.setOrganizationName("pmpy")
    win = MainWindow()
    win.show()
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
