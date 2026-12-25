import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from models import (
    AccountFrozenError,
    AccountStatus,
    BankAccount,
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


def test_bank_account_active_frozen_and_negative_balance():
    active = BankAccount("Активный клиент", balance=1000.0)
    assert active.status == AccountStatus.ACTIVE
    assert active.deposit(500.0) == 1500.0
    assert active.withdraw(300.0) == 1200.0
    assert active.can_withdraw(1200.0) is True
    assert active.can_withdraw(1200.01) is False

    frozen = BankAccount("Замороженный клиент", balance=500.0)
    frozen.freeze()
    assert frozen.status == AccountStatus.FROZEN

    try:
        frozen.deposit(100.0)
        assert False, "Пополнение замороженного счёта должно быть запрещено"
    except AccountFrozenError:
        pass

    try:
        frozen.withdraw(100.0)
        assert False, "Снятие с замороженного счёта должно быть запрещено"
    except AccountFrozenError:
        pass

    frozen.unfreeze()
    assert frozen.status == AccountStatus.ACTIVE

    for account_class in (BankAccount, SavingsAccount, PremiumAccount, InvestmentAccount):
        try:
            account_class("Отрицательный баланс", balance=-1.0)
            assert False, f"{account_class.__name__} принял отрицательный баланс"
        except InvalidOperationError:
            pass

    premium = PremiumAccount(
        "Премиум клиент", overdraft_limit=1000.0, commission=50.0, balance=0.0
    )
    assert premium.withdraw(100.0) == -150.0

    print("BankAccount Day 1 tests passed")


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


def test_multiple_accounts_of_each_type():
    savings_accounts = [
        SavingsAccount("Сберегательный 1", min_balance=100, monthly_rate=0.01, balance=500),
        SavingsAccount("Сберегательный 2", min_balance=200, monthly_rate=0.02, balance=1000),
    ]
    assert abs(savings_accounts[0].apply_monthly_interest() - 5.0) < 0.01
    assert abs(savings_accounts[0].withdraw(200) - 305.0) < 0.01
    assert abs(savings_accounts[1].apply_monthly_interest() - 20.0) < 0.01
    assert abs(savings_accounts[1].withdraw(820) - 200.0) < 0.01

    premium_accounts = [
        PremiumAccount("Премиум 1", overdraft_limit=1000, commission=50, balance=200),
        PremiumAccount("Премиум 2", overdraft_limit=5000, commission=100, balance=1000),
    ]
    assert abs(premium_accounts[0].withdraw(500) - (-350.0)) < 0.01
    assert abs(premium_accounts[1].withdraw(1500) - (-600.0)) < 0.01

    investment_accounts = [
        InvestmentAccount("Инвестор 1", balance=1000),
        InvestmentAccount("Инвестор 2", balance=2000),
    ]
    investment_accounts[0].invest("stocks", 400)
    investment_accounts[0].invest("etf", 300)
    investment_accounts[1].invest("bonds", 500)
    assert investment_accounts[0].portfolio["stocks"] == 400
    assert investment_accounts[1].portfolio["bonds"] == 500
    assert investment_accounts[0]._balance == 300
    assert investment_accounts[1]._balance == 1500

    print("Multiple accounts of each type tests passed")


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


def test_processor_respects_account_withdrawal_rules():
    savings = SavingsAccount(
        "Сберегательный", min_balance=100, balance=500.0
    )
    assert savings.can_withdraw(400.0) is True
    assert savings.can_withdraw(400.01) is False

    savings_processor = TransactionProcessor({savings.account_id: savings})
    savings_tx = Transaction(
        TransactionType.WITHDRAW,
        400.0,
        "RUB",
        sender_id=savings.account_id,
    )
    assert savings_processor.process(savings_tx) is True
    assert savings_tx.status == TransactionStatus.COMPLETED
    assert abs(savings._balance - 100.0) < 0.01

    premium = PremiumAccount(
        "Премиум", overdraft_limit=1000.0, commission=50.0, balance=0.0
    )
    assert premium.can_withdraw(950.0) is True
    assert premium.can_withdraw(951.0) is False

    premium_processor = TransactionProcessor({premium.account_id: premium})
    premium_tx = Transaction(
        TransactionType.WITHDRAW,
        950.0,
        "RUB",
        sender_id=premium.account_id,
    )
    assert premium_processor.process(premium_tx) is True
    assert premium_tx.status == TransactionStatus.COMPLETED
    assert abs(premium._balance - (-1000.0)) < 0.01

    print("Processor account withdrawal rules tests passed")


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


def test_queue_retries_then_fails():
    account = BankAccount("Клиент без денег", balance=0.0)
    queue = TransactionQueue()
    processor = TransactionProcessor({account.account_id: account})

    tx = Transaction(
        TransactionType.WITHDRAW,
        100.0,
        "RUB",
        sender_id=account.account_id,
    )
    queue.add(tx)
    processed = processor.process_queue(queue)

    assert processed == [tx]
    assert tx.status == TransactionStatus.FAILED
    assert tx.retry_count == processor.MAX_RETRIES + 1
    assert len(processor.error_log) == tx.retry_count
    assert queue.pending_count() == 0
    assert queue.get_next() is None
    print("Queue retry tests passed")


def test_day4_ten_transactions_in_queue():
    sender = BankAccount("Отправитель", account_id="ACC-A", balance=100000.0)
    recipient = BankAccount("Получатель", account_id="ACC-B", balance=0.0)
    queue = TransactionQueue()
    processor = TransactionProcessor({
        sender.account_id: sender,
        recipient.account_id: recipient,
    })

    transactions = []
    for index, amount in enumerate((100, 200, 300, 400, 500, 600)):
        tx = Transaction(
            TransactionType.TRANSFER,
            amount,
            "RUB",
            sender_id=sender.account_id,
            recipient_id=recipient.account_id,
            priority=index,
        )
        transactions.append(tx)
        queue.add(tx)

    for amount, priority in ((100, 0), (200, 1)):
        tx = Transaction(
            TransactionType.DEPOSIT,
            amount,
            "RUB",
            recipient_id=recipient.account_id,
            priority=priority,
        )
        transactions.append(tx)
        queue.add(tx)

    tx = Transaction(
        TransactionType.WITHDRAW,
        50,
        "RUB",
        sender_id=sender.account_id,
        priority=0,
    )
    transactions.append(tx)
    queue.add(tx)

    external_tx = Transaction(
        TransactionType.EXTERNAL,
        1000,
        "RUB",
        sender_id=sender.account_id,
        recipient_id=recipient.account_id,
        priority=2,
    )
    transactions.append(external_tx)
    queue.add(external_tx)

    assert len(transactions) == 10
    assert len(queue.all_transactions()) == 10

    processed = processor.process_queue(queue)
    assert len(processed) == 10
    assert all(t.status == TransactionStatus.COMPLETED for t in transactions)
    assert queue.pending_count() == 0
    assert queue.get_next() is None
    assert abs(external_tx.commission - 10.0) < 0.01
    assert abs(sender._balance - 96840.0) < 0.01
    assert abs(recipient._balance - 3400.0) < 0.01

    print("Day 4 ten-transactions queue test passed")


if __name__ == "__main__":
    test_bank_account_active_frozen_and_negative_balance()
    test_savings_account()
    test_premium_account()
    test_investment_account()
    test_multiple_accounts_of_each_type()
    test_day3_client_and_bank()
    test_processor_respects_account_withdrawal_rules()
    test_day4_transactions()
    test_queue_retries_then_fails()
    test_day4_ten_transactions_in_queue()
    print("\nВсе тесты пройдены!")
