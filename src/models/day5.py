"""
День 5: аудит операций, анализ рисков и отчёты.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Union

from .base import InvalidOperationError
from .day4 import Transaction, TransactionProcessor, TransactionType


class AuditLevel(Enum):
    INFO = "информация"
    WARNING = "предупреждение"
    ERROR = "ошибка"
    CRITICAL = "критическая"

    @property
    def priority(self) -> int:
        return list(type(self)).index(self)


class RiskLevel(Enum):
    LOW = "низкий"
    MEDIUM = "средний"
    HIGH = "высокий"

    @property
    def priority(self) -> int:
        return list(type(self)).index(self)


@dataclass
class AuditRecord:
    """Одна структурированная запись журнала аудита."""

    timestamp: str
    level: AuditLevel
    event: str
    message: str
    client_id: Optional[str] = None
    tx_id: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "level": self.level.name,
            "event": self.event,
            "message": self.message,
            "client_id": self.client_id,
            "tx_id": self.tx_id,
            "details": self.details,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AuditRecord":
        return cls(
            timestamp=str(data["timestamp"]),
            level=AuditLevel[data["level"]],
            event=str(data["event"]),
            message=str(data["message"]),
            client_id=data.get("client_id"),
            tx_id=data.get("tx_id"),
            details=dict(data.get("details") or {}),
        )


class AuditLog:
    """Журнал аудита: хранение в памяти, файле JSON Lines и фильтрация."""

    def __init__(self, file_path: Optional[Union[str, Path]] = None) -> None:
        self.file_path = Path(file_path) if file_path is not None else None
        self._records: List[AuditRecord] = []
        if self.file_path is not None and self.file_path.exists():
            self._records = self._read_file(self.file_path)

    def log(
        self,
        level: AuditLevel,
        event: str,
        message: str,
        *,
        client_id: Optional[str] = None,
        tx_id: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        timestamp: Optional[datetime] = None,
    ) -> AuditRecord:
        record = AuditRecord(
            timestamp=(timestamp or datetime.now()).isoformat(),
            level=level,
            event=event,
            message=message,
            client_id=client_id,
            tx_id=tx_id,
            details=dict(details or {}),
        )

        if self.file_path is not None:
            self._append_record(self.file_path, record)

        self._records.append(record)
        return record

    def info(self, event: str, message: str, **kwargs: Any) -> AuditRecord:
        return self.log(AuditLevel.INFO, event, message, **kwargs)

    def warning(self, event: str, message: str, **kwargs: Any) -> AuditRecord:
        return self.log(AuditLevel.WARNING, event, message, **kwargs)

    def error(self, event: str, message: str, **kwargs: Any) -> AuditRecord:
        return self.log(AuditLevel.ERROR, event, message, **kwargs)

    def critical(self, event: str, message: str, **kwargs: Any) -> AuditRecord:
        return self.log(AuditLevel.CRITICAL, event, message, **kwargs)

    def all_records(self) -> List[AuditRecord]:
        return list(self._records)

    def filter(
        self,
        *,
        level: Optional[AuditLevel] = None,
        min_level: Optional[AuditLevel] = None,
        client_id: Optional[str] = None,
        tx_id: Optional[str] = None,
        event: Optional[str] = None,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
    ) -> List[AuditRecord]:
        result = []
        for record in self._records:
            if level is not None and record.level != level:
                continue
            if min_level is not None and record.level.priority < min_level.priority:
                continue
            if client_id is not None and record.client_id != client_id:
                continue
            if tx_id is not None and record.tx_id != tx_id:
                continue
            if event is not None and record.event != event:
                continue

            if since is not None or until is not None:
                record_time = datetime.fromisoformat(record.timestamp)
                if since is not None and record_time < since:
                    continue
                if until is not None and record_time > until:
                    continue

            result.append(record)
        return result

    def save_to_file(self, file_path: Optional[Union[str, Path]] = None) -> Path:
        """Полностью сохранить текущие записи журнала в JSON Lines."""
        target = Path(file_path) if file_path is not None else self.file_path
        if target is None:
            raise ValueError("Не указан путь для сохранения журнала")

        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8", newline="\n") as stream:
            for record in self._records:
                stream.write(
                    json.dumps(record.to_dict(), ensure_ascii=False, default=str)
                )
                stream.write("\n")
        return target

    @classmethod
    def load_from_file(cls, file_path: Union[str, Path]) -> "AuditLog":
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Файл аудита не найден: {path}")
        return cls(file_path=path)

    def __len__(self) -> int:
        return len(self._records)

    @staticmethod
    def _append_record(path: Path, record: AuditRecord) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(
                json.dumps(record.to_dict(), ensure_ascii=False, default=str)
            )
            stream.write("\n")

    @staticmethod
    def _read_file(path: Path) -> List[AuditRecord]:
        records = []
        with path.open("r", encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, 1):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"Некорректная запись JSON в строке {line_number}"
                    ) from exc
                records.append(AuditRecord.from_dict(data))
        return records


@dataclass
class RiskAssessment:
    """Результат анализа одной транзакции."""

    level: RiskLevel
    score: int
    reasons: List[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        return self.level == RiskLevel.HIGH

    @property
    def audit_level(self) -> AuditLevel:
        if self.level == RiskLevel.HIGH:
            return AuditLevel.CRITICAL
        if self.level == RiskLevel.MEDIUM:
            return AuditLevel.WARNING
        return AuditLevel.INFO

    def to_dict(self) -> Dict[str, Any]:
        return {
            "risk_level": self.level.name,
            "risk_level_label": self.level.value,
            "risk_score": self.score,
            "reasons": list(self.reasons),
        }


class RiskAnalyzer:
    """Определяет подозрительные операции и уровень их риска."""

    REASON_LARGE_AMOUNT = "крупная сумма"
    REASON_FREQUENT_OPERATIONS = "частые операции"
    REASON_NEW_RECIPIENT = "перевод на новый счёт"
    REASON_NIGHT_OPERATION = "ночная операция"

    def __init__(
        self,
        large_amount_threshold: float = 100_000.0,
        frequent_count: int = 3,
        frequent_window_minutes: float = 10.0,
        night_start_hour: int = 0,
        night_end_hour: int = 5,
        large_amount_weight: int = 3,
        frequent_weight: int = 3,
        new_account_weight: int = 1,
        night_weight: int = 1,
        medium_score: int = 1,
        high_score: int = 3,
        exchange_rates: Optional[Dict[str, float]] = None,
    ) -> None:
        if large_amount_threshold <= 0:
            raise ValueError("Порог крупной суммы должен быть больше нуля")
        if frequent_count < 1:
            raise ValueError("Количество частых операций должно быть не меньше одной")
        if frequent_window_minutes <= 0:
            raise ValueError("Окно частых операций должно быть больше нуля")
        if not 0 <= night_start_hour < night_end_hour <= 24:
            raise ValueError("Некорректный интервал ночного времени")
        if medium_score < 1 or high_score <= medium_score:
            raise ValueError("Порог высокого риска должен быть больше среднего")
        for name, weight in (
            ("large_amount_weight", large_amount_weight),
            ("frequent_weight", frequent_weight),
            ("new_account_weight", new_account_weight),
            ("night_weight", night_weight),
        ):
            if weight < 0:
                raise ValueError(f"Вес {name} не может быть отрицательным")

        self.large_amount_threshold = large_amount_threshold
        self.frequent_count = frequent_count
        self.frequent_window_minutes = frequent_window_minutes
        self.night_start_hour = night_start_hour
        self.night_end_hour = night_end_hour
        self.large_amount_weight = large_amount_weight
        self.frequent_weight = frequent_weight
        self.new_account_weight = new_account_weight
        self.night_weight = night_weight
        self.medium_score = medium_score
        self.high_score = high_score
        self.exchange_rates = dict(
            TransactionProcessor.EXCHANGE_RATES
            if exchange_rates is None
            else exchange_rates
        )

        self._known_recipients: Set[str] = set()
        self._recent_operations: Dict[str, List[datetime]] = {}
        self._assessments: Dict[str, RiskAssessment] = {}

    def assess(
        self,
        tx: Transaction,
        at: Optional[datetime] = None,
    ) -> RiskAssessment:
        """
        Оценить транзакцию.

        Повторный вызов для той же tx_id возвращает сохранённый результат
        и не учитывает повторную попытку в частоте операций.
        """
        cached = self._assessments.get(tx.tx_id)
        if cached is not None:
            return cached

        timestamp = at if at is not None else tx.created_at
        score = 0
        reasons: List[str] = []

        amount_in_rub = self._to_rub(tx.amount, tx.currency)
        if amount_in_rub >= self.large_amount_threshold:
            reasons.append(self.REASON_LARGE_AMOUNT)
            score += self.large_amount_weight

        account_id = tx.sender_id or tx.recipient_id
        recent_times: List[datetime] = []
        if account_id is not None:
            cutoff = timestamp - timedelta(minutes=self.frequent_window_minutes)
            recent_times = [
                moment
                for moment in self._recent_operations.get(account_id, [])
                if cutoff <= moment <= timestamp
            ]
            if len(recent_times) + 1 >= self.frequent_count:
                reasons.append(self.REASON_FREQUENT_OPERATIONS)
                score += self.frequent_weight

        is_transfer = tx.tx_type in (
            TransactionType.TRANSFER,
            TransactionType.EXTERNAL,
        )
        is_new_recipient = bool(
            is_transfer
            and tx.recipient_id is not None
            and tx.recipient_id not in self._known_recipients
        )
        if is_new_recipient:
            reasons.append(self.REASON_NEW_RECIPIENT)
            score += self.new_account_weight

        if self.night_start_hour <= timestamp.hour < self.night_end_hour:
            reasons.append(self.REASON_NIGHT_OPERATION)
            score += self.night_weight

        if score >= self.high_score:
            level = RiskLevel.HIGH
        elif score >= self.medium_score:
            level = RiskLevel.MEDIUM
        else:
            level = RiskLevel.LOW

        assessment = RiskAssessment(level=level, score=score, reasons=reasons)
        self._assessments[tx.tx_id] = assessment

        if account_id is not None:
            recent_times.append(timestamp)
            self._recent_operations[account_id] = recent_times

        if is_new_recipient:
            self._known_recipients.add(tx.recipient_id)

        return assessment

    def _to_rub(self, amount: float, currency: str) -> float:
        rate = self.exchange_rates.get(currency.upper())
        if rate is None:
            raise InvalidOperationError(f"Неподдерживаемая валюта: {currency}")
        return amount * rate


class AuditReporter:
    """Формирует отчёты по единому журналу аудита."""

    def __init__(self, audit_log: AuditLog) -> None:
        self.audit_log = audit_log

    def suspicious_operations(self) -> List[AuditRecord]:
        suspicious_levels = {RiskLevel.MEDIUM.name, RiskLevel.HIGH.name}
        return [
            record
            for record in self.audit_log.all_records()
            if record.event == "risk_assessment"
            and record.details.get("risk_level") in suspicious_levels
        ]

    def client_risk_profile(self, client_id: str) -> Dict[str, Any]:
        records = [
            record
            for record in self.audit_log.all_records()
            if record.event == "risk_assessment"
            and record.client_id == client_id
        ]

        risk_counts = {level.name: 0 for level in RiskLevel}
        reason_counts: Dict[str, int] = {}
        highest: Optional[RiskLevel] = None

        for record in records:
            try:
                level = RiskLevel[record.details.get("risk_level")]
            except KeyError:
                continue

            risk_counts[level.name] += 1
            if highest is None or level.priority > highest.priority:
                highest = level

            for reason in record.details.get("reasons", []):
                reason_counts[reason] = reason_counts.get(reason, 0) + 1

        return {
            "client_id": client_id,
            "operations_checked": len(records),
            "suspicious_count": (
                risk_counts[RiskLevel.MEDIUM.name]
                + risk_counts[RiskLevel.HIGH.name]
            ),
            "risk_counts": risk_counts,
            "highest_risk": highest.name if highest is not None else None,
            "reason_counts": reason_counts,
        }

    def error_statistics(self) -> Dict[str, Any]:
        """Статистика записей уровней ERROR и CRITICAL."""
        error_records = [
            record
            for record in self.audit_log.all_records()
            if record.level in (AuditLevel.ERROR, AuditLevel.CRITICAL)
        ]

        by_level = {AuditLevel.ERROR.name: 0, AuditLevel.CRITICAL.name: 0}
        by_event: Dict[str, int] = {}
        by_reason: Dict[str, int] = {}

        for record in error_records:
            by_level[record.level.name] += 1
            by_event[record.event] = by_event.get(record.event, 0) + 1

            reason = str(record.details.get("error") or record.message)
            by_reason[reason] = by_reason.get(reason, 0) + 1

        return {
            "total": len(error_records),
            "by_level": by_level,
            "by_event": by_event,
            "by_reason": by_reason,
        }
