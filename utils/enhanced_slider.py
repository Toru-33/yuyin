"""Reusable enhanced slider widget used across multiple windows."""
from __future__ import annotations

from PyQt5.QtCore import Qt, QEvent, pyqtSignal
from PyQt5.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QPushButton,
    QSlider,
    QLabel,
    QInputDialog,
    QStyle,
)


class EnhancedSlider(QWidget):
    """Slider with arrow buttons and inline value editing."""

    valueChanged = pyqtSignal(int)

    def __init__(
        self,
        minimum: int = 0,
        maximum: int = 100,
        value: int = 50,
        step: int = 5,
        suffix: str = "%",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.minimum = minimum
        self.maximum = maximum
        self.step = step
        self.suffix = suffix
        self.current_value = value

        self._setup_ui()

    # ------------------------------------------------------------------
    def _setup_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        self.decrease_btn = QPushButton()
        self.decrease_btn.setIcon(self.style().standardIcon(QStyle.SP_ArrowLeft))
        self.decrease_btn.setFixedSize(24, 24)
        self.decrease_btn.setToolTip(f"减少 {self.step}{self.suffix}")
        self.decrease_btn.clicked.connect(self.decreaseValue)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(self.minimum, self.maximum)
        self.slider.setValue(self.current_value)
        self.slider.valueChanged.connect(self.onSliderChanged)

        self.increase_btn = QPushButton()
        self.increase_btn.setIcon(self.style().standardIcon(QStyle.SP_ArrowRight))
        self.increase_btn.setFixedSize(24, 24)
        self.increase_btn.setToolTip(f"增加 {self.step}{self.suffix}")
        self.increase_btn.clicked.connect(self.increaseValue)

        self.value_label = QLabel(f"{self.current_value}{self.suffix}")
        self.value_label.setFixedWidth(50)
        self.value_label.setAlignment(Qt.AlignCenter)
        self.value_label.setStyleSheet("font-weight: bold; color: #0078D7; font-size: 12px;")
        self.value_label.setToolTip("双击输入自定义数值")
        self.value_label.installEventFilter(self)

        layout.addWidget(self.decrease_btn)
        layout.addWidget(self.slider, 1)
        layout.addWidget(self.increase_btn)
        layout.addWidget(self.value_label)

    # ------------------------------------------------------------------
    def eventFilter(self, obj, event):  # type: ignore[override]
        if obj == self.value_label and event.type() == QEvent.MouseButtonDblClick:
            self.openInputDialog()
            return True
        return super().eventFilter(obj, event)

    def openInputDialog(self) -> None:
        value, ok = QInputDialog.getInt(
            self,
            "输入数值",
            f"请输入数值 ({self.minimum}-{self.maximum}):",
            self.current_value,
            self.minimum,
            self.maximum,
        )
        if ok:
            self.setValue(value)

    # ------------------------------------------------------------------
    def decreaseValue(self) -> None:
        self.setValue(max(self.minimum, self.current_value - self.step))

    def increaseValue(self) -> None:
        self.setValue(min(self.maximum, self.current_value + self.step))

    def onSliderChanged(self, value: int) -> None:
        self.setValue(value)

    def setValue(self, value: int) -> None:
        bounded_value = max(self.minimum, min(self.maximum, value))
        if bounded_value == self.current_value:
            self.slider.setValue(bounded_value)
            return
        self.current_value = bounded_value
        self.slider.blockSignals(True)
        self.slider.setValue(bounded_value)
        self.slider.blockSignals(False)
        self.value_label.setText(f"{bounded_value}{self.suffix}")
        self.valueChanged.emit(bounded_value)

    def value(self) -> int:
        return self.current_value
