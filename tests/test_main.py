import sys
import uuid
from datetime import datetime, timedelta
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
from models.day5 import (
    AuditLevel,
    AuditLog,
    AuditReporter,
    RiskAnalyzer,
    RiskLevel,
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


def test_day5_risk_analyzer_detects_each_factor():
    day = datetime(2025, 1, 15, 12, 0)

    large_analyzer = RiskAnalyzer()
    large_tx = Transaction(
        TransactionType.WITHDRAW, 100_000, "RUB", sender_id="ACC-LARGE"
    )
    large_tx.created_at = day
    large_result = large_analyzer.assess(large_tx)
    assert large_result.level == RiskLevel.HIGH
    assert large_result.score == 3
    assert large_result.reasons == [RiskAnalyzer.REASON_LARGE_AMOUNT]
    assert large_result.blocked is True

    currency_tx = Transaction(
        TransactionType.WITHDRAW, 1200, "USD", sender_id="ACC-CURRENCY"
    )
    currency_tx.created_at = day
    currency_result = RiskAnalyzer().assess(currency_tx)
    assert currency_result.level == RiskLevel.HIGH
    assert RiskAnalyzer.REASON_LARGE_AMOUNT in currency_result.reasons

    frequent_analyzer = RiskAnalyzer()
    frequent_results = []
    for minute in range(3):
        tx = Transaction(
            TransactionType.WITHDRAW, 1000, "RUB", sender_id="ACC-FREQUENT"
        )
        tx.created_at = day + timedelta(minutes=minute)
        frequent_results.append(frequent_analyzer.assess(tx))
    assert [result.level for result in frequent_results] == [
        RiskLevel.LOW,
        RiskLevel.LOW,
        RiskLevel.HIGH,
    ]
    assert frequent_results[2].reasons == [
        RiskAnalyzer.REASON_FREQUENT_OPERATIONS
    ]

    new_analyzer = RiskAnalyzer()
    first_transfer = Transaction(
        TransactionType.TRANSFER,
        1000,
        "RUB",
        sender_id="ACC-NEW",
        recipient_id="RECIPIENT-NEW",
    )
    first_transfer.created_at = day
    first_assessment = new_analyzer.assess(first_transfer)
    assert first_assessment.level == RiskLevel.MEDIUM
    assert first_assessment.score == 1
    assert first_assessment.reasons == [RiskAnalyzer.REASON_NEW_RECIPIENT]
    assert first_assessment.blocked is False
    assert new_analyzer.assess(first_transfer) is first_assessment

    second_transfer = Transaction(
        TransactionType.TRANSFER,
        1000,
        "RUB",
        sender_id="ACC-NEW",
        recipient_id="RECIPIENT-NEW",
    )
    second_transfer.created_at = day + timedelta(minutes=15)
    second_assessment = new_analyzer.assess(second_transfer)
    assert second_assessment.level == RiskLevel.LOW
    assert second_assessment.reasons == []

    night_analyzer = RiskAnalyzer()
    night_tx = Transaction(
        TransactionType.WITHDRAW, 1000, "RUB", sender_id="ACC-NIGHT"
    )
    night_tx.created_at = datetime(2025, 1, 15, 0, 0)
    night_assessment = night_analyzer.assess(night_tx)
    assert night_assessment.level == RiskLevel.MEDIUM
    assert night_assessment.reasons == [RiskAnalyzer.REASON_NIGHT_OPERATION]

    morning_tx = Transaction(
        TransactionType.WITHDRAW, 1000, "RUB", sender_id="ACC-MORNING"
    )
    morning_tx.created_at = datetime(2025, 1, 15, 5, 0)
    assert night_analyzer.assess(morning_tx).level == RiskLevel.LOW

    print("Day 5 risk analyzer tests passed")


def test_day5_audit_log_levels_filter_and_file():
    suffix = uuid.uuid4().hex
    tests_dir = Path(__file__).parent
    path = tests_dir / f"tmp_audit_{suffix}.jsonl"
    another_path = tests_dir / f"tmp_audit_copy_{suffix}.jsonl"

    try:
        log = AuditLog(file_path=path)
        first_time = datetime(2025, 1, 15, 10, 0)
        second_time = first_time + timedelta(hours=1)

        log.info(
            "transaction_completed",
            "Операция выполнена",
            client_id="CL-1",
            tx_id="TX-1",
            timestamp=first_time,
        )
        log.warning(
            "risk_assessment",
            "Средний риск",
            client_id="CL-1",
            tx_id="TX-1",
            details={"risk_level": "MEDIUM"},
            timestamp=first_time + timedelta(minutes=1),
        )
        log.error(
            "transaction_error",
            "Недостаточно средств",
            client_id="CL-2",
            tx_id="TX-2",
            details={"error": "Недостаточно средств"},
            timestamp=second_time,
        )
        log.critical(
            "risk_assessment",
            "Операция заблокирована",
            client_id="CL-1",
            tx_id="TX-3",
            details={"risk_level": "HIGH"},
            timestamp=second_time + timedelta(minutes=1),
        )

        assert len(log) == 4
        assert path.exists()
        assert len(path.read_text(encoding="utf-8").splitlines()) == 4
        assert len(log.filter(level=AuditLevel.WARNING)) == 1
        assert len(log.filter(min_level=AuditLevel.ERROR)) == 2
        assert len(log.filter(client_id="CL-1")) == 3
        assert len(log.filter(tx_id="TX-1")) == 2
        assert len(
            log.filter(event="risk_assessment", min_level=AuditLevel.WARNING)
        ) == 2
        assert len(log.filter(since=second_time)) == 2
        assert len(
            log.filter(
                since=first_time,
                until=first_time + timedelta(minutes=1),
            )
        ) == 2

        restored = AuditLog.load_from_file(path)
        assert restored.all_records() == log.all_records()

        restored.info("transaction_completed", "Ещё одна операция")
        assert len(AuditLog(file_path=path)) == 5

        memory_log = AuditLog()
        memory_log.info("manual", "Сохранение из памяти")
        memory_log.save_to_file(another_path)
        assert AuditLog.load_from_file(another_path).all_records() == (
            memory_log.all_records()
        )
    finally:
        path.unlink(missing_ok=True)
        another_path.unlink(missing_ok=True)

    print("Day 5 audit log tests passed")


def test_day5_bank_blocks_high_risk_and_builds_reports():
    bank = Bank("Risk Bank")
    alice = bank.add_client("Алиса", 30, pin="1111")
    boris = bank.add_client("Борис", 35, pin="2222")
    alice_account = bank.open_account(
        alice.client_id, "BankAccount", balance=500_000.0, currency="RUB"
    )
    boris_account = bank.open_account(
        boris.client_id, "BankAccount", balance=0.0, currency="RUB"
    )
    moment = datetime(2025, 1, 15, 12, 0)

    first_tx = Transaction(
        TransactionType.TRANSFER,
        100.0,
        "RUB",
        sender_id=alice_account.account_id,
        recipient_id=boris_account.account_id,
    )
    first_tx.created_at = moment
    assert bank.process_transaction(first_tx) is True
    assert first_tx.status == TransactionStatus.COMPLETED

    second_tx = Transaction(
        TransactionType.TRANSFER,
        200.0,
        "RUB",
        sender_id=alice_account.account_id,
        recipient_id=boris_account.account_id,
    )
    second_tx.created_at = moment + timedelta(minutes=1)
    assert bank.process_transaction(second_tx) is True
    assert second_tx.status == TransactionStatus.COMPLETED

    frequent_tx = Transaction(
        TransactionType.TRANSFER,
        300.0,
        "RUB",
        sender_id=alice_account.account_id,
        recipient_id=boris_account.account_id,
    )
    frequent_tx.created_at = moment + timedelta(minutes=2)
    assert bank.process_transaction(frequent_tx) is False
    assert frequent_tx.status == TransactionStatus.FAILED
    assert frequent_tx.retry_count == 0
    assert RiskAnalyzer.REASON_FREQUENT_OPERATIONS in frequent_tx.rejection_reason

    large_tx = Transaction(
        TransactionType.TRANSFER,
        100_000.0,
        "RUB",
        sender_id=alice_account.account_id,
        recipient_id=boris_account.account_id,
    )
    large_tx.created_at = moment + timedelta(minutes=15)
    assert bank.process_transaction(large_tx) is False
    assert large_tx.status == TransactionStatus.FAILED
    assert large_tx.retry_count == 0
    assert RiskAnalyzer.REASON_LARGE_AMOUNT in large_tx.rejection_reason

    assert abs(alice_account._balance - 499_700.0) < 0.01
    assert abs(boris_account._balance - 300.0) < 0.01

    try:
        bank.authenticate_client(alice.client_id, "0000")
        assert False, "Неверный PIN должен приводить к AuthenticationError"
    except AuthenticationError:
        pass

    failed_tx = Transaction(
        TransactionType.WITHDRAW,
        1000.0,
        "RUB",
        sender_id=boris_account.account_id,
    )
    failed_tx.created_at = moment + timedelta(hours=1)
    assert bank.process_transaction(failed_tx) is False
    assert failed_tx.status == TransactionStatus.PENDING
    assert failed_tx.retry_count == 1
    assert abs(boris_account._balance - 300.0) < 0.01

    reporter = AuditReporter(bank.audit_log)
    suspicious = reporter.suspicious_operations()
    assert {record.tx_id for record in suspicious} == {
        first_tx.tx_id,
        frequent_tx.tx_id,
        large_tx.tx_id,
    }

    profile = reporter.client_risk_profile(alice.client_id)
    assert profile["operations_checked"] == 4
    assert profile["suspicious_count"] == 3
    assert profile["risk_counts"] == {"LOW": 1, "MEDIUM": 1, "HIGH": 2}
    assert profile["highest_risk"] == "HIGH"
    assert profile["reason_counts"] == {
        RiskAnalyzer.REASON_NEW_RECIPIENT: 1,
        RiskAnalyzer.REASON_FREQUENT_OPERATIONS: 1,
        RiskAnalyzer.REASON_LARGE_AMOUNT: 1,
    }

    errors = reporter.error_statistics()
    assert errors["total"] == 4
    assert errors["by_level"] == {"ERROR": 2, "CRITICAL": 2}
    assert errors["by_event"] == {
        "risk_assessment": 2,
        "authentication_failed": 1,
        "transaction_error": 1,
    }
    assert sum(errors["by_reason"].values()) == 4
    assert len(errors["by_reason"]) == 3
    assert errors["by_reason"]["Операция заблокирована: высокий риск"] == 2

    print("Day 5 bank risk blocking and reports tests passed")


def test_day5_bank_process_queue_blocks_high_risk():
    bank = Bank("Queue Risk Bank")
    alice = bank.add_client("Алиса", 30, pin="1111")
    boris = bank.add_client("Борис", 35, pin="2222")
    sender = bank.open_account(
        alice.client_id, "BankAccount", balance=500_000.0, currency="RUB"
    )
    recipient = bank.open_account(
        boris.client_id, "BankAccount", balance=0.0, currency="RUB"
    )

    queue = TransactionQueue()
    high_tx = Transaction(
        TransactionType.TRANSFER,
        100_000.0,
        "RUB",
        sender_id=sender.account_id,
        recipient_id=recipient.account_id,
        priority=0,
    )
    low_tx = Transaction(
        TransactionType.DEPOSIT,
        100.0,
        "RUB",
        recipient_id=recipient.account_id,
        priority=1,
    )
    high_tx.created_at = datetime(2025, 1, 15, 12, 0)
    low_tx.created_at = high_tx.created_at
    queue.add(high_tx)
    queue.add(low_tx)

    processed = bank.process_queue(queue)
    assert len(processed) == 2
    assert high_tx.status == TransactionStatus.FAILED
    assert high_tx.retry_count == 0
    assert low_tx.status == TransactionStatus.COMPLETED
    assert abs(sender._balance - 500_000.0) < 0.01
    assert abs(recipient._balance - 100.0) < 0.01
    assert queue.pending_count() == 0

    print("Day 5 bank queue risk blocking test passed")


def test_day2_parameter_validation():
    for invalid_rate in (-0.01, True):
        try:
            SavingsAccount(
                "Test", min_balance=100, monthly_rate=invalid_rate, balance=500
            )
            assert False, "Отрицательная или булева ставка должна быть отклонена"
        except InvalidOperationError:
            pass

    savings = SavingsAccount(
        "Test", min_balance=100, monthly_rate=0, balance=500
    )
    assert savings.apply_monthly_interest() == 0
    assert savings._balance == 500

    for invalid_parameters in (
        {"commission": -1},
        {"commission": True},
        {"overdraft_limit": -1},
        {"overdraft_limit": True},
    ):
        try:
            PremiumAccount("Test", **invalid_parameters)
            assert False, "Некорректные параметры PremiumAccount должны быть отклонены"
        except InvalidOperationError:
            pass

    premium = PremiumAccount(
        "Test", overdraft_limit=0, commission=0, balance=100
    )
    assert premium.overdraft_limit == 0
    assert premium.commission == 0
    assert premium.withdraw(50) == 50

    print("Day 2 parameter validation tests passed")


def test_bank_open_account_owner_cannot_be_overridden():
    bank = Bank("Test Bank")
    client = bank.add_client("Алиса", 30, pin="1111")

    account = bank.open_account(
        client.client_id,
        "BankAccount",
        balance=500,
        owner="Другой человек",
    )

    assert account.owner == client.full_name
    assert account.account_id in client.account_numbers
    assert bank.accounts[account.account_id] is account

    print("Bank open_account owner protection test passed")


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
    test_day5_risk_analyzer_detects_each_factor()
    test_day5_audit_log_levels_filter_and_file()
    test_day5_bank_blocks_high_risk_and_builds_reports()
    test_day5_bank_process_queue_blocks_high_risk()
    test_day2_parameter_validation()
    test_bank_open_account_owner_cannot_be_overridden()
    print("\nВсе тесты пройдены!")
