"""
День 4: Система транзакций и обработка очередей.
"""
from __future__ import annotations

import heapq
import uuid
from datetime import datetime
from enum import Enum
from typing import TYPE_CHECKING, Callable, Dict, List, Optional, Set, Tuple

from .base import (
    AccountStatus,
    AbstractAccount,
    AccountFrozenError,
    AccountClosedError,
    InsufficientFundsError,
    InvalidOperationError,
)

if TYPE_CHECKING:
    from .day5 import AuditLog, RiskAnalyzer, RiskAssessment


class TransactionError(Exception):
    """Общая ошибка транзакции."""


class QueueError(Exception):
    """Ошибка работы с очередью."""


class TransactionType(Enum):
    TRANSFER = "перевод"
    DEPOSIT = "пополнение"
    WITHDRAW = "снятие"
    EXTERNAL = "внешний перевод"


class TransactionStatus(Enum):
    PENDING = "ожидает"
    PROCESSING = "обрабатывается"
    COMPLETED = "выполнена"
    FAILED = "отклонена"
    CANCELLED = "отменена"
    DELAYED = "отложена"


class Transaction:
    """Модель транзакции."""

    def __init__(
        self,
        tx_type: TransactionType,
        amount: float,
        currency: str,
        sender_id: Optional[str] = None,
        recipient_id: Optional[str] = None,
        commission: float = 0.0,
        priority: int = 0,
        delayed_until: Optional[datetime] = None,
    ) -> None:
        if amount <= 0:
            raise InvalidOperationError("Сумма транзакции должна быть положительной")

        self.tx_id = f"TX-{uuid.uuid4().hex[:8].upper()}"
        self.tx_type = tx_type
        self.amount = amount
        self.currency = currency.upper()
        self.commission = commission
        self.sender_id = sender_id
        self.recipient_id = recipient_id
        self.status = TransactionStatus.PENDING
        self.rejection_reason: Optional[str] = None
        self.priority = priority
        self.delayed_until = delayed_until
        self.created_at = datetime.now()
        self.processed_at: Optional[datetime] = None
        self.retry_count = 0

    def total_amount(self) -> float:
        return self.amount + self.commission

    def mark_failed(self, reason: str) -> None:
        self.status = TransactionStatus.FAILED
        self.rejection_reason = reason
        self.processed_at = datetime.now()

    def mark_completed(self) -> None:
        self.status = TransactionStatus.COMPLETED
        self.processed_at = datetime.now()

    def mark_cancelled(self, reason: str = "Отменена пользователем") -> None:
        self.status = TransactionStatus.CANCELLED
        self.rejection_reason = reason
        self.processed_at = datetime.now()

    def __lt__(self, other: "Transaction") -> bool:
        return self.priority < other.priority

    def __str__(self) -> str:
        return (
            f"{self.tx_id} | {self.tx_type.value} | "
            f"{self.amount:.2f} {self.currency} | "
            f"комиссия: {self.commission:.2f} | "
            f"статус: {self.status.value}"
        )


class TransactionQueue:
    """Очередь транзакций с приоритетом и поддержкой отложенных операций."""

    def __init__(self) -> None:
        self._heap: List[Tuple[int, int, Transaction]] = []
        self._counter = 0
        self._by_id: Dict[str, Transaction] = {}

    def add(self, tx: Transaction) -> None:
        if tx.tx_id in self._by_id:
            raise QueueError(f"Транзакция {tx.tx_id} уже в очереди")
        heapq.heappush(self._heap, (tx.priority, self._counter, tx))
        self._counter += 1
        self._by_id[tx.tx_id] = tx

    def cancel(self, tx_id: str, reason: str = "Отменена") -> bool:
        tx = self._by_id.get(tx_id)
        if tx is None or tx.status not in (TransactionStatus.PENDING, TransactionStatus.DELAYED):
            return False
        tx.mark_cancelled(reason)
        return True

    def get_next(self) -> Optional[Transaction]:
        now = datetime.now()
        delayed = []
        result = None
        while self._heap:
            _, _, tx = heapq.heappop(self._heap)
            if tx.status in (TransactionStatus.CANCELLED, TransactionStatus.COMPLETED, TransactionStatus.FAILED):
                continue
            if tx.delayed_until and tx.delayed_until > now:
                tx.status = TransactionStatus.DELAYED
                delayed.append(tx)
                continue
            result = tx
            break
        for tx in delayed:
            heapq.heappush(self._heap, (tx.priority, self._counter, tx))
            self._counter += 1
        return result

    def pending_count(self) -> int:
        return sum(
            1 for tx in self._by_id.values()
            if tx.status in (TransactionStatus.PENDING, TransactionStatus.DELAYED)
        )

    def all_transactions(self) -> List[Transaction]:
        return list(self._by_id.values())


class TransactionProcessor:
    """Обработчик транзакций."""

    EXCHANGE_RATES: Dict[str, float] = {
        "RUB": 1.0,
        "USD": 90.0,
        "EUR": 98.0,
        "KZT": 0.2,
        "CNY": 12.5,
    }

    EXTERNAL_COMMISSION_RATE = 0.01
    MAX_RETRIES = 2

    def __init__(
        self,
        accounts: Dict[str, AbstractAccount],
        risk_analyzer: Optional[RiskAnalyzer] = None,
        audit_log: Optional[AuditLog] = None,
        client_id_resolver: Optional[Callable[[str], Optional[str]]] = None,
    ) -> None:
        self.accounts = accounts
        self.error_log: List[dict] = []
        self.risk_analyzer = risk_analyzer
        self.audit_log = audit_log
        self.client_id_resolver = client_id_resolver
        self._reported_risk_tx_ids: Set[str] = set()

    def _log_error(self, tx: Transaction, error: str) -> None:
        self.error_log.append({
            "timestamp": datetime.now().isoformat(),
            "tx_id": tx.tx_id,
            "error": error,
        })

    def _get_client_id(self, tx: Transaction) -> Optional[str]:
        if self.client_id_resolver is None:
            return None
        account_id = tx.sender_id or tx.recipient_id
        if account_id is None:
            return None
        return self.client_id_resolver(account_id)

    def _audit_risk_assessment(
        self,
        tx: Transaction,
        assessment: RiskAssessment,
    ) -> None:
        if self.audit_log is None:
            return

        if assessment.blocked:
            message = "Операция заблокирована: высокий риск"
        else:
            message = f"Оценка риска: {assessment.level.value}"

        self.audit_log.log(
            assessment.audit_level,
            "risk_assessment",
            message,
            client_id=self._get_client_id(tx),
            tx_id=tx.tx_id,
            details=assessment.to_dict(),
        )

    def _audit_transaction_error(
        self,
        tx: Transaction,
        error: Exception,
        final: bool,
    ) -> None:
        if self.audit_log is None:
            return

        self.audit_log.error(
            "transaction_error",
            str(error),
            client_id=self._get_client_id(tx),
            tx_id=tx.tx_id,
            details={
                "error": str(error),
                "attempt": tx.retry_count,
                "final": final,
            },
        )

    def _convert(self, amount: float, from_cur: str, to_cur: str) -> float:
        if from_cur == to_cur:
            return amount
        if from_cur not in self.EXCHANGE_RATES or to_cur not in self.EXCHANGE_RATES:
            raise InvalidOperationError(f"Неподдерживаемая валюта: {from_cur} или {to_cur}")
        in_rub = amount * self.EXCHANGE_RATES[from_cur]
        return in_rub / self.EXCHANGE_RATES[to_cur]

    def _check_account_available(self, account: AbstractAccount) -> None:
        if account.status == AccountStatus.FROZEN:
            raise AccountFrozenError(f"Счёт {account.account_id} заморожен")
        if account.status == AccountStatus.CLOSED:
            raise AccountClosedError(f"Счёт {account.account_id} закрыт")

    def _can_withdraw(self, account: AbstractAccount, amount: float) -> bool:
        self._check_account_available(account)
        return account.can_withdraw(amount)

    def process(self, tx: Transaction) -> bool:
        tx.status = TransactionStatus.PROCESSING
        try:
            if self.risk_analyzer is not None:
                assessment = self.risk_analyzer.assess(tx)

                if tx.tx_id not in self._reported_risk_tx_ids:
                    self._audit_risk_assessment(tx, assessment)
                    self._reported_risk_tx_ids.add(tx.tx_id)

                if assessment.blocked:
                    tx.mark_failed(
                        "Операция заблокирована риск-анализом: "
                        + ", ".join(assessment.reasons)
                    )
                    return False

            if tx.tx_type == TransactionType.DEPOSIT:
                self._process_deposit(tx)
            elif tx.tx_type == TransactionType.WITHDRAW:
                self._process_withdraw(tx)
            elif tx.tx_type in (TransactionType.TRANSFER, TransactionType.EXTERNAL):
                self._process_transfer(tx)
            else:
                raise TransactionError(f"Неизвестный тип транзакции: {tx.tx_type}")

            tx.mark_completed()

            if self.audit_log is not None:
                self.audit_log.info(
                    "transaction_completed",
                    f"Транзакция {tx.tx_id} выполнена",
                    client_id=self._get_client_id(tx),
                    tx_id=tx.tx_id,
                    details={
                        "tx_type": tx.tx_type.value,
                        "amount": tx.amount,
                        "currency": tx.currency,
                    },
                )

            return True

        except (AccountFrozenError, AccountClosedError, InsufficientFundsError,
                InvalidOperationError, TransactionError) as e:
            tx.retry_count += 1
            if tx.retry_count <= self.MAX_RETRIES:
                tx.status = TransactionStatus.PENDING
                message = f"Попытка {tx.retry_count}: {e}"
                self._log_error(tx, message)
                self._audit_transaction_error(tx, e, final=False)
                return False
            tx.mark_failed(str(e))
            self._log_error(tx, str(e))
            self._audit_transaction_error(tx, e, final=True)
            return False

    def _process_deposit(self, tx: Transaction) -> None:
        if not tx.recipient_id:
            raise TransactionError("Для пополнения нужен получатель")
        account = self.accounts.get(tx.recipient_id)
        if account is None:
            raise TransactionError(f"Счёт получателя {tx.recipient_id} не найден")
        self._check_account_available(account)
        amount = self._convert(tx.amount, tx.currency, account.currency)
        account.deposit(amount)

    def _process_withdraw(self, tx: Transaction) -> None:
        if not tx.sender_id:
            raise TransactionError("Для снятия нужен отправитель")
        account = self.accounts.get(tx.sender_id)
        if account is None:
            raise TransactionError(f"Счёт отправителя {tx.sender_id} не найден")
        amount = self._convert(tx.amount, tx.currency, account.currency)
        if not self._can_withdraw(account, amount):
            raise InsufficientFundsError(
                f"Недостаточно средств на счёте {account.account_id}"
            )
        account.withdraw(amount)

    def _process_transfer(self, tx: Transaction) -> None:
        if not tx.sender_id or not tx.recipient_id:
            raise TransactionError("Для перевода нужны отправитель и получатель")

        sender = self.accounts.get(tx.sender_id)
        recipient = self.accounts.get(tx.recipient_id)
        if sender is None:
            raise TransactionError(f"Счёт отправителя {tx.sender_id} не найден")
        if recipient is None:
            raise TransactionError(f"Счёт получателя {tx.recipient_id} не найден")

        self._check_account_available(sender)
        self._check_account_available(recipient)

        commission = 0.0
        if tx.tx_type == TransactionType.EXTERNAL:
            commission = tx.amount * self.EXTERNAL_COMMISSION_RATE
            tx.commission = commission

        total_to_debit = self._convert(tx.amount + commission, tx.currency, sender.currency)
        if not self._can_withdraw(sender, total_to_debit):
            raise InsufficientFundsError(
                f"Недостаточно средств (с учётом комиссии) на счёте {sender.account_id}"
            )

        sender.withdraw(total_to_debit)
        credit_amount = self._convert(tx.amount, tx.currency, recipient.currency)
        recipient.deposit(credit_amount)

    def process_queue(self, queue: TransactionQueue, max_count: Optional[int] = None) -> List[Transaction]:
        """Обработать до max_count транзакций, повторяя неуспешные до MAX_RETRIES."""
        processed = []
        count = 0
        while True:
            if max_count is not None and count >= max_count:
                break
            tx = queue.get_next()
            if tx is None:
                break

            while True:
                success = self.process(tx)
                if success or tx.status != TransactionStatus.PENDING:
                    break

            processed.append(tx)
            count += 1
        return processed
