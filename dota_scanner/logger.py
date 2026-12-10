from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


class ScannerLogger:
    """Потокобезопасный логгер с записью в файл (с ротацией) и выводом в консоль."""

    def __init__(
        self,
        log_path: str | Path = "logs/scanner.log",
        max_bytes: int = 5 * 1024 * 1024,
        backup_count: int = 5,
        console_output: bool = True,
    ) -> None:
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

        logger_name = f"dota_scanner.{id(self)}"
        self._logger = logging.getLogger(logger_name)
        self._logger.setLevel(logging.INFO)
        self._logger.propagate = False

        formatter = logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        self._file_handler = RotatingFileHandler(
            filename=self.log_path,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        self._file_handler.setFormatter(formatter)
        self._logger.addHandler(self._file_handler)

        self._stream_handler: logging.Handler | None = None
        if console_output:
            self._stream_handler = logging.StreamHandler()
            self._stream_handler.setFormatter(formatter)
            self._logger.addHandler(self._stream_handler)

    def log(self, level: str, message: str) -> None:
        normalized = level.strip().upper()
        if normalized == "ERROR":
            self._logger.error(message)
        elif normalized in ("WARN", "WARNING"):
            self._logger.warning(message)
        else:
            self._logger.info(message)

    def close(self) -> None:
        for handler in list(self._logger.handlers):
            handler.flush()
            handler.close()
            self._logger.removeHandler(handler)
