"""Landing screen: a greeting that types itself in, then two choices."""
from __future__ import annotations

from datetime import datetime

from PyQt6.QtCore import (
    QEasingCurve,
    QPropertyAnimation,
    QTimer,
    Qt,
    pyqtSignal,
)
from PyQt6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from medref.core.config import settings
from medref.ui.theme import BORDER, PRIMARY, PRIMARY_SOFT, SURFACE, TEXT, TEXT_MUTED


def greeting_for(now: datetime, name: str) -> str:
    hour = now.hour
    who = f", {name}" if name else ""
    if hour < 5 or hour >= 22:
        return f"Up late{who}?"
    if hour < 12:
        return f"Good morning{who}"
    if hour < 18:
        return f"Good afternoon{who}"
    return f"Good evening{who}"


class ChoiceCard(QFrame):
    """A large clickable card. Disabled cards show a 'coming soon' badge."""

    clicked = pyqtSignal()

    def __init__(
        self,
        title: str,
        subtitle: str,
        icon: str,
        enabled: bool = True,
        badge: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._enabled = enabled
        self.setObjectName("choiceCard")
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor
        )
        # Minimum, not Fixed: the subtitle wraps, so the card must grow to fit it
        # rather than clip the last line.
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._style(hover=False)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 22)
        layout.setSpacing(16)
        # The welcome screen's stretches would otherwise compress the card below
        # the height its wrapped subtitle needs, clipping the last line.
        layout.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)

        icon_label = QLabel(icon)
        icon_label.setStyleSheet(
            f"font-size: 26px; background: {PRIMARY_SOFT if enabled else '#F1F4F3'};"
            f"border-radius: 12px; padding: 8px 10px;"
        )
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(icon_label, 0, Qt.AlignmentFlag.AlignTop)

        text_column = QVBoxLayout()
        text_column.setSpacing(3)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_label = QLabel(title)
        title_label.setStyleSheet(
            f"font-size: 15px; font-weight: 700; background: transparent;"
            f"color: {TEXT if enabled else '#9DAFAC'};"
        )
        title_row.addWidget(title_label)
        if badge:
            badge_label = QLabel(badge)
            badge_label.setStyleSheet(
                "background: #EEF1F0; color: #8A9B98; border-radius: 8px;"
                "padding: 2px 8px; font-size: 11px; font-weight: 600;"
            )
            title_row.addWidget(badge_label)
        title_row.addStretch(1)
        text_column.addLayout(title_row)

        subtitle_label = QLabel(subtitle)
        subtitle_label.setWordWrap(True)
        # A wrapped QLabel only gets the height it needs if the layout is told
        # its height depends on its width; without this the last line is clipped.
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.MinimumExpanding)
        policy.setHeightForWidth(True)
        subtitle_label.setSizePolicy(policy)
        subtitle_label.setStyleSheet(
            f"color: {TEXT_MUTED if enabled else '#AFBEBB'};"
            "background: transparent; font-size: 12.5px;"
        )
        text_column.addWidget(subtitle_label)
        layout.addLayout(text_column, 1)

        arrow = QLabel("→" if enabled else "")
        arrow.setStyleSheet(f"color: {PRIMARY}; font-size: 18px; background: transparent;")
        layout.addWidget(arrow, 0, Qt.AlignmentFlag.AlignVCenter)

    def _style(self, hover: bool) -> None:
        if not self._enabled:
            self.setStyleSheet(
                f"#choiceCard {{ background: #FAFBFB; border: 1px dashed {BORDER};"
                f"border-radius: 14px; }}"
            )
            return
        self.setStyleSheet(
            f"#choiceCard {{ background: {SURFACE};"
            f"border: 1px solid {PRIMARY if hover else BORDER}; border-radius: 14px; }}"
        )

    # -- interaction --
    def enterEvent(self, event) -> None:  # noqa: N802
        if self._enabled:
            self._style(hover=True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._style(hover=False)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if self._enabled and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class WelcomeScreen(QWidget):
    search_chosen = pyqtSignal()

    TYPING_MS = 45

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = ""
        self._typed = 0
        self._build()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(40, 40, 40, 40)
        outer.addStretch(1)

        centre = QVBoxLayout()
        centre.setSpacing(0)
        centre.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        # -- greeting line: spark + typed text --
        line = QHBoxLayout()
        line.setSpacing(14)
        line.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spark = QLabel("✳")
        self.spark.setStyleSheet(
            f"color: {PRIMARY}; font-size: 30px; background: transparent;"
        )
        line.addWidget(self.spark)

        self.greeting = QLabel("")
        self.greeting.setStyleSheet(
            f"font-size: 34px; font-weight: 300; color: {TEXT}; background: transparent;"
        )
        line.addWidget(self.greeting)
        centre.addLayout(line)

        self.subtitle = QLabel("How can I help you today?")
        self.subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle.setStyleSheet(
            f"color: {TEXT_MUTED}; font-size: 15px; background: transparent;"
        )
        centre.addSpacing(14)
        centre.addWidget(self.subtitle)
        centre.addSpacing(34)

        # -- the two choices --
        cards = QVBoxLayout()
        cards.setSpacing(12)
        self.search_card = ChoiceCard(
            "I'm looking for references",
            "Search multiple medical databases and download every free PDF.",
            "🔍",
            enabled=True,
        )
        self.search_card.clicked.connect(self.search_chosen.emit)
        cards.addWidget(self.search_card)

        self.discuss_card = ChoiceCard(
            "I want to discuss references",
            "Ask questions about the papers you have collected.",
            "💬",
            enabled=False,
            badge="Coming soon",
        )
        cards.addWidget(self.discuss_card)

        cards.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        holder = QWidget()
        holder.setMaximumWidth(620)
        holder.setLayout(cards)
        holder.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        centre.addWidget(holder, 0, Qt.AlignmentFlag.AlignHCenter)

        outer.addLayout(centre)
        outer.addStretch(2)

        # Everything below the greeting fades in once typing finishes.
        self._reveal_effect = QGraphicsOpacityEffect(opacity=0.0)
        holder.setGraphicsEffect(self._reveal_effect)
        self._subtitle_effect = QGraphicsOpacityEffect(opacity=0.0)
        self.subtitle.setGraphicsEffect(self._subtitle_effect)

        self._typer = QTimer(self)
        self._typer.timeout.connect(self._type_next)
        self._pulse: QPropertyAnimation | None = None

    # ------------------------------------------------------------------

    def start(self) -> None:
        """(Re)play the intro. Safe to call whenever the screen is shown."""
        self._full_text = greeting_for(datetime.now(), settings.user_name)
        self._typed = 0
        self.greeting.setText("")
        self._subtitle_effect.setOpacity(0.0)
        self._reveal_effect.setOpacity(0.0)
        self._typer.start(self.TYPING_MS)
        self._start_pulse()

    def _type_next(self) -> None:
        self._typed += 1
        self.greeting.setText(self._full_text[: self._typed])
        if self._typed >= len(self._full_text):
            self._typer.stop()
            QTimer.singleShot(120, lambda: self._fade(self._subtitle_effect))
            QTimer.singleShot(300, lambda: self._fade(self._reveal_effect))

    def _fade(self, effect: QGraphicsOpacityEffect) -> None:
        animation = QPropertyAnimation(effect, b"opacity", self)
        animation.setDuration(420)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        effect.animation = animation  # keep a reference alive

    def _start_pulse(self) -> None:
        effect = QGraphicsOpacityEffect(opacity=1.0)
        self.spark.setGraphicsEffect(effect)
        pulse = QPropertyAnimation(effect, b"opacity", self)
        pulse.setDuration(1500)
        pulse.setStartValue(1.0)
        pulse.setKeyValueAt(0.5, 0.45)
        pulse.setEndValue(1.0)
        pulse.setLoopCount(-1)
        pulse.setEasingCurve(QEasingCurve.Type.InOutSine)
        pulse.start()
        self._pulse = pulse
