"""
День 5. Аудит операций, анализ рисков и отчётность.

Основные классы:
- AuditLevel, RiskLevel — уровни важности и риска;
- AuditRecord — одна запись журнала;
- AuditLog — хранение, фильтрация и сохранение записей;
- RiskAssessment — результат проверки транзакции;
- RiskAnalyzer — расчёт риска по четырём признакам;
- AuditReporter — построение отчётов по журналу.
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


# ============================================================================
# Уровни важности и риска
# ============================================================================

class AuditLevel(Enum):
    """Уровни важности записи аудита: от обычной информации до критики."""

    INFO = "информация"
    WARNING = "предупреждение"
    ERROR = "ошибка"
    CRITICAL = "критическая"

    @property
    def priority(self) -> int:
        # Уровни объявлены по возрастанию важности, поэтому их позиция в Enum
        # подходит для сравнения «не ниже указанного».
        return list(type(self)).index(self)


class RiskLevel(Enum):
    """Уровни риска операции."""

    LOW = "низкий"
    MEDIUM = "средний"
    HIGH = "высокий"

    @property
    def priority(self) -> int:
        return list(type(self)).index(self)


# ============================================================================
# Запись журнала аудита
# ============================================================================

@dataclass
class AuditRecord:
    """Одна структурированная запись журнала.

    details хранит данные конкретного события: например, для оценки риска
    это уровень, баллы и причины. Для ошибки — её текст и номер попытки.
    """

    timestamp: str
    level: AuditLevel
    event: str
    message: str
    client_id: Optional[str] = None
    tx_id: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Превратить запись в словарь, пригодный для JSON."""
        return {
            "timestamp": self.timestamp,
            # Сохраняем имя Enum (INFO, WARNING...), а не русскую подпись:
            # по нему запись легко восстановить при чтении файла.
            "level": self.level.name,
            "event": self.event,
            "message": self.message,
            "client_id": self.client_id,
            "tx_id": self.tx_id,
            "details": self.details,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AuditRecord":
        """Восстановить запись после чтения строки JSON из файла."""
        return cls(
            timestamp=str(data["timestamp"]),
            level=AuditLevel[data["level"]],
            event=str(data["event"]),
            message=str(data["message"]),
            client_id=data.get("client_id"),
            tx_id=data.get("tx_id"),
            details=dict(data.get("details") or {}),
        )


# ============================================================================
# Журнал аудита
# ============================================================================

class AuditLog:
    """Журнал аудита в памяти с необязательной записью в файл JSON Lines.

    Формат JSON Lines: каждая запись — отдельная строка JSON.
    Если file_path передан, новые записи сразу дописываются в файл.
    Если путь не передан, журнал хранится только в памяти.
    """

    def __init__(self, file_path: Optional[Union[str, Path]] = None) -> None:
        self.file_path = Path(file_path) if file_path is not None else None
        self._records: List[AuditRecord] = []

        # Если журнал открывают повторно, продолжаем с уже сохранённых записей.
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
        """Создать запись, сохранить её в файл (если он задан) и в память."""
        record = AuditRecord(
            timestamp=(timestamp or datetime.now()).isoformat(),
            level=level,
            event=event,
            message=message,
            client_id=client_id,
            tx_id=tx_id,
            # Копия защищает запись от последующих изменений исходного словаря.
            details=dict(details or {}),
        )

        # Сначала фиксируем событие на диске.
        # При ошибке записи в файл память не станет содержать «сохранённую»
        # только наполовину запись.
        if self.file_path is not None:
            self._append_record(self.file_path, record)

        self._records.append(record)
        return record

    # Короткие обёртки, чтобы вызывающему коду не нужно было каждый раз
    # передавать уровень явно.
    def info(self, event: str, message: str, **kwargs: Any) -> AuditRecord:
        return self.log(AuditLevel.INFO, event, message, **kwargs)

    def warning(self, event: str, message: str, **kwargs: Any) -> AuditRecord:
        return self.log(AuditLevel.WARNING, event, message, **kwargs)

    def error(self, event: str, message: str, **kwargs: Any) -> AuditRecord:
        return self.log(AuditLevel.ERROR, event, message, **kwargs)

    def critical(self, event: str, message: str, **kwargs: Any) -> AuditRecord:
        return self.log(AuditLevel.CRITICAL, event, message, **kwargs)

    def all_records(self) -> List[AuditRecord]:
        """Вернуть копию списка, чтобы внешний код не менял журнал напрямую."""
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
        """Вернуть записи, которые удовлетворяют всем переданным условиям.

        level       — точное совпадение важности;
        min_level   — важность не ниже указанной;
        client_id   — только события данного клиента;
        tx_id       — только события данной транзакции;
        event       — только события указанного типа;
        since/until — период включительно.
        """
        result = []

        for record in self._records:
            # Проверка важности: точное значение и/или нижняя граница.
            if level is not None and record.level != level:
                continue
            if min_level is not None and record.level.priority < min_level.priority:
                continue

            # Проверка принадлежности события.
            if client_id is not None and record.client_id != client_id:
                continue
            if tx_id is not None and record.tx_id != tx_id:
                continue
            if event is not None and record.event != event:
                continue

            # Время в записи хранится строкой ISO. Для сравнения с границами
            # периода превращаем его обратно в datetime.
            if since is not None or until is not None:
                record_time = datetime.fromisoformat(record.timestamp)
                if since is not None and record_time < since:
                    continue
                if until is not None and record_time > until:
                    continue

            result.append(record)

        return result

    def save_to_file(self, file_path: Optional[Union[str, Path]] = None) -> Path:
        """Полностью перезаписать файл всеми записями из памяти."""
        target = Path(file_path) if file_path is not None else self.file_path
        if target is None:
            raise ValueError("Не указан путь для сохранения журнала")

        target.parent.mkdir(parents=True, exist_ok=True)

        # Режим "w" перезаписывает файл, а не дописывает его.
        with target.open("w", encoding="utf-8", newline="\n") as stream:
            for record in self._records:
                stream.write(
                    json.dumps(record.to_dict(), ensure_ascii=False, default=str)
                )
                stream.write("\n")

        return target

    @classmethod
    def load_from_file(cls, file_path: Union[str, Path]) -> "AuditLog":
        """Создать журнал, связанный с существующим файлом, и прочитать его."""
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"Файл аудита не найден: {path}")
        return cls(file_path=path)

    def __len__(self) -> int:
        return len(self._records)

    # ------------------------------------------------------------------
    # Служебные операции с файлом
    # ------------------------------------------------------------------

    @staticmethod
    def _append_record(path: Path, record: AuditRecord) -> None:
        """Дописать одну запись отдельной строкой JSON."""
        path.parent.mkdir(parents=True, exist_ok=True)

        # "a" — режим добавления в конец файла.
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(
                json.dumps(record.to_dict(), ensure_ascii=False, default=str)
            )
            stream.write("\n")

    @staticmethod
    def _read_file(path: Path) -> List[AuditRecord]:
        """Прочитать JSON Lines и восстановить объекты AuditRecord."""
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


# ============================================================================
# Результат оценки риска
# ============================================================================

@dataclass
class RiskAssessment:
    """Результат проверки одной транзакции анализатором риска."""

    level: RiskLevel
    score: int
    reasons: List[str] = field(default_factory=list)

    @property
    def blocked(self) -> bool:
        """Блокировать ли операцию: только высокий риск опасен."""
        return self.level == RiskLevel.HIGH

    @property
    def audit_level(self) -> AuditLevel:
        """Какой уровень важности использовать для записи об оценке."""
        if self.level == RiskLevel.HIGH:
            return AuditLevel.CRITICAL
        if self.level == RiskLevel.MEDIUM:
            return AuditLevel.WARNING
        return AuditLevel.INFO

    def to_dict(self) -> Dict[str, Any]:
        """Подготовить подробности оценки для поля details в аудите."""
        return {
            "risk_level": self.level.name,
            "risk_level_label": self.level.value,
            "risk_score": self.score,
            "reasons": list(self.reasons),
        }


# ============================================================================
# Анализ риска
# ============================================================================

class RiskAnalyzer:
    """Оценивает транзакции по четырём признакам.

    Правила по умолчанию:
    - крупная сумма: от 100 000 RUB в рублёвом эквиваленте — 3 балла;
    - частые операции: третья операция счёта за 10 минут — 3 балла;
    - перевод на новый счёт — 1 балл;
    - ночная операция с 00:00 до 05:00 — 1 балл.

    Итог: 0 баллов — LOW, 1–2 — MEDIUM, 3 и больше — HIGH.
    """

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
        # Проверяем настройки один раз при создании анализатора,
        # чтобы дальше не работать с заведомо некорректными значениями.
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

        # Копируем словарь курсов: анализатор не должен менять глобальные
        # настройки TransactionProcessor.
        self.exchange_rates = dict(
            TransactionProcessor.EXCHANGE_RATES
            if exchange_rates is None
            else exchange_rates
        )

        # Состояние, накопленное между оценками:
        self._known_recipients: Set[str] = set()
        self._recent_operations: Dict[str, List[datetime]] = {}
        # Кэш: tx_id -> уже готовый результат оценки.
        self._assessments: Dict[str, RiskAssessment] = {}

    def assess(
        self,
        tx: Transaction,
        at: Optional[datetime] = None,
    ) -> RiskAssessment:
        """Оценить транзакцию и вернуть её RiskAssessment.

        Транзакция с уже известным tx_id повторно не учитывается в истории:
        это защищает частоту от увеличения при повторных попытках обработки.
        """
        # Шаг 1. Проверяем кэш — одна транзакция оценивается только один раз.
        cached = self._assessments.get(tx.tx_id)
        if cached is not None:
            return cached

        timestamp = at if at is not None else tx.created_at
        score = 0
        reasons: List[str] = []

        # Шаг 2. Крупная сумма. Для сравнения переводим сумму в рубли.
        if self._is_large_amount(tx):
            reasons.append(self.REASON_LARGE_AMOUNT)
            score += self.large_amount_weight

        # Шаг 3. Частые операции. Считаем и текущую операцию, поэтому + 1.
        account_id = tx.sender_id or tx.recipient_id
        recent_times = self._get_recent_times(account_id, timestamp)
        if account_id is not None and len(recent_times) + 1 >= self.frequent_count:
            reasons.append(self.REASON_FREQUENT_OPERATIONS)
            score += self.frequent_weight

        # Шаг 4. Перевод на счёт, который анализатор ещё не встречал.
        is_new_recipient = self._is_new_recipient(tx)
        if is_new_recipient:
            reasons.append(self.REASON_NEW_RECIPIENT)
            score += self.new_account_weight

        # Шаг 5. Ночное время операции.
        if self._is_night(timestamp):
            reasons.append(self.REASON_NIGHT_OPERATION)
            score += self.night_weight

        # Шаг 6. Превращаем сумму баллов в уровень риска и запоминаем ответ.
        level = self._risk_level_for_score(score)
        assessment = RiskAssessment(level=level, score=score, reasons=reasons)
        self._assessments[tx.tx_id] = assessment

        # Шаг 7. Только теперь добавляем операцию в историю.
        # Она не должна учитываться в собственной проверке частоты.
        if account_id is not None:
            recent_times.append(timestamp)
            self._recent_operations[account_id] = recent_times

        if is_new_recipient:
            self._known_recipients.add(tx.recipient_id)

        return assessment

    # ------------------------------------------------------------------
    # Небольшие вспомогательные проверки для assess()
    # ------------------------------------------------------------------

    def _is_large_amount(self, tx: Transaction) -> bool:
        """Проверить, достигает ли сумма рублёвого порога."""
        amount_in_rub = self._to_rub(tx.amount, tx.currency)
        return amount_in_rub >= self.large_amount_threshold

    def _get_recent_times(
        self,
        account_id: Optional[str],
        timestamp: datetime,
    ) -> List[datetime]:
        """Получить времена операций счёта внутри скользящего окна."""
        if account_id is None:
            return []

        cutoff = timestamp - timedelta(minutes=self.frequent_window_minutes)
        return [
            moment
            for moment in self._recent_operations.get(account_id, [])
            if cutoff <= moment <= timestamp
        ]

    def _is_new_recipient(self, tx: Transaction) -> bool:
        """Новый ли получатель у перевода или внешнего перевода."""
        is_transfer = tx.tx_type in (
            TransactionType.TRANSFER,
            TransactionType.EXTERNAL,
        )
        return (
            is_transfer
            and tx.recipient_id is not None
            and tx.recipient_id not in self._known_recipients
        )

    def _is_night(self, timestamp: datetime) -> bool:
        """Попадает ли час операции в ночной интервал."""
        return self.night_start_hour <= timestamp.hour < self.night_end_hour

    def _risk_level_for_score(self, score: int) -> RiskLevel:
        """Перевести сумму баллов в один из трёх уровней риска."""
        if score >= self.high_score:
            return RiskLevel.HIGH
        if score >= self.medium_score:
            return RiskLevel.MEDIUM
        return RiskLevel.LOW

    def _to_rub(self, amount: float, currency: str) -> float:
        """Перевести сумму в рубли по курсу из настроек анализатора."""
        rate = self.exchange_rates.get(currency.upper())
        if rate is None:
            raise InvalidOperationError(f"Неподдерживаемая валюта: {currency}")
        return amount * rate


# ============================================================================
# Отчёты по журналу аудита
# ============================================================================

class AuditReporter:
    """Строит отчёты только на основании записей AuditLog."""

    def __init__(self, audit_log: AuditLog) -> None:
        self.audit_log = audit_log

    def suspicious_operations(self) -> List[AuditRecord]:
        """Вернуть оценки риска MEDIUM/HIGH и ночные отказы банка."""
        suspicious_levels = {RiskLevel.MEDIUM.name, RiskLevel.HIGH.name}

        return [
            record
            for record in self.audit_log.all_records()
            if (
                record.event == "risk_assessment"
                and record.details.get("risk_level") in suspicious_levels
            )
            or record.event == "night_operation_blocked"
        ]

    def client_risk_profile(self, client_id: str) -> Dict[str, Any]:
        """Собрать статистику риска по всем оценкам операций клиента."""
        # Берём только оценки риска, относящиеся именно к этому клиенту.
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
            # Уровень хранится в details строкой "LOW"/"MEDIUM"/"HIGH".
            # Повреждённую или чужую запись просто пропускаем.
            try:
                level = RiskLevel[record.details.get("risk_level")]
            except KeyError:
                continue

            risk_counts[level.name] += 1

            # Максимальный риск определяется по порядку уровней.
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
        """Посчитать записи ERROR и CRITICAL по уровням, событиям и причинам.

        Сюда входят ошибки транзакций, ошибки аутентификации и критические
        события, например заблокированные операции высокого риска.
        """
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

            # Для ошибки обработки причина лежит в details["error"].
            # Если этого поля нет — используем текст сообщения записи.
            reason = str(record.details.get("error") or record.message)
            by_reason[reason] = by_reason.get(reason, 0) + 1

        return {
            "total": len(error_records),
            "by_level": by_level,
            "by_event": by_event,
            "by_reason": by_reason,
        }
