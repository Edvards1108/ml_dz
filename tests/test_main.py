import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from models import (
    SavingsAccount,
    PremiumAccount,
    InvestmentAccount,
    InsufficientFundsError,
    InvalidOperationError,
)
from models.day3 import Bank, ClientLockedError, UnderageClientError, AuthenticationError, NightOperationError
from models.day4 import (
    Transaction,
    TransactionQueue,
    TransactionProcessor,
    TransactionType,
    TransactionStatus,
)


def test_savings_account():
    acc = SavingsAccount("Test", min_balance=100, monthly_rate=0.01, balance=500)
    interest = acc.apply_monthly_interest()
    assert abs(interest - 5.0) < 0.01
    assert abs(acc._balance - 505.0) < 0.01

    try:
        acc.withdraw(450)
        assert False, "Должно было выбросить исключение"
    except InsufficientFundsError:
        pass

    acc.withdraw(200)
    assert abs(acc._balance - 305.0) < 0.01
    print("SavingsAccount tests passed")


def test_premium_account():
    acc = PremiumAccount("Test", overdraft_limit=1000, commission=50, balance=200)
    acc.withdraw(500)
    assert acc._balance < 0
    print("PremiumAccount tests passed")


def test_investment_account():
    acc = InvestmentAccount("Test", balance=1000)
    acc.invest("stocks", 400)
    acc.invest("etf", 300)
    assert acc.portfolio["stocks"] == 400
    assert acc._balance == 300

    growth = acc.project_yearly_growth({"stocks": 0.10, "bonds": 0.04, "etf": 0.07})
    expected = 400 * 0.10 + 300 * 0.07
    assert abs(growth - expected) < 0.01

    try:
        acc.invest("crypto", 100)
        assert False, "Должно было выбросить исключение"
    except InvalidOperationError:
        pass

    print("InvestmentAccount tests passed")


def test_day3_client_and_bank():
    bank = Bank("Test Bank")

    # Возраст < 18
    try:
        bank.add_client("Minor", age=17)
        assert False, "Должен быть отказ"
    except UnderageClientError:
        pass

    # Нормальный клиент
    client = bank.add_client("Иван Иванов", age=30, pin="1111")
    assert client.age == 30
    assert client.client_id in bank.clients

    # Открытие счетов
    acc1 = bank.open_account(client.client_id, "BankAccount", balance=1000)
    acc2 = bank.open_account(client.client_id, "SavingsAccount", balance=2000, min_balance=100)
    assert len(client.account_numbers) == 2

    # Успешная аутентификация
    assert bank.authenticate_client(client.client_id, "1111") is True

    # 3 неверные попытки → блокировка
    for _ in range(2):
        try:
            bank.authenticate_client(client.client_id, "wrong")
        except AuthenticationError:
            pass
    try:
        bank.authenticate_client(client.client_id, "wrong")
        assert False, "Должна быть блокировка"
    except ClientLockedError:
        pass
    assert client.status.value == "заблокирован"

    # Заморозка
    bank.freeze_account(acc1.account_id)
    assert acc1.status.value == "замороженный"
    bank.unfreeze_account(acc1.account_id)

    # Ночной запрет
    Bank.FORCE_NIGHT = True
    try:
        bank.open_account(client.client_id, "BankAccount")
        assert False, "Должен быть ночной запрет"
    except NightOperationError:
        pass
    Bank.FORCE_NIGHT = False

    print("Day 3 Client/Bank tests passed")


def test_day4_transactions():
    bank = Bank("Test Bank")
    c1 = bank.add_client("Алиса", 30, pin="1111")
    c2 = bank.add_client("Борис", 35, pin="2222")

    acc1 = bank.open_account(c1.client_id, "BankAccount", balance=10000, currency="RUB")
    acc2 = bank.open_account(c2.client_id, "BankAccount", balance=5000, currency="RUB")

    queue = TransactionQueue()
    processor = TransactionProcessor(bank.accounts)

    # Несколько переводов
    for i in range(3):
        tx = Transaction(
            TransactionType.TRANSFER,
            500 + i * 100,
            "RUB",
            sender_id=acc1.account_id,
            recipient_id=acc2.account_id,
            priority=i,
        )
        queue.add(tx)

    # Внешний перевод с комиссией
    tx_ext = Transaction(
        TransactionType.EXTERNAL,
        2000,
        "RUB",
        sender_id=acc1.account_id,
        recipient_id=acc2.account_id,
        priority=0,
    )
    queue.add(tx_ext)

    # Обработка
    processed = processor.process_queue(queue)
    assert len(processed) >= 3

    completed = [t for t in processed if t.status == TransactionStatus.COMPLETED]
    assert len(completed) >= 2

    # Комиссия на внешнем
    assert tx_ext.commission > 0 or tx_ext.status == TransactionStatus.FAILED

    # Замороженный счёт
    bank.freeze_account(acc2.account_id)
    tx_frozen = Transaction(
        TransactionType.TRANSFER,
        100,
        "RUB",
        sender_id=acc1.account_id,
        recipient_id=acc2.account_id,
    )
    success = processor.process(tx_frozen)
    assert not success
    assert tx_frozen.status in (TransactionStatus.FAILED, TransactionStatus.PENDING)

    print("Day 4 Transaction tests passed")


if __name__ == "__main__":
    test_savings_account()
    test_premium_account()
    test_investment_account()
    test_day3_client_and_bank()
    test_day4_transactions()
    print("\nВсе тесты пройдены!")