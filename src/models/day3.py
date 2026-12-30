"""
День 3: Система Bank — клиенты, управление счетами и безопасность.

Совместим с models (base.py + day2.py).
"""
from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum
from typing import Callable, Dict, List, Optional, Type

from .base import (
    AccountStatus,
    AbstractAccount,
    BankAccount,
    InvalidOperationError,
    _is_finite_number,
)
from .day2 import SavingsAccount, PremiumAccount, InvestmentAccount
from .day4 import Transaction, TransactionQueue, TransactionProcessor
from .day5 import AuditLevel, AuditLog, RiskAnalyzer


# === Исключения Дня 3 ===
class ClientNotFoundError(Exception):
    """Клиент не найден."""


class ClientLockedError(Exception):
    """Клиент заблокирован после нескольких неудачных попыток входа."""


class UnderageClientError(Exception):
    """Клиенту меньше 18 лет."""


class NightOperationError(Exception):
    """Операции запрещены с 00:00 до 05:00."""


class AuthenticationError(Exception):
    """Ошибка аутентификации (неверный PIN)."""


# === Статусы клиента (отдельно от статусов счёта) ===
class ClientStatus(Enum):
    """Статус клиента. Не путать с AccountStatus из base.py."""
    ACTIVE = "активный"
    BLOCKED = "заблокирован"


class Client:
    """Клиент банка: ФИО, возраст, контакты, PIN, список счетов."""

    def __init__(
        self,
        full_name: str,
        age: int,
        contacts: Optional[Dict[str, str]] = None,
        pin: str = "0000",
        client_id: Optional[str] = None,
    ) -> None:
        if age < 18:
            raise UnderageClientError(
                f"Клиенту {full_name} {age} лет. Открытие счёта возможно только с 18 лет."
            )
        if not full_name or not full_name.strip():
            raise InvalidOperationError("ФИО не может быть пустым")

        self.full_name = full_name.strip()
        self.age = age
        self.client_id = client_id or f"CL-{uuid.uuid4().hex[:8].upper()}"
        self.status = ClientStatus.ACTIVE
        self.account_numbers: List[str] = []
        self.contacts: Dict[str, str] = contacts or {}
        self.pin = pin
        self.failed_attempts: int = 0
        self.suspicious_flags: List[str] = []

    def mark_suspicious(self, reason: str) -> None:
        """Добавить запись о подозрительном действии."""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.suspicious_flags.append(f"[{timestamp}] {reason}")

    def is_locked(self) -> bool:
        """Клиент заблокирован или превысил лимит попыток."""
        return self.status == ClientStatus.BLOCKED or self.failed_attempts >= 3

    def __str__(self) -> str:
        return (
            f"Клиент {self.full_name} ({self.client_id}) | "
            f"Возраст: {self.age} | Статус: {self.status.value} | "
            f"Счетов: {len(self.account_numbers)}"
        )


class Bank:
    """Управляющий класс банка: клиенты, счета, аутентификация, безопасность."""

    # Для тестов: принудительно считать текущее время ночным
    FORCE_NIGHT: bool = False

    ACCOUNT_TYPES: Dict[str, Type[AbstractAccount]] = {
        "BankAccount": BankAccount,
        "SavingsAccount": SavingsAccount,
        "PremiumAccount": PremiumAccount,
        "InvestmentAccount": InvestmentAccount,
    }

    def __init__(
        self,
        name: str = "Учебный Банк",
        risk_analyzer: Optional[RiskAnalyzer] = None,
        audit_log: Optional[AuditLog] = None,
        clock: Optional[Callable[[], datetime]] = None,
    ) -> None:
        self.name = name
        self.clients: Dict[str, Client] = {}
        self.accounts: Dict[str, AbstractAccount] = {}
        self.suspicious_log: List[dict] = []
        self._account_clients: Dict[str, str] = {}
        self._clock = clock if clock is not None else datetime.now

        self.audit_log = audit_log if audit_log is not None else AuditLog()
        self.risk_analyzer = (
            risk_analyzer if risk_analyzer is not None else RiskAnalyzer()
        )
        self.transaction_processor = TransactionProcessor(
            self.accounts,
            risk_analyzer=self.risk_analyzer,
            audit_log=self.audit_log,
            client_id_resolver=self._client_id_for_account,
            clock=self._clock,
            attempt_guard=self._check_transaction_night_restriction,
        )

    # ---------- Вспомогательные методы ----------
    def _is_night_time(self, at: Optional[datetime] = None) -> bool:
        if self.FORCE_NIGHT:
            return True
        moment = at if at is not None else self._clock()
        hour = moment.hour
        return 0 <= hour < 5

    def _check_night_restriction(
        self, operation: str, at: Optional[datetime] = None
    ) -> None:
        if self._is_night_time(at):
            raise NightOperationError(
                f"Операция '{operation}' запрещена с 00:00 до 05:00"
            )

    def _check_transaction_night_restriction(
        self, tx: Transaction, at: datetime
    ) -> None:
        if not self._is_night_time(at):
            return

        operation = "проведение транзакции"
        message = (
            f"Транзакция {tx.tx_id} отклонена: ночной запрет на операцию "
            f"«{operation}» (с 00:00 до 05:00)"
        )
        account_id = tx.sender_id or tx.recipient_id
        client_id = (
            self._client_id_for_account(account_id)
            if account_id is not None
            else None
        )
        self.audit_log.warning(
            "night_operation_blocked",
            message,
            client_id=client_id,
            tx_id=tx.tx_id,
            details={
                "reason": "ночной запрет",
                "reasons": [RiskAnalyzer.REASON_NIGHT_OPERATION],
                "operation": operation,
                "tx_type": tx.tx_type.value,
                "amount": tx.amount,
                "currency": tx.currency,
            },
            timestamp=at,
        )
        raise NightOperationError(
            f"Операция '{operation}' запрещена с 00:00 до 05:00"
        )

    def _log_suspicious(
        self,
        client_id: Optional[str],
        action: str,
        details: str,
        level: AuditLevel = AuditLevel.WARNING,
        event: str = "suspicious_activity",
    ) -> None:
        entry = {
            "timestamp": self._clock().isoformat(),
            "client_id": client_id,
            "action": action,
            "details": details,
        }
        self.suspicious_log.append(entry)
        if client_id and client_id in self.clients:
            self.clients[client_id].mark_suspicious(f"{action}: {details}")

        self.audit_log.log(
            level,
            event,
            f"{action}: {details}",
            client_id=client_id,
            details={"action": action, "details": details},
        )

    def _get_client(self, client_id: str) -> Client:
        client = self.clients.get(client_id)
        if client is None:
            raise ClientNotFoundError(f"Клиент с ID {client_id} не найден")
        return client

    def _get_account(self, account_id: str) -> AbstractAccount:
        account = self.accounts.get(account_id)
        if account is None:
            raise InvalidOperationError(f"Счёт {account_id} не найден")
        return account

    def _client_id_for_account(self, account_id: str) -> Optional[str]:
        return self._account_clients.get(account_id)

    # ---------- Основные методы ----------
    def add_client(
        self,
        full_name: str,
        age: int,
        contacts: Optional[Dict[str, str]] = None,
        pin: str = "0000",
    ) -> Client:
        """Добавить нового клиента (с проверкой возраста >= 18)."""
        client = Client(full_name, age, contacts, pin)
        self.clients[client.client_id] = client
        return client

    def open_account(
        self,
        client_id: str,
        account_type: str = "BankAccount",
        **kwargs,
    ) -> AbstractAccount:
        """Открыть счёт для клиента."""
        self._check_night_restriction("открытие счёта")
        client = self._get_client(client_id)
        if client.is_locked():
            raise ClientLockedError(f"Клиент {client.full_name} заблокирован")

        cls = self.ACCOUNT_TYPES.get(account_type)
        if cls is None:
            raise InvalidOperationError(
                f"Неизвестный тип счёта '{account_type}'. "
                f"Доступны: {', '.join(self.ACCOUNT_TYPES.keys())}"
            )

        # Владелец всегда определяется клиентом, которому открывают счёт.
        # Значение owner из kwargs игнорируется, чтобы через него нельзя было
        # записать счёт на другое лицо.
        kwargs["owner"] = client.full_name
        account = cls(**kwargs)
        if account.account_id in self.accounts:
            raise InvalidOperationError(
                f"Счёт с номером {account.account_id} уже существует"
            )
        self.accounts[account.account_id] = account
        client.account_numbers.append(account.account_id)
        self._account_clients[account.account_id] = client_id
        return account

    def close_account(self, account_id: str) -> None:
        """Закрыть счёт (использует метод close() из base.py)."""
        self._check_night_restriction("закрытие счёта")
        account = self._get_account(account_id)
        account.close()
        for client in self.clients.values():
            if account_id in client.account_numbers:
                client.account_numbers.remove(account_id)

    def freeze_account(self, account_id: str) -> None:
        """Заморозить счёт (использует метод freeze() из base.py)."""
        self._check_night_restriction("заморозка счёта")
        self._get_account(account_id).freeze()

    def unfreeze_account(self, account_id: str) -> None:
        """Разморозить счёт (использует метод unfreeze() из base.py)."""
        self._check_night_restriction("разморозка счёта")
        self._get_account(account_id).unfreeze()

    def authenticate_client(self, client_id: str, pin: str) -> bool:
        """
        Аутентификация клиента.
        3 неверные попытки → блокировка и запись в лог подозрительных действий.
        """
        client = self._get_client(client_id)
        if client.status == ClientStatus.BLOCKED:
            raise ClientLockedError(
                f"Клиент {client.full_name} заблокирован. Обратитесь в отделение."
            )

        if client.pin == pin:
            client.failed_attempts = 0
            return True

        # Неверный PIN
        client.failed_attempts += 1
        remaining = 3 - client.failed_attempts
        if client.failed_attempts >= 3:
            client.status = ClientStatus.BLOCKED
            self._log_suspicious(
                client_id,
                "блокировка",
                "3 неверные попытки входа. Клиент заблокирован.",
                level=AuditLevel.CRITICAL,
                event="client_blocked",
            )
            raise ClientLockedError(
                "Превышено количество попыток входа. Клиент заблокирован."
            )

        self._log_suspicious(
            client_id,
            "неудачная попытка входа",
            f"Неверный PIN. Осталось попыток: {remaining}",
            level=AuditLevel.ERROR,
            event="authentication_failed",
        )
        raise AuthenticationError(
            f"Неверный PIN. Осталось попыток: {remaining}"
        )

    def search_accounts(self, query: str) -> List[AbstractAccount]:
        """Поиск счетов по части имени владельца или номера счёта."""
        query = query.lower().strip()
        if not query:
            return []
        return [
            acc for acc in self.accounts.values()
            if query in acc.owner.lower() or query in acc.account_id.lower()
        ]

    def get_total_balance(self) -> Dict[str, float]:
        """Общий баланс банка по валютам (только не закрытые счета)."""
        totals: Dict[str, float] = {}
        for acc in self.accounts.values():
            if acc.status == AccountStatus.CLOSED:
                continue
            currency = getattr(acc, "currency", "RUB")
            totals[currency] = totals.get(currency, 0.0) + acc._balance
        return totals

    def convert_to_rub(self, amount: float, currency: str) -> float:
        """Перевести сумму в рубли по курсам проекта."""
        rate = TransactionProcessor.EXCHANGE_RATES.get(currency.upper())
        if rate is None:
            raise InvalidOperationError(
                f"Неподдерживаемая валюта: {currency}"
            )
        result = amount * rate
        if not _is_finite_number(result):
            raise InvalidOperationError(
                "Сумма в рублёвом эквиваленте должна быть конечной"
            )
        return result

    def get_client_balance_in_rub(self, client_id: str) -> float:
        """Суммарный баланс клиента в рублях без закрытых счетов."""
        total = 0.0
        for account in self.get_client_accounts(client_id):
            if account.status == AccountStatus.CLOSED:
                continue
            total += self.convert_to_rub(account._balance, account.currency)
        if not _is_finite_number(total):
            raise InvalidOperationError(
                "Суммарный баланс клиента должен быть конечным числом"
            )
        return total

    def get_total_balance_in_rub(self) -> float:
        """Общий баланс банка в рублях без закрытых счетов."""
        total = 0.0
        for account in self.accounts.values():
            if account.status == AccountStatus.CLOSED:
                continue
            total += self.convert_to_rub(account._balance, account.currency)
        if not _is_finite_number(total):
            raise InvalidOperationError(
                "Общий баланс банка должен быть конечным числом"
            )
        return total

    def get_clients_ranking(self) -> List[tuple]:
        """
        Рейтинг клиентов по суммарному балансу в рублёвом эквиваленте.
        Возвращает список (Client, total_balance_rub) по убыванию.
        """
        ranking = []
        for client in self.clients.values():
            total = self.get_client_balance_in_rub(client.client_id)
            ranking.append((client, total))
        ranking.sort(key=lambda x: x[1], reverse=True)
        return ranking

    def get_client_accounts(self, client_id: str) -> List[AbstractAccount]:
        """Список счетов клиента."""
        client = self._get_client(client_id)
        return [
            self.accounts[aid]
            for aid in client.account_numbers
            if aid in self.accounts
        ]

    def process_transaction(self, tx: Transaction) -> bool:
        """Обработать транзакцию с контролем риска и аудитом."""
        return self.transaction_processor.process(tx)

    def process_queue(
        self,
        queue: TransactionQueue,
        max_count: Optional[int] = None,
    ) -> List[Transaction]:
        """Обработать очередь через риск-контролируемый обработчик банка."""
        return self.transaction_processor.process_queue(queue, max_count)

    def __str__(self) -> str:
        return (
            f"Банк «{self.name}» | Клиентов: {len(self.clients)} | "
            f"Счетов: {len(self.accounts)} | Подозрительных событий: {len(self.suspicious_log)}"
        )
