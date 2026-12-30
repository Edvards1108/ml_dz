import sys
import uuid
import csv
import json
from collections import Counter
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
from day6_demo import BankSimulation, SimulationReport
from models.day7 import ReportBuilder


class ManualClock:
    """Часы для воспроизводимых тестов банковских операций."""

    def __init__(self, initial: datetime) -> None:
        self.now = initial

    def __call__(self) -> datetime:
        return self.now


class SequenceClock(ManualClock):
    """Часы, отдающие заранее заданные значения на следующие вызовы."""

    def __init__(self, initial: datetime) -> None:
        super().__init__(initial)
        self.sequence = []

    def __call__(self) -> datetime:
        if self.sequence:
            return self.sequence.pop(0)
        return self.now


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
    bank = Bank(
        "Test Bank", clock=ManualClock(datetime(2025, 1, 15, 12, 0))
    )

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
    bank = Bank(
        "Test Bank", clock=ManualClock(datetime(2025, 1, 15, 12, 0))
    )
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
    assert abs(external_tx.total_amount() - 1010.0) < 0.01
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
    clock = ManualClock(datetime(2025, 1, 15, 12, 0))
    bank = Bank("Risk Bank", clock=clock)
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
    clock.now = moment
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
    clock.now = moment + timedelta(minutes=1)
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
    clock.now = moment + timedelta(minutes=2)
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
    clock.now = moment + timedelta(minutes=15)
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
    clock.now = moment + timedelta(hours=1)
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
    bank = Bank(
        "Queue Risk Bank",
        clock=ManualClock(datetime(2025, 1, 15, 12, 0)),
    )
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
    bank = Bank(
        "Test Bank", clock=ManualClock(datetime(2025, 1, 15, 12, 0))
    )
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


def test_day6_complex_demo_counts_and_reports():
    simulation = BankSimulation()
    assert len(simulation.bank.clients) == 8
    assert len(simulation.bank.accounts) == 12
    assert len(simulation.transactions) == 40
    assert len(simulation.queue.all_transactions()) == 40
    assert len(
        simulation.bank.audit_log.filter(event="transaction_enqueued")
    ) == 40

    report = simulation.run()
    assert isinstance(report, SimulationReport)

    stats = report.transaction_statistics
    assert stats["total"] == 40
    assert stats["completed"] == 30
    assert stats["failed"] == 10
    assert stats["pending"] == 0
    assert stats["suspicious"] == 9
    assert stats["blocked"] == 5
    assert sum(stats["by_status"].values()) == 40
    assert sum(stats["by_type"].values()) == 40

    assert len(simulation.processed) == 40
    assert simulation.queue.pending_count() == 0
    assert len(simulation.balance_history) == 41
    assert all(
        tx.status in (TransactionStatus.COMPLETED, TransactionStatus.FAILED)
        for tx in simulation.processed
    )

    risk_levels = Counter(
        record.details.get("risk_level")
        for record in simulation.bank.audit_log.filter(
            event="risk_assessment"
        )
    )
    assert risk_levels["LOW"] == 30
    assert risk_levels["MEDIUM"] == 4
    assert risk_levels["HIGH"] == 5

    assert len(report.top_clients) == 3
    totals = [total for _, total in report.top_clients]
    assert totals == sorted(totals, reverse=True)
    assert report.top_clients == simulation.get_top_clients(3)
    assert report.total_balance == simulation.bank.get_total_balance()

    print("Day 6 complex demo and report tests passed")


def test_day6_client_scenario():
    simulation = BankSimulation()
    simulation.run()

    client = simulation.clients[0]
    scenario = simulation.client_scenario(client.client_id)
    account_ids = {
        account.account_id for account in scenario["accounts"]
    }

    assert scenario["client"] is client
    assert len(account_ids) == 2
    assert scenario["accounts"] == simulation.bank.get_client_accounts(
        client.client_id
    )

    history = scenario["history"]
    assert history
    assert all(
        tx.sender_id in account_ids or tx.recipient_id in account_ids
        for tx in history
    )
    assert any(tx.status == TransactionStatus.COMPLETED for tx in history)
    assert any(tx.status == TransactionStatus.FAILED for tx in history)

    suspicious = scenario["suspicious_operations"]
    assert suspicious
    assert all(
        record.client_id == client.client_id
        and record.event == "risk_assessment"
        for record in suspicious
    )

    print("Day 6 client scenario tests passed")


def test_day7_reports_exports_and_charts():
    simulation = BankSimulation()
    simulation.run()
    output_dir = Path(__file__).parent
    json_path = output_dir / f"tmp_day7_{uuid.uuid4().hex}.json"

    try:
        builder = ReportBuilder(simulation, output_dir=output_dir)
        client = simulation.clients[0]

        client_text = builder.build_client_report(client.client_id)
        bank_text = builder.build_bank_report()
        risk_text = builder.build_risk_report()

        assert "ОТЧЁТ ПО КЛИЕНТУ" in client_text
        assert client.full_name in client_text
        assert "ОТЧЁТ ПО БАНКУ" in bank_text
        assert "Всего транзакций: 40" in bank_text
        assert "ОТЧЁТ ПО РИСКАМ" in risk_text
        assert len(builder.build_all_text_reports()) == 3

        json_path = builder.export_to_json(json_path)
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        assert payload["bank_report"]["clients_count"] == 8
        bank_stats = payload["bank_report"]["transaction_statistics"]
        assert bank_stats["completed"] == 30
        assert bank_stats["suspicious"] == 9
        assert payload["risk_report"]["risk_levels"]["HIGH"] == 5
        assert payload["risk_report"]["blocked_count"] == 5
        assert len(payload["client_reports"]) == 8
        client_history = payload["client_reports"][client.client_id]["history"]
        expected_history = simulation.client_scenario(client.client_id)["history"]
        assert len(client_history) == len(expected_history)

        csv_paths = builder.export_to_csv(output_dir)
        by_name = {path.name: path for path in csv_paths}
        assert set(by_name) == {
            "clients.csv",
            "accounts.csv",
            "transactions.csv",
            "risks.csv",
        }

        with by_name["clients.csv"].open(encoding="utf-8", newline="") as stream:
            assert len(list(csv.DictReader(stream))) == 8
        with by_name["accounts.csv"].open(encoding="utf-8", newline="") as stream:
            assert len(list(csv.DictReader(stream))) == 12
        with by_name["transactions.csv"].open(encoding="utf-8", newline="") as stream:
            assert len(list(csv.DictReader(stream))) == 40
        with by_name["risks.csv"].open(encoding="utf-8", newline="") as stream:
            assert len(list(csv.DictReader(stream))) == 39

        chart_paths = builder.save_charts(output_dir)
        assert len(chart_paths) == 5
        assert {path.name for path in chart_paths} == {
            "account_types_pie.png",
            "transaction_statuses_bar.png",
            "balance_history_line.png",
            "risk_levels_pie.png",
            "risk_reasons_bar.png",
        }
        for path in chart_paths:
            content = path.read_bytes()
            assert len(content) > 1000
            assert content[:8] == b"\x89PNG\r\n\x1a\n"
    finally:
        json_path.unlink(missing_ok=True)
        for filename in (
            "clients.csv",
            "accounts.csv",
            "transactions.csv",
            "risks.csv",
            "account_types_pie.png",
            "transaction_statuses_bar.png",
            "balance_history_line.png",
            "risk_levels_pie.png",
            "risk_reasons_bar.png",
        ):
            (output_dir / filename).unlink(missing_ok=True)

    print("Day 7 reports, export and chart tests passed")


def test_processor_does_not_reexecute_terminal_or_early_delayed():
    now = datetime(2025, 1, 15, 12, 0)
    clock = ManualClock(now)
    account = BankAccount("Test", balance=100.0)
    processor = TransactionProcessor(
        {account.account_id: account}, clock=clock
    )

    deposit = Transaction(
        TransactionType.DEPOSIT,
        50.0,
        "RUB",
        recipient_id=account.account_id,
    )
    assert processor.process(deposit) is True
    assert account._balance == 150.0
    assert processor.process(deposit) is False
    assert account._balance == 150.0
    assert deposit.status == TransactionStatus.COMPLETED

    for final_status in (
        TransactionStatus.CANCELLED,
        TransactionStatus.FAILED,
        TransactionStatus.PROCESSING,
    ):
        tx = Transaction(
            TransactionType.DEPOSIT,
            10.0,
            "RUB",
            recipient_id=account.account_id,
        )
        tx.status = final_status
        assert processor.process(tx) is False
        assert tx.status == final_status
        assert account._balance == 150.0

    queue = TransactionQueue()
    cancelled = Transaction(
        TransactionType.DEPOSIT,
        20.0,
        "RUB",
        recipient_id=account.account_id,
    )
    queue.add(cancelled)
    assert queue.cancel(cancelled.tx_id) is True
    assert processor.process(cancelled) is False
    assert cancelled.status == TransactionStatus.CANCELLED
    assert account._balance == 150.0

    delayed = Transaction(
        TransactionType.DEPOSIT,
        25.0,
        "RUB",
        recipient_id=account.account_id,
        delayed_until=now + timedelta(minutes=5),
    )
    assert processor.process(delayed) is False
    assert delayed.status == TransactionStatus.DELAYED
    assert account._balance == 150.0

    clock.now = now + timedelta(minutes=5)
    assert processor.process(delayed) is True
    assert delayed.status == TransactionStatus.COMPLETED
    assert account._balance == 175.0

    print("Processor status and delayed guard tests passed")


def test_processor_transfer_is_atomic_and_rolls_back():
    clock = ManualClock(datetime(2025, 1, 15, 12, 0))

    # При конвертации в RUB положительная сумма округляется до нуля.
    sender = BankAccount(
        "Отправитель KZT", balance=5e-324, currency="KZT"
    )
    recipient = BankAccount(
        "Получатель RUB", balance=1.0, currency="RUB"
    )
    initial_sender_balance = sender._balance
    queue = TransactionQueue()
    processor = TransactionProcessor(
        {sender.account_id: sender, recipient.account_id: recipient},
        clock=clock,
    )
    tx = Transaction(
        TransactionType.TRANSFER,
        5e-324,
        "KZT",
        sender_id=sender.account_id,
        recipient_id=recipient.account_id,
    )
    queue.add(tx)
    processor.process_queue(queue)

    assert tx.status == TransactionStatus.FAILED
    assert sender._balance == initial_sender_balance
    assert recipient._balance == 1.0

    class FailingRecipient(BankAccount):
        def deposit(self, amount):
            raise RuntimeError("Тестовый сбой зачисления")

    premium_sender = PremiumAccount(
        "Премиум отправитель",
        overdraft_limit=1000.0,
        commission=10.0,
        balance=100.0,
    )
    failing_recipient = FailingRecipient("Получатель", balance=0.0)
    rollback_processor = TransactionProcessor(
        {
            premium_sender.account_id: premium_sender,
            failing_recipient.account_id: failing_recipient,
        },
        clock=clock,
    )
    failed_transfer = Transaction(
        TransactionType.TRANSFER,
        50.0,
        "RUB",
        sender_id=premium_sender.account_id,
        recipient_id=failing_recipient.account_id,
    )
    assert rollback_processor.process(failed_transfer) is False
    assert failed_transfer.status == TransactionStatus.PENDING
    assert premium_sender._balance == 100.0
    assert failing_recipient._balance == 0.0
    assert rollback_processor.process(failed_transfer) is False
    assert rollback_processor.process(failed_transfer) is False
    assert failed_transfer.status == TransactionStatus.FAILED
    assert premium_sender._balance == 100.0
    assert failing_recipient._balance == 0.0

    print("Processor atomic transfer tests passed")


def test_bank_night_restriction_for_transactions():
    noon = datetime(2025, 1, 15, 12, 0)
    night = datetime(2025, 1, 15, 1, 30)
    clock = ManualClock(noon)
    bank = Bank("Night Bank", clock=clock)
    client = bank.add_client("Клиент", 30, pin="1111")
    account = bank.open_account(
        client.client_id, "BankAccount", balance=100.0
    )

    clock.now = night
    deposit = Transaction(
        TransactionType.DEPOSIT,
        50.0,
        "RUB",
        recipient_id=account.account_id,
    )
    try:
        bank.process_transaction(deposit)
        assert False, "Ночью транзакция должна быть запрещена"
    except NightOperationError:
        pass
    assert account._balance == 100.0
    assert deposit.status == TransactionStatus.PENDING

    queue = TransactionQueue()
    queue.add(deposit)
    try:
        bank.process_queue(queue)
        assert False, "Ночью очередь не должна исполняться"
    except NightOperationError:
        pass
    assert account._balance == 100.0
    assert deposit.status == TransactionStatus.PENDING
    assert queue.pending_count() == 1

    clock.now = noon
    processed = bank.process_queue(queue)
    assert processed == [deposit]
    assert deposit.status == TransactionStatus.COMPLETED
    assert account._balance == 150.0

    clock.now = night
    assert bank.process_queue(TransactionQueue()) == []

    print("Bank night transaction restriction tests passed")


def test_bank_night_guard_runs_on_every_queue_attempt():
    noon = datetime(2025, 1, 15, 12, 0)
    before_midnight = datetime(2025, 1, 15, 23, 59, 59)
    midnight = datetime(2025, 1, 16, 0, 0, 0)
    clock = SequenceClock(noon)
    bank = Bank("Night Queue Bank", clock=clock)
    client = bank.add_client("Клиент", 30, pin="1111")
    account = bank.open_account(
        client.client_id, "BankAccount", balance=100.0
    )

    deposit = Transaction(
        TransactionType.DEPOSIT,
        50.0,
        "RUB",
        recipient_id=account.account_id,
    )
    queue = TransactionQueue()
    queue.add(deposit)
    # get_next() ещё видит 23:59:59, а сама попытка уже приходится на полночь.
    clock.sequence = [before_midnight, midnight]
    try:
        bank.process_queue(queue)
        assert False, "Попытка после полуночи должна быть запрещена"
    except NightOperationError:
        pass
    assert account._balance == 100.0
    assert deposit.status == TransactionStatus.PENDING
    assert queue.pending_count() == 1

    processed = bank.process_queue(queue)
    assert processed == [deposit]
    assert account._balance == 150.0
    assert deposit.status == TransactionStatus.COMPLETED

    second_account = bank.open_account(
        client.client_id, "BankAccount", balance=100.0
    )
    insufficient = Transaction(
        TransactionType.WITHDRAW,
        200.0,
        "RUB",
        sender_id=second_account.account_id,
    )
    retry_queue = TransactionQueue()
    retry_queue.add(insufficient)
    # Первая попытка днём не проходит по средствам, повтор — уже ночью.
    clock.sequence = [before_midnight, before_midnight, midnight]
    try:
        bank.process_queue(retry_queue)
        assert False, "Повтор после полуночи должен быть запрещён"
    except NightOperationError:
        pass
    assert insufficient.retry_count == 1
    assert insufficient.status == TransactionStatus.PENDING
    assert retry_queue.pending_count() == 1
    assert second_account._balance == 100.0

    clock.now = noon
    processed = bank.process_queue(retry_queue)
    assert processed == [insufficient]
    assert insufficient.status == TransactionStatus.FAILED
    assert insufficient.retry_count == 3
    assert second_account._balance == 100.0

    print("Bank per-attempt night guard tests passed")


def test_bank_duplicate_account_id_rejected_without_changes():
    bank = Bank(
        "Test Bank", clock=ManualClock(datetime(2025, 1, 15, 12, 0))
    )
    first = bank.add_client("Первый клиент", 30, pin="1111")
    second = bank.add_client("Второй клиент", 31, pin="2222")

    original = bank.open_account(
        first.client_id,
        "BankAccount",
        account_id="DUP-01",
        balance=100.0,
    )
    try:
        bank.open_account(
            second.client_id,
            "BankAccount",
            account_id="DUP-01",
            balance=200.0,
        )
        assert False, "Повторный номер счёта должен быть отклонён"
    except InvalidOperationError:
        pass

    assert bank.accounts["DUP-01"] is original
    assert original.owner == first.full_name
    assert first.account_numbers == ["DUP-01"]
    assert second.account_numbers == []
    assert bank._account_clients["DUP-01"] == first.client_id
    assert bank.search_accounts("DUP-01") == [original]

    print("Bank duplicate account id protection tests passed")


def test_non_finite_and_bool_values_are_rejected():
    invalid_numbers = (
        float("nan"),
        float("inf"),
        float("-inf"),
        True,
        "100",
    )
    account = BankAccount("Test", balance=100.0)

    for value in invalid_numbers:
        for operation in (account.deposit, account.withdraw):
            try:
                operation(value)
                assert False, "Некорректная сумма должна быть отклонена"
            except InvalidOperationError:
                pass
            assert account._balance == 100.0

        try:
            BankAccount("Некорректный счёт", balance=value)
            assert False, "Некорректный начальный баланс должен быть отклонён"
        except InvalidOperationError:
            pass

        try:
            SavingsAccount("Test", monthly_rate=value)
            assert False, "Некорректная ставка должна быть отклонена"
        except InvalidOperationError:
            pass
        try:
            PremiumAccount("Test", commission=value)
            assert False, "Некорректная комиссия должна быть отклонена"
        except InvalidOperationError:
            pass
        try:
            PremiumAccount("Test", overdraft_limit=value)
            assert False, "Некорректный овердрафт должен быть отклонён"
        except InvalidOperationError:
            pass
        try:
            Transaction(
                TransactionType.DEPOSIT,
                value,
                "RUB",
                recipient_id=account.account_id,
            )
            assert False, "Некорректная сумма транзакции должна быть отклонена"
        except InvalidOperationError:
            pass

    for bad_commission in (float("nan"), float("inf"), True, -1.0):
        try:
            Transaction(
                TransactionType.DEPOSIT,
                10.0,
                "RUB",
                recipient_id=account.account_id,
                commission=bad_commission,
            )
            assert False, "Некорректная комиссия транзакции должна быть отклонена"
        except InvalidOperationError:
            pass

    for bad_priority in (float("nan"), float("inf"), True, "high", None):
        try:
            Transaction(
                TransactionType.DEPOSIT,
                10.0,
                "RUB",
                recipient_id=account.account_id,
                priority=bad_priority,
            )
            assert False, "Некорректный приоритет должен быть отклонён"
        except InvalidOperationError:
            pass

    try:
        Transaction(
            TransactionType.DEPOSIT,
            1e308,
            "RUB",
            recipient_id=account.account_id,
            commission=1e308,
        )
        assert False, "Переполнение суммы с комиссией должно быть отклонено"
    except InvalidOperationError:
        pass

    large_account = BankAccount("Большой баланс", balance=1e308)
    try:
        large_account.deposit(1e308)
        assert False, "Переполнение баланса должно быть отклонено"
    except InvalidOperationError:
        pass
    assert large_account._balance == 1e308

    rounded_account = BankAccount("Округление", balance=1e20)
    try:
        rounded_account.withdraw(1.0)
        assert False, "Сумма, не меняющая баланс, должна быть отклонена"
    except InvalidOperationError:
        pass
    assert rounded_account._balance == 1e20

    tiny_deposit_account = BankAccount("Малый остаток", balance=1.0)
    try:
        tiny_deposit_account.deposit(1e-20)
        assert False, "Пополнение, не меняющее баланс, должно быть отклонено"
    except InvalidOperationError:
        pass
    assert tiny_deposit_account._balance == 1.0

    transfer_sender = BankAccount("Крупный отправитель", balance=1e20)
    tiny_recipient = BankAccount("Получатель", balance=0.0)
    rounding_processor = TransactionProcessor(
        {
            transfer_sender.account_id: transfer_sender,
            tiny_recipient.account_id: tiny_recipient,
        }
    )
    tiny_transfer = Transaction(
        TransactionType.TRANSFER,
        1.0,
        "RUB",
        sender_id=transfer_sender.account_id,
        recipient_id=tiny_recipient.account_id,
    )
    assert rounding_processor.process(tiny_transfer) is False
    assert transfer_sender._balance == 1e20
    assert tiny_recipient._balance == 0.0

    premium = PremiumAccount(
        "Премиум",
        overdraft_limit=1e308,
        commission=1e308,
        balance=1.0,
    )
    try:
        premium.withdraw(1e308)
        assert False, "Переполнение суммы списания должно быть отклонено"
    except InvalidOperationError:
        pass
    assert premium._balance == 1.0

    try:
        PremiumAccount(
            "Переполнение овердрафта",
            overdraft_limit=1e308,
            balance=1e308,
        )
        assert False, "Переполнение доступной суммы должно быть отклонено"
    except InvalidOperationError:
        pass

    investment = InvestmentAccount(
        "Большой портфель", balance=1e308
    )
    investment.invest("stocks", 1e308)
    assert investment._balance == 0.0
    try:
        investment.project_yearly_growth(
            {"stocks": 10.0, "bonds": 0.0, "etf": 0.0}
        )
        assert False, "Переполнение прогноза роста должно быть отклонено"
    except InvalidOperationError:
        pass

    usd_sender = BankAccount(
        "USD отправитель", balance=1000.0, currency="USD"
    )
    rub_recipient = BankAccount("RUB получатель", balance=0.0)
    conversion_processor = TransactionProcessor(
        {
            usd_sender.account_id: usd_sender,
            rub_recipient.account_id: rub_recipient,
        }
    )
    huge_transfer = Transaction(
        TransactionType.TRANSFER,
        1e308,
        "USD",
        sender_id=usd_sender.account_id,
        recipient_id=rub_recipient.account_id,
    )
    assert conversion_processor.process(huge_transfer) is False
    assert usd_sender._balance == 1000.0
    assert rub_recipient._balance == 0.0

    print("Finite number validation tests passed")


def test_risk_frequency_uses_attempt_time_and_deduplicates():
    attempt_time = datetime(2025, 1, 15, 12, 0)
    clock = ManualClock(attempt_time)
    account = BankAccount("Test", balance=1000.0)
    processor = TransactionProcessor(
        {account.account_id: account},
        risk_analyzer=RiskAnalyzer(),
        clock=clock,
    )
    old_created_at = datetime(2025, 1, 1, 8, 0)
    due_time = attempt_time - timedelta(seconds=1)

    failed_tx = Transaction(
        TransactionType.WITHDRAW,
        5000.0,
        "RUB",
        sender_id=account.account_id,
        delayed_until=due_time,
    )
    failed_tx.created_at = old_created_at
    assert processor.process(failed_tx) is False
    assert failed_tx.status == TransactionStatus.PENDING
    assert processor.process(failed_tx) is False
    assert failed_tx.status == TransactionStatus.PENDING
    assert processor.process(failed_tx) is False
    assert failed_tx.status == TransactionStatus.FAILED
    assert account._balance == 1000.0

    first_ok = Transaction(
        TransactionType.WITHDRAW,
        100.0,
        "RUB",
        sender_id=account.account_id,
        delayed_until=due_time,
    )
    first_ok.created_at = old_created_at + timedelta(days=1)
    assert processor.process(first_ok) is True
    assert first_ok.status == TransactionStatus.COMPLETED
    assert account._balance == 900.0

    second = Transaction(
        TransactionType.WITHDRAW,
        100.0,
        "RUB",
        sender_id=account.account_id,
        delayed_until=due_time,
    )
    second.created_at = old_created_at + timedelta(days=2)
    assert processor.process(second) is False
    assert second.status == TransactionStatus.FAILED
    assert RiskAnalyzer.REASON_FREQUENT_OPERATIONS in second.rejection_reason
    assert account._balance == 900.0

    print("Risk timing and tx_id deduplication tests passed")


def test_rounding_guards_for_large_and_integer_values():
    investment = InvestmentAccount("Инвестор", balance=1e20)
    investment.invest("stocks", 1e20)
    assert investment._balance == 0.0
    investment.deposit(1000.0)
    try:
        investment.invest("stocks", 1000.0)
        assert False, "Сумма, не меняющая портфель, должна быть отклонена"
    except InvalidOperationError:
        pass
    assert investment._balance == 1000.0
    assert investment.portfolio["stocks"] == 1e20

    portfolio = InvestmentAccount("Портфель", balance=1e308)
    portfolio.invest("stocks", 1e308)
    portfolio.deposit(1e308)
    try:
        portfolio.invest("bonds", 1e308)
        assert False, "Переполнение стоимости портфеля должно быть отклонено"
    except InvalidOperationError:
        pass
    assert portfolio.portfolio["bonds"] == 0.0
    assert portfolio.get_account_info()["portfolio_total"] == 1e308

    sender = BankAccount("Крупный целый остаток", balance=10**20 + 3)
    recipient = BankAccount("Получатель", balance=0.0)
    processor = TransactionProcessor(
        {sender.account_id: sender, recipient.account_id: recipient}
    )
    transfer = Transaction(
        TransactionType.TRANSFER,
        1.0,
        "RUB",
        sender_id=sender.account_id,
        recipient_id=recipient.account_id,
    )
    assert processor.process(transfer) is False
    assert sender._balance == 10**20 + 3
    assert recipient._balance == 0.0

    before_deposit = sender._balance
    try:
        sender.deposit(1000.0)
        assert False, "Пополнение с потерей точности должно быть отклонено"
    except InvalidOperationError:
        pass
    assert sender._balance == before_deposit
    assert sender.can_withdraw(1.0) is False

    savings = SavingsAccount(
        "Проценты", balance=1e20, monthly_rate=1e-20
    )
    try:
        savings.apply_monthly_interest()
        assert False, "Проценты, не меняющие баланс, должны быть отклонены"
    except InvalidOperationError:
        pass
    assert savings._balance == 1e20

    print("Rounding guard tests passed")


def test_transfer_rollback_restores_exact_premium_balance():
    class RejectingRecipient(BankAccount):
        def deposit(self, amount):
            raise InvalidOperationError("Тестовый отказ зачисления")

    sender = PremiumAccount(
        "Премиум отправитель",
        overdraft_limit=1000.0,
        commission=50.0,
        balance=0.1,
    )
    recipient = RejectingRecipient("Получатель", balance=0.0)
    processor = TransactionProcessor(
        {
            sender.account_id: sender,
            recipient.account_id: recipient,
        },
        clock=ManualClock(datetime(2025, 1, 15, 12, 0)),
    )
    tx = Transaction(
        TransactionType.TRANSFER,
        1.0,
        "RUB",
        sender_id=sender.account_id,
        recipient_id=recipient.account_id,
    )

    assert processor.process(tx) is False
    assert tx.status == TransactionStatus.PENDING
    assert sender._balance == 0.1
    assert recipient._balance == 0.0

    print("Exact transfer rollback test passed")


def test_explicit_transfer_commission_matches_debit_and_total():
    sender = BankAccount("Отправитель", balance=100.0)
    recipient = BankAccount("Получатель", balance=0.0)
    processor = TransactionProcessor(
        {
            sender.account_id: sender,
            recipient.account_id: recipient,
        }
    )
    tx = Transaction(
        TransactionType.TRANSFER,
        10.0,
        "RUB",
        sender_id=sender.account_id,
        recipient_id=recipient.account_id,
        commission=2.0,
    )
    assert tx.total_amount() == 12.0
    assert processor.process(tx) is True
    assert tx.status == TransactionStatus.COMPLETED
    assert tx.commission == 2.0
    assert tx.total_amount() == 12.0
    assert sender._balance == 88.0
    assert recipient._balance == 10.0

    for tx_type in (
        TransactionType.DEPOSIT,
        TransactionType.WITHDRAW,
        TransactionType.EXTERNAL,
    ):
        try:
            Transaction(
                tx_type,
                10.0,
                "RUB",
                sender_id=sender.account_id,
                recipient_id=recipient.account_id,
                commission=1.0,
            )
            assert False, "Лишняя комиссия должна быть отклонена при создании"
        except InvalidOperationError:
            pass

    try:
        Transaction(
            TransactionType.TRANSFER,
            1e16,
            "RUB",
            sender_id=sender.account_id,
            recipient_id=recipient.account_id,
            commission=1.0,
        )
        assert False, "Комиссия, теряющаяся при округлении, должна быть отклонена"
    except InvalidOperationError:
        pass

    usd_sender = BankAccount(
        "USD отправитель", balance=1e14, currency="USD"
    )
    usd_recipient = BankAccount(
        "USD получатель", balance=0.0, currency="USD"
    )
    fx_processor = TransactionProcessor(
        {
            usd_sender.account_id: usd_sender,
            usd_recipient.account_id: usd_recipient,
        }
    )
    fx_transfer = Transaction(
        TransactionType.TRANSFER,
        7e15,
        "RUB",
        sender_id=usd_sender.account_id,
        recipient_id=usd_recipient.account_id,
        commission=1.0,
    )
    assert fx_transfer.total_amount() == 7e15 + 1.0
    assert fx_processor.process(fx_transfer) is True
    sender_loss = 1e14 - usd_sender._balance
    recipient_gain = usd_recipient._balance
    assert abs(recipient_gain - 7e15 / 90.0) < 1e-6
    assert sender_loss > recipient_gain

    huge_usd_sender = BankAccount(
        "Крупный USD отправитель", balance=1e15, currency="USD"
    )
    huge_usd_recipient = BankAccount(
        "USD получатель", balance=0.0, currency="USD"
    )
    guarded_processor = TransactionProcessor(
        {
            huge_usd_sender.account_id: huge_usd_sender,
            huge_usd_recipient.account_id: huge_usd_recipient,
        }
    )
    guarded_transfer = Transaction(
        TransactionType.TRANSFER,
        7e15,
        "RUB",
        sender_id=huge_usd_sender.account_id,
        recipient_id=huge_usd_recipient.account_id,
        commission=1.0,
    )
    assert guarded_processor.process(guarded_transfer) is False
    assert huge_usd_sender._balance == 1e15
    assert huge_usd_recipient._balance == 0.0

    print("Explicit transfer commission tests passed")


def test_night_rejection_is_audited_and_reported_as_suspicious():
    noon = datetime(2025, 1, 15, 12, 0)
    night = datetime(2025, 1, 15, 1, 30)
    clock = ManualClock(noon)
    bank = Bank("Night Audit Bank", clock=clock)
    client = bank.add_client("Клиент", 30, pin="1111")
    account = bank.open_account(
        client.client_id, "BankAccount", balance=100.0
    )
    clock.now = night

    deposit = Transaction(
        TransactionType.DEPOSIT,
        50.0,
        "RUB",
        recipient_id=account.account_id,
    )
    try:
        bank.process_transaction(deposit)
        assert False, "Ночная операция должна быть запрещена"
    except NightOperationError:
        pass

    records = bank.audit_log.filter(tx_id=deposit.tx_id)
    assert len(records) == 1
    record = records[0]
    assert record.event == "night_operation_blocked"
    assert record.timestamp == night.isoformat()
    assert record.client_id == client.client_id
    assert deposit.tx_id in record.message
    assert "ноч" in record.message.lower()
    assert record.details["reason"] == "ночной запрет"
    assert (
        RiskAnalyzer.REASON_NIGHT_OPERATION in record.details["reasons"]
    )

    reporter = AuditReporter(bank.audit_log)
    assert any(
        item.tx_id == deposit.tx_id
        for item in reporter.suspicious_operations()
    )

    queue = TransactionQueue()
    queued = Transaction(
        TransactionType.DEPOSIT,
        25.0,
        "RUB",
        recipient_id=account.account_id,
    )
    queue.add(queued)
    try:
        bank.process_queue(queue)
        assert False, "Ночная очередь должна быть запрещена"
    except NightOperationError:
        pass
    queue_records = bank.audit_log.filter(tx_id=queued.tx_id)
    assert len(queue_records) == 1
    assert queue_records[0].event == "night_operation_blocked"
    assert queue_records[0].timestamp == night.isoformat()
    assert len(reporter.suspicious_operations()) == 2

    print("Night rejection audit tests passed")


def test_simulation_uses_scenario_time_for_processed_and_audit():
    simulation = BankSimulation()
    simulation.run()
    by_id = {tx.tx_id: tx for tx in simulation.transactions}

    for tx in simulation.processed:
        assert tx.processed_at is not None
        assert tx.processed_at == tx.created_at
        assert tx.processed_at.date() == datetime(2026, 1, 15).date()

    records = simulation.bank.audit_log.all_records()
    assert records
    for record in records:
        if record.tx_id is None:
            continue
        assert record.tx_id in by_id
        assert record.timestamp == by_id[record.tx_id].created_at.isoformat()

    assert simulation.balance_history[-1][0] == (
        simulation.processed[-1].processed_at
    )

    print("Scenario execution time tests passed")


def test_mixed_currency_totals_use_project_exchange_rates():
    bank = Bank(
        "Currency Bank",
        clock=ManualClock(datetime(2025, 1, 15, 12, 0)),
    )
    alice = bank.add_client("Алиса", 30, pin="1111")
    boris = bank.add_client("Борис", 35, pin="2222")
    bank.open_account(
        alice.client_id,
        "BankAccount",
        balance=1000.0,
        currency="USD",
    )
    bank.open_account(
        boris.client_id,
        "BankAccount",
        balance=2000.0,
        currency="RUB",
    )

    assert bank.convert_to_rub(1000.0, "USD") == 90_000.0
    assert bank.get_client_balance_in_rub(alice.client_id) == 90_000.0
    assert bank.get_total_balance_in_rub() == 92_000.0
    ranking = bank.get_clients_ranking()
    assert [(client.client_id, total) for client, total in ranking] == [
        (alice.client_id, 90_000.0),
        (boris.client_id, 2_000.0),
    ]

    simulation = BankSimulation()
    client = simulation.clients[-1]
    extra = simulation.bank.open_account(
        client.client_id,
        "BankAccount",
        balance=1000.0,
        currency="USD",
    )
    simulation.accounts[extra.account_id] = extra
    simulation._account_clients[extra.account_id] = client.client_id
    closed = simulation.bank.open_account(
        client.client_id,
        "BankAccount",
        balance=1000.0,
        currency="USD",
    )
    simulation.bank.close_account(closed.account_id)
    assert closed.status == AccountStatus.CLOSED
    initial_total_rub = simulation.bank.get_total_balance_in_rub()
    simulation.run()

    assert simulation.balance_history[0][1] == initial_total_rub
    assert (
        simulation.balance_history[-1][1]
        == simulation.bank.get_total_balance_in_rub()
    )
    assert simulation.get_top_clients(3) == [
        (client.full_name, total)
        for client, total in simulation.bank.get_clients_ranking()[:3]
    ]

    builder = ReportBuilder(simulation)
    client_data = builder._client_report_data(client.client_id)
    expected_client_total = simulation.bank.get_client_balance_in_rub(
        client.client_id
    )
    assert client_data["client"]["total_balance"] == expected_client_total
    raw_client_total = sum(
        account.get_account_info()["balance"]
        for account in simulation.bank.get_client_accounts(client.client_id)
        if account.status != AccountStatus.CLOSED
    )
    assert expected_client_total > raw_client_total

    bank_data = builder._bank_report_data()
    assert bank_data["total_balance_rub"] == (
        simulation.bank.get_total_balance_in_rub()
    )
    expected_by_type = {}
    expected_count_by_type = {}
    for account in simulation.bank.accounts.values():
        if account.status == AccountStatus.CLOSED:
            continue
        info = account.get_account_info()
        expected_by_type[info["type"]] = (
            expected_by_type.get(info["type"], 0.0)
            + simulation.bank.convert_to_rub(
                info["balance"], info["currency"]
            )
        )
        expected_count_by_type[info["type"]] = (
            expected_count_by_type.get(info["type"], 0) + 1
        )
    for type_name, expected in expected_by_type.items():
        actual = bank_data["accounts_by_type"][type_name]["balance"]
        assert abs(actual - expected) < 1e-6
        assert (
            bank_data["accounts_by_type"][type_name]["count"]
            == expected_count_by_type[type_name]
        )
    assert abs(
        sum(
            bucket["balance"]
            for bucket in bank_data["accounts_by_type"].values()
        )
        - bank_data["total_balance_rub"]
    ) < 1e-6

    print("Mixed currency reporting tests passed")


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
    test_day6_complex_demo_counts_and_reports()
    test_day6_client_scenario()
    test_day7_reports_exports_and_charts()
    test_processor_does_not_reexecute_terminal_or_early_delayed()
    test_processor_transfer_is_atomic_and_rolls_back()
    test_bank_night_restriction_for_transactions()
    test_bank_duplicate_account_id_rejected_without_changes()
    test_non_finite_and_bool_values_are_rejected()
    test_risk_frequency_uses_attempt_time_and_deduplicates()
    test_bank_night_guard_runs_on_every_queue_attempt()
    test_rounding_guards_for_large_and_integer_values()
    test_transfer_rollback_restores_exact_premium_balance()
    test_explicit_transfer_commission_matches_debit_and_total()
    test_night_rejection_is_audited_and_reported_as_suspicious()
    test_simulation_uses_scenario_time_for_processed_and_audit()
    test_mixed_currency_totals_use_project_exchange_rates()
    print("\nВсе тесты пройдены!")
