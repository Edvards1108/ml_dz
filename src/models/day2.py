from typing import Dict
from .base import (
    BankAccount,
    InsufficientFundsError,
    InvalidOperationError,
    _is_finite_number,
    _same_numeric_value,
)


# ==================== ДЕНЬ 2: Продвинутые типы счетов ====================

class SavingsAccount(BankAccount):
    def __init__(
        self,
        owner: str,
        min_balance: float = 100.0,
        monthly_rate: float = 0.005,
        account_id: str = None,
        balance: float = 0.0,
        currency: str = "RUB",
    ):
        super().__init__(owner, account_id, balance, currency)
        if not _is_finite_number(min_balance) or min_balance < 0:
            raise InvalidOperationError(
                "Минимальный остаток должен быть конечным неотрицательным числом"
            )
        if not _is_finite_number(monthly_rate) or monthly_rate < 0:
            raise InvalidOperationError(
                "Месячная ставка должна быть конечным неотрицательным числом"
            )
        self.min_balance = min_balance
        self.monthly_rate = monthly_rate

    def withdraw(self, amount: float):
        self._check_status()
        self._validate_amount(amount)
        if self._balance - amount < self.min_balance:
            raise InsufficientFundsError(
                f"Нельзя опустить баланс ниже минимального остатка {self.min_balance} {self.currency}. "
                f"Текущий баланс: {self._balance}"
            )
        new_balance = self._balance - amount
        if not _is_finite_number(new_balance):
            raise InvalidOperationError(
                "Баланс после снятия должен оставаться конечным числом"
            )
        if _same_numeric_value(new_balance, self._balance):
            raise InvalidOperationError(
                "Сумма слишком мала для изменения баланса"
            )
        self._balance = new_balance
        return self._balance

    def can_withdraw(self, amount: float) -> bool:
        """Учитывает минимальный остаток после снятия."""
        self._check_status()
        self._validate_amount(amount)
        if amount > self._balance - self.min_balance:
            return False
        return not _same_numeric_value(
            self._balance - amount, self._balance
        )

    def apply_monthly_interest(self) -> float:
        """Начисляет месячные проценты на весь баланс."""
        self._check_status()
        interest = self._balance * self.monthly_rate
        new_balance = self._balance + interest
        if not _is_finite_number(new_balance):
            raise InvalidOperationError(
                "Баланс после начисления процентов должен оставаться конечным числом"
            )
        if (
            self.monthly_rate > 0
            and interest > 0
            and _same_numeric_value(new_balance, self._balance)
        ):
            raise InvalidOperationError(
                "Начисленные проценты слишком малы для изменения баланса"
            )
        self._balance = new_balance
        return interest

    def get_account_info(self) -> dict:
        info = super().get_account_info()
        info.update({
            "type": "SavingsAccount",
            "min_balance": self.min_balance,
            "monthly_rate": self.monthly_rate,
        })
        return info

    def __str__(self):
        last4 = self.account_id[-4:]
        return (
            f"Сберегательный счёт | Клиент: {self.owner} | "
            f"Номер: ****{last4} | Статус: {self.status.value} | "
            f"Баланс: {self._balance:.2f} {self.currency} | "
            f"Мин. остаток: {self.min_balance:.2f} | Ставка: {self.monthly_rate*100:.2f}%/мес"
        )


class PremiumAccount(BankAccount):
    def __init__(
        self,
        owner: str,
        overdraft_limit: float = 5000.0,
        commission: float = 50.0,
        account_id: str = None,
        balance: float = 0.0,
        currency: str = "RUB",
    ):
        super().__init__(owner, account_id, balance, currency)
        if not _is_finite_number(overdraft_limit) or overdraft_limit < 0:
            raise InvalidOperationError(
                "Лимит овердрафта должен быть конечным неотрицательным числом"
            )
        if not _is_finite_number(commission) or commission < 0:
            raise InvalidOperationError(
                "Комиссия должна быть конечным неотрицательным числом"
            )
        if not _is_finite_number(self._balance + overdraft_limit):
            raise InvalidOperationError(
                "Сумма баланса и лимита овердрафта должна быть конечной"
            )
        self.overdraft_limit = overdraft_limit
        self.commission = commission

    def deposit(self, amount: float):
        self._check_status()
        self._validate_amount(amount)
        new_balance = self._balance + amount
        if (
            not _is_finite_number(new_balance)
            or not _is_finite_number(new_balance + self.overdraft_limit)
        ):
            raise InvalidOperationError(
                "Баланс с учётом овердрафта должен оставаться конечным числом"
            )
        return super().deposit(amount)

    def withdraw(self, amount: float):
        self._check_status()
        self._validate_amount(amount)
        total_to_withdraw = amount + self.commission
        available = self._balance + self.overdraft_limit
        if not _is_finite_number(total_to_withdraw):
            raise InvalidOperationError(
                "Сумма списания с учётом комиссии должна быть конечной"
            )
        if not _is_finite_number(available):
            raise InvalidOperationError(
                "Доступная сумма с учётом овердрафта должна быть конечной"
            )
        if total_to_withdraw > available:
            raise InsufficientFundsError(
                f"Недостаточно средств с учётом овердрафта и комиссии. "
                f"Доступно: {available:.2f}, требуется: {total_to_withdraw:.2f}"
            )
        new_balance = self._balance - total_to_withdraw
        if not _is_finite_number(new_balance):
            raise InvalidOperationError(
                "Баланс после снятия должен оставаться конечным числом"
            )
        if _same_numeric_value(new_balance, self._balance):
            raise InvalidOperationError(
                "Сумма слишком мала для изменения баланса"
            )
        self._balance = new_balance
        return self._balance

    def can_withdraw(self, amount: float) -> bool:
        """Учитывает фиксированную комиссию и лимит овердрафта."""
        self._check_status()
        self._validate_amount(amount)
        total_to_withdraw = amount + self.commission
        available = self._balance + self.overdraft_limit
        if not _is_finite_number(total_to_withdraw):
            raise InvalidOperationError(
                "Сумма списания с учётом комиссии должна быть конечной"
            )
        if not _is_finite_number(available):
            raise InvalidOperationError(
                "Доступная сумма с учётом овердрафта должна быть конечной"
            )
        if total_to_withdraw > available:
            return False
        return not _same_numeric_value(
            self._balance - total_to_withdraw, self._balance
        )

    def get_account_info(self) -> dict:
        info = super().get_account_info()
        info.update({
            "type": "PremiumAccount",
            "overdraft_limit": self.overdraft_limit,
            "commission": self.commission,
            "available_balance": self._balance + self.overdraft_limit,
        })
        return info

    def __str__(self):
        last4 = self.account_id[-4:]
        available = self._balance + self.overdraft_limit
        return (
            f"Премиум счёт | Клиент: {self.owner} | "
            f"Номер: ****{last4} | Статус: {self.status.value} | "
            f"Баланс: {self._balance:.2f} {self.currency} | "
            f"Овердрафт: {self.overdraft_limit:.2f} | Комиссия: {self.commission:.2f} | "
            f"Доступно: {available:.2f}"
        )


class InvestmentAccount(BankAccount):
    ALLOWED_ASSETS = {"stocks", "bonds", "etf"}

    def __init__(
        self,
        owner: str,
        account_id: str = None,
        balance: float = 0.0,
        currency: str = "RUB",
    ):
        super().__init__(owner, account_id, balance, currency)
        self.portfolio: Dict[str, float] = {asset: 0.0 for asset in self.ALLOWED_ASSETS}

    def invest(self, asset_type: str, amount: float):
        """Перевести средства с баланса в портфель."""
        self._check_status()
        self._validate_amount(amount)
        asset_type = asset_type.lower()
        if asset_type not in self.ALLOWED_ASSETS:
            raise InvalidOperationError(
                f"Недопустимый тип актива. Разрешены: {', '.join(self.ALLOWED_ASSETS)}"
            )
        if amount > self._balance:
            raise InsufficientFundsError("Недостаточно средств на счёте для инвестиции")
        new_portfolio_value = self.portfolio[asset_type] + amount
        if not _is_finite_number(new_portfolio_value):
            raise InvalidOperationError(
                "Сумма в портфеле должна оставаться конечным числом"
            )
        if _same_numeric_value(
            new_portfolio_value, self.portfolio[asset_type]
        ):
            raise InvalidOperationError(
                "Сумма слишком мала для изменения портфеля"
            )
        new_portfolio_total = sum(self.portfolio.values()) + amount
        if not _is_finite_number(new_portfolio_total):
            raise InvalidOperationError(
                "Стоимость портфеля должна оставаться конечным числом"
            )
        new_balance = self._balance - amount
        if not _is_finite_number(new_balance):
            raise InvalidOperationError(
                "Баланс после инвестирования должен оставаться конечным числом"
            )
        if _same_numeric_value(new_balance, self._balance):
            raise InvalidOperationError(
                "Сумма слишком мала для изменения баланса"
            )
        self._balance = new_balance
        self.portfolio[asset_type] = new_portfolio_value
        return self.portfolio[asset_type]

    def project_yearly_growth(self, growth_rates: Dict[str, float]) -> float:
        """Рассчитывает ожидаемый годовой прирост портфеля."""
        self._check_status()
        total_growth = 0.0
        for asset, amount in self.portfolio.items():
            if amount <= 0:
                continue
            rate = growth_rates.get(asset)
            if rate is None:
                raise InvalidOperationError(f"Не указана ставка для актива '{asset}'")
            if not _is_finite_number(rate) or rate < 0:
                raise InvalidOperationError(
                    "Ставка должна быть конечным неотрицательным числом"
                )
            total_growth += amount * rate
        if not _is_finite_number(total_growth):
            raise InvalidOperationError(
                "Ожидаемый прирост должен быть конечным числом"
            )
        return total_growth

    def withdraw(self, amount: float):
        return super().withdraw(amount)

    def get_account_info(self) -> dict:
        info = super().get_account_info()
        info.update({
            "type": "InvestmentAccount",
            "portfolio": self.portfolio.copy(),
            "portfolio_total": sum(self.portfolio.values()),
        })
        return info

    def __str__(self):
        last4 = self.account_id[-4:]
        portfolio_str = ", ".join(f"{k}: {v:.2f}" for k, v in self.portfolio.items() if v > 0) or "пусто"
        return (
            f"Инвестиционный счёт | Клиент: {self.owner} | "
            f"Номер: ****{last4} | Статус: {self.status.value} | "
            f"Баланс: {self._balance:.2f} {self.currency} | "
            f"Портфель: {portfolio_str}"
        )
