import uuid
from abc import ABC, abstractmethod
from enum import Enum


# === Исключения ===
class AccountFrozenError(Exception):
    """Счёт заморожен"""
    pass


class AccountClosedError(Exception):
    """Счёт закрыт"""
    pass


class InvalidOperationError(Exception):
    """Некорректная операция"""
    pass


class InsufficientFundsError(Exception):
    """Недостаточно средств"""
    pass


# === Статусы счёта ===
class AccountStatus(Enum):
    ACTIVE = "активный"
    FROZEN = "замороженный"
    CLOSED = "закрытый"


# === Абстрактный класс ===
class AbstractAccount(ABC):
    def __init__(self, owner: str, account_id: str = None, balance: float = 0.0):
        self.account_id = account_id or str(uuid.uuid4())[:8].upper()
        self.owner = owner
        self._balance = balance
        self.status = AccountStatus.ACTIVE

    @abstractmethod
    def deposit(self, amount: float):
        pass

    @abstractmethod
    def withdraw(self, amount: float):
        pass

    @abstractmethod
    def get_account_info(self) -> dict:
        pass

    def can_withdraw(self, amount: float) -> bool:
        """Проверить, можно ли снять сумму по правилам счёта."""
        self._check_status()
        self._validate_amount(amount)
        return amount <= self._balance

    def _check_status(self):
        if self.status == AccountStatus.FROZEN:
            raise AccountFrozenError(f"Счёт {self.account_id} заморожен")
        if self.status == AccountStatus.CLOSED:
            raise AccountClosedError(f"Счёт {self.account_id} закрыт")

    def _validate_amount(self, amount: float):
        if not isinstance(amount, (int, float)) or amount <= 0:
            raise InvalidOperationError("Сумма должна быть положительным числом")


# === Базовый банковский счёт (День 1) ===
class BankAccount(AbstractAccount):
    VALID_CURRENCIES = {"RUB", "USD", "EUR", "KZT", "CNY"}

    def __init__(self, owner: str, account_id: str = None, balance: float = 0.0, currency: str = "RUB"):
        if (
            isinstance(balance, bool)
            or not isinstance(balance, (int, float))
            or balance < 0
        ):
            raise InvalidOperationError(
                "Начальный баланс должен быть неотрицательным числом"
            )

        super().__init__(owner, account_id, balance)
        currency = currency.upper()
        if currency not in self.VALID_CURRENCIES:
            raise InvalidOperationError(f"Недопустимая валюта. Доступны: {', '.join(self.VALID_CURRENCIES)}")
        self.currency = currency

    def deposit(self, amount: float):
        self._check_status()
        self._validate_amount(amount)
        self._balance += amount
        return self._balance

    def withdraw(self, amount: float):
        self._check_status()
        self._validate_amount(amount)
        if amount > self._balance:
            raise InsufficientFundsError(
                f"Недостаточно средств. Баланс: {self._balance} {self.currency}, попытка снять: {amount}"
            )
        self._balance -= amount
        return self._balance

    def freeze(self):
        if self.status == AccountStatus.CLOSED:
            raise AccountClosedError("Нельзя заморозить закрытый счёт")
        self.status = AccountStatus.FROZEN

    def unfreeze(self):
        if self.status == AccountStatus.CLOSED:
            raise AccountClosedError("Нельзя разморозить закрытый счёт")
        self.status = AccountStatus.ACTIVE

    def close(self):
        self.status = AccountStatus.CLOSED

    def get_account_info(self) -> dict:
        return {
            "account_id": self.account_id,
            "owner": self.owner,
            "balance": self._balance,
            "currency": self.currency,
            "status": self.status.value,
            "type": "BankAccount",
        }

    def __str__(self):
        last4 = self.account_id[-4:]
        return (
            f"Банковский счёт | Клиент: {self.owner} | "
            f"Номер: ****{last4} | Статус: {self.status.value} | "
            f"Баланс: {self._balance:.2f} {self.currency}"
        )
