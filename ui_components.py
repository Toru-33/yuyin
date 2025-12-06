# -*- coding: utf-8 -*-
"""通用界面组件。"""
from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import QColorDialog, QFrame, QHBoxLayout, QLabel, QWidget


class ColorSwatchField(QWidget):
    """点击颜色块即可调色的通用控件。"""

    colorChanged = pyqtSignal(str)

    def __init__(self, title: str = '', initial: str = '#ffffff', parent=None, *, show_title: bool = True):
        super().__init__(parent)
        self._color = QColor(initial)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.label = QLabel(title) if show_title and title else None
        if self.label is not None:
            self.label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            layout.addWidget(self.label)

        self.preview = _ClickableSwatch(self._color, self._pick_color)
        self.preview.setFixedSize(28, 20)
        layout.addWidget(self.preview)

        layout.addStretch()

    def _pick_color(self):
        color = QColorDialog.getColor(self._color, self, '选择颜色')
        if color.isValid():
            self.setColor(color)

    def setColor(self, color):
        self._color = QColor(color)
        self.preview.setColor(self._color)
        self.colorChanged.emit(self._color.name())

    def color(self) -> str:
        return self._color.name()

    def setSwatchSize(self, width: int, height: int = 20) -> None:
        self.preview.setFixedSize(width, height)

    def setTitleVisible(self, visible: bool) -> None:
        if self.label is not None:
            self.label.setVisible(visible)


class _ClickableSwatch(QFrame):
    """内部使用的可点击色块。"""

    def __init__(self, color: QColor, callback):
        super().__init__()
        self._color = color
        self._callback = callback
        self.setFrameStyle(QFrame.Panel | QFrame.Sunken)
        self.setCursor(Qt.PointingHandCursor)
        self._apply_color()

    def setColor(self, color: QColor):
        self._color = QColor(color)
        self._apply_color()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and callable(self._callback):
            self._callback()
        super().mousePressEvent(event)

    def _apply_color(self):
        self.setStyleSheet(f'background-color: {self._color.name()}; border: 1px solid #888;')
