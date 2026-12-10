from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any

from dota_scanner.clients import create_lolz_session
from dota_scanner.constants import (
    DEFAULT_LOLZ_COOLDOWN_SEC,
    DEFAULT_RATE_LIMIT_PENALTY_SEC,
)
from dota_scanner.models import KeySlotSnapshot


def mask_token(token: str) -> str:
    cleaned = token.strip()
    if len(cleaned) <= 8:
        return "*" * len(cleaned)
    return f"{cleaned[:4]}...{cleaned[-4:]}"


@dataclass
class ApiKeySlot:
    """Слот одного токена Lolz API со своей HTTP-сессией и таймером кулдауна."""

    token: str
    session: Any = field(default_factory=create_lolz_session)
    last_started_at: float = 0.0
    next_available_at: float = 0.0
    is_active: bool = True
    in_use: bool = False
    requests_made: int = 0
    errors_count: int = 0
    last_error: str = ""

    @property
    def masked_token(self) -> str:
        return mask_token(self.token)

    def to_snapshot(self, now: float | None = None) -> KeySlotSnapshot:
        current = time.monotonic() if now is None else now
        cooldown_remaining = max(0.0, self.next_available_at - current)
        return KeySlotSnapshot(
            masked_token=self.masked_token,
            is_active=self.is_active,
            cooldown_remaining=cooldown_remaining,
            requests_made=self.requests_made,
            errors_count=self.errors_count,
            last_error=self.last_error,
        )


class LolzKeyPool:
    """Потокобезопасный пул токенов Lolz API с соблюдением лимита 1 запрос / 3.1 сек."""

    def __init__(
        self,
        tokens: list[str],
        cooldown_seconds: float = DEFAULT_LOLZ_COOLDOWN_SEC,
        rate_limit_penalty_sec: float = DEFAULT_RATE_LIMIT_PENALTY_SEC,
    ) -> None:
        self._cooldown_seconds = float(cooldown_seconds)
        self._rate_limit_penalty_sec = float(rate_limit_penalty_sec)
        self._condition = threading.Condition()
        self._slots: list[ApiKeySlot] = []
        self.update_tokens(tokens)

    def update_tokens(self, tokens: list[str]) -> None:
        unique_tokens = list(dict.fromkeys(t.strip() for t in tokens if t.strip()))
        with self._condition:
            for slot in self._slots:
                if not slot.in_use:
                    slot.session.close()
            self._slots = [ApiKeySlot(token=t) for t in unique_tokens]
            self._condition.notify_all()

    @property
    def total_count(self) -> int:
        with self._condition:
            return len(self._slots)

    @property
    def active_count(self) -> int:
        with self._condition:
            return sum(1 for slot in self._slots if slot.is_active)

    def wake_all(self) -> None:
        with self._condition:
            self._condition.notify_all()

    def acquire_slot(
        self,
        stop_event: threading.Event | None = None,
    ) -> ApiKeySlot | None:
        with self._condition:
            while True:
                if stop_event is not None and stop_event.is_set():
                    return None

                active_slots = [slot for slot in self._slots if slot.is_active]
                if not active_slots:
                    return None

                idle_slots = [slot for slot in active_slots if not slot.in_use]
                if idle_slots:
                    candidate = min(idle_slots, key=lambda s: s.next_available_at)
                    now = time.monotonic()
                    if now >= candidate.next_available_at:
                        candidate.in_use = True
                        candidate.last_started_at = now
                        return candidate
                    wait_seconds = min(candidate.next_available_at - now, 0.25)
                else:
                    wait_seconds = 0.2

                self._condition.wait(timeout=wait_seconds)

    def release_slot(
        self,
        slot: ApiKeySlot,
        *,
        delay_seconds: float | None = None,
        rate_limited: bool = False,
        error_message: str | None = None,
    ) -> None:
        with self._condition:
            slot.in_use = False
            slot.is_active = True
            slot.requests_made += 1
            now = time.monotonic()

            if rate_limited:
                slot.errors_count += 1
                slot.last_error = error_message or "HTTP 429 cooldown"
                slot.next_available_at = now + self._rate_limit_penalty_sec
            elif error_message:
                slot.errors_count += 1
                slot.last_error = error_message
                cooldown = (
                    self._cooldown_seconds
                    if delay_seconds is None
                    else float(delay_seconds)
                )
                min_gap = min(0.25, cooldown * 0.1)
                slot.next_available_at = max(
                    slot.last_started_at + max(0.0, cooldown),
                    now + min_gap,
                )
            else:
                cooldown = (
                    self._cooldown_seconds
                    if delay_seconds is None
                    else float(delay_seconds)
                )
                min_gap = min(0.25, cooldown * 0.1)
                slot.next_available_at = max(
                    slot.last_started_at + max(0.0, cooldown),
                    now + min_gap,
                )
                slot.last_error = ""

            self._condition.notify_all()

    def get_snapshots(self) -> list[KeySlotSnapshot]:
        with self._condition:
            now = time.monotonic()
            return [slot.to_snapshot(now) for slot in self._slots]

    def close(self) -> None:
        with self._condition:
            for slot in self._slots:
                slot.session.close()
            self._condition.notify_all()
