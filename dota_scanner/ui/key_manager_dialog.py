from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from dota_scanner.models import AppConfig, KeySlotSnapshot


class KeyManagerDialog(QDialog):
    """Окно настройки Steam API Key, пула токенов Lolz и параметров кэша."""

    def __init__(
        self,
        config: AppConfig,
        snapshots: list[KeySlotSnapshot] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Ключи API и настройки парсера")
        self.resize(700, 580)
        self._base_config = config
        self._snapshots = snapshots or []
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        steam_row = QHBoxLayout()
        self.steam_key_input = QLineEdit(self._base_config.steam_api_key)
        self.steam_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.steam_key_input.setPlaceholderText("Вставьте ваш STEAM_API_KEY")
        self.toggle_steam_btn = QPushButton("Показать")
        self.toggle_steam_btn.setCheckable(True)
        self.toggle_steam_btn.toggled.connect(self._toggle_steam_visibility)
        steam_row.addWidget(self.steam_key_input)
        steam_row.addWidget(self.toggle_steam_btn)
        form.addRow("Steam Web API Key:", steam_row)

        self.dota_only_cb = QCheckBox("Оценивать только инвентарь Dota 2 (app_id=570)")
        self.dota_only_cb.setChecked(self._base_config.dota_only_inventory)
        form.addRow("Режим Lolz API:", self.dota_only_cb)

        self.cache_ttl_hours = QSpinBox()
        self.cache_ttl_hours.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.cache_ttl_hours.setRange(1, 720)
        self.cache_ttl_hours.setValue(max(1, self._base_config.cache_ttl_seconds // 3600))
        self.cache_ttl_hours.setSuffix(" ч")
        form.addRow("Время жизни кэша (SQLite):", self.cache_ttl_hours)

        root.addLayout(form)

        tokens_header = QHBoxLayout()
        tokens_label = QLabel("Токены Lolz API (по одному на строку):")
        self.capacity_label = QLabel()
        self.capacity_label.setObjectName("BadgeLabel")
        tokens_header.addWidget(tokens_label)
        tokens_header.addStretch()
        tokens_header.addWidget(self.capacity_label)
        root.addLayout(tokens_header)

        self.tokens_edit = QPlainTextEdit()
        self.tokens_edit.setPlaceholderText(
            "token_1\ntoken_2\ntoken_3\n(Каждый токен даёт до 20 запросов/мин)"
        )
        self.tokens_edit.setPlainText("\n".join(self._base_config.lolz_tokens))
        self.tokens_edit.setMinimumHeight(130)
        self.tokens_edit.textChanged.connect(self._update_capacity_badge)
        root.addWidget(self.tokens_edit)

        self._update_capacity_badge()

        if self._snapshots:
            status_lbl = QLabel("Текущее состояние пула ключей:")
            root.addWidget(status_lbl)

            table = QTableWidget(len(self._snapshots), 4)
            table.setHorizontalHeaderLabels(
                ["Токен", "Статус", "Запросов", "Ошибок / Причина"]
            )
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            table.verticalHeader().setVisible(False)
            table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

            for row_idx, snap in enumerate(self._snapshots):
                status_text = (
                    f"Cooldown {snap.cooldown_remaining:.1f}с"
                    if snap.is_active and snap.cooldown_remaining > 0
                    else ("Активен" if snap.is_active else "Отключён")
                )
                err_text = (
                    f"{snap.errors_count} ({snap.last_error})"
                    if snap.last_error
                    else str(snap.errors_count)
                )
                table.setItem(row_idx, 0, QTableWidgetItem(snap.masked_token))
                table.setItem(row_idx, 1, QTableWidgetItem(status_text))
                table.setItem(row_idx, 2, QTableWidgetItem(str(snap.requests_made)))
                table.setItem(row_idx, 3, QTableWidgetItem(err_text))

            table.setMinimumHeight(140)
            table.setMaximumHeight(200)
            root.addWidget(table)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        save_btn = buttons.button(QDialogButtonBox.StandardButton.Save)
        save_btn.setText("Сохранить")
        save_btn.setObjectName("PrimaryButton")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def _toggle_steam_visibility(self, checked: bool) -> None:
        self.steam_key_input.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self.toggle_steam_btn.setText("Скрыть" if checked else "Показать")

    def _parse_tokens(self) -> list[str]:
        lines = self.tokens_edit.toPlainText().replace(",", "\n").splitlines()
        return list(dict.fromkeys(line.strip() for line in lines if line.strip()))

    def _update_capacity_badge(self) -> None:
        count = len(self._parse_tokens())
        rpm = count * 20
        self.capacity_label.setText(f"Ключей: {count} · ~{rpm} запр/мин")

    def build_config(self) -> AppConfig:
        return AppConfig(
            steam_api_key=self.steam_key_input.text().strip(),
            lolz_tokens=self._parse_tokens(),
            min_value_usd=self._base_config.min_value_usd,
            only_ranked=self._base_config.only_ranked,
            require_open_opponent=self._base_config.require_open_opponent,
            dota_only_inventory=self.dota_only_cb.isChecked(),
            opponent_strategy=self._base_config.opponent_strategy,
            cache_ttl_seconds=self.cache_ttl_hours.value() * 3600,
            lolz_cooldown_seconds=self._base_config.lolz_cooldown_seconds,
            app_id=self._base_config.app_id,
        )
