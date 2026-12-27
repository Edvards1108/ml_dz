from datetime import datetime, timedelta

from models import (
    AccountFrozenError,
    BankAccount,
    InsufficientFundsError,
    InvalidOperationError,
    InvestmentAccount,
    PremiumAccount,
    SavingsAccount,
)
from models.day3 import AuthenticationError, Bank, ClientLockedError
from models.day4 import (
    Transaction,
    TransactionProcessor,
    TransactionQueue,
    TransactionStatus,
    TransactionType,
)
from models.day5 import AuditLevel, AuditReporter


def print_section(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def demo_day1() -> None:
    print_section("ДЕМОНСТРАЦИЯ ДНЯ 1: Базовый банковский счёт")

    account = BankAccount("Алексей Петров", balance=1000.0)
    print(account)
    print("После пополнения на 500:", account.deposit(500.0))
    print("После снятия 200:", account.withdraw(200.0))

    account.freeze()
    print("После заморозки:", account)

    try:
        account.deposit(100.0)
    except AccountFrozenError as error:
        print("Операция замороженного счёта отклонена:", error)

    account.unfreeze()
    print("После разморозки:", account)

    try:
        BankAccount("Некорректный счёт", balance=-100.0)
    except InvalidOperationError as error:
        print("Отрицательный начальный баланс отклонён:", error)


def demo_day2() -> None:
    print_section("ДЕМОНСТРАЦИЯ ДНЯ 2: Продвинутые типы счетов")

    print("\n=== SavingsAccount ===")
    savings = SavingsAccount(
        "Анна Смирнова",
        min_balance=500,
        monthly_rate=0.006,
        balance=2000,
        currency="RUB",
    )
    print(savings)
    interest = savings.apply_monthly_interest()
    print(f"Начислено процентов: {interest:.2f}")
    print(f"После начисления: {savings}")

    try:
        savings.withdraw(1600)
    except InsufficientFundsError as error:
        print(f"Ошибка снятия: {error}")

    savings.withdraw(1000)
    print(f"После допустимого снятия: {savings}")

    print("\n=== PremiumAccount ===")
    premium = PremiumAccount(
        "Дмитрий Козлов",
        overdraft_limit=10000,
        commission=100,
        balance=3000,
        currency="RUB",
    )
    print(premium)
    premium.withdraw(4000)
    print(f"После снятия с овердрафтом: {premium}")
    print(premium.get_account_info())

    print("\n=== InvestmentAccount ===")
    invest = InvestmentAccount("Елена Волкова", balance=10000, currency="USD")
    print(invest)

    invest.invest("stocks", 4000)
    invest.invest("bonds", 3000)
    invest.invest("etf", 2000)
    print(f"После инвестиций: {invest}")

    growth_rates = {"stocks": 0.10, "bonds": 0.04, "etf": 0.07}
    projected = invest.project_yearly_growth(growth_rates)
    print(f"Ожидаемый годовой прирост портфеля: {projected:.2f} USD")

    print("\n=== Информация о всех счетах ===")
    for account in (savings, premium, invest):
        print(account.get_account_info())
        print("-" * 40)


def demo_day3() -> None:
    print_section("ДЕМОНСТРАЦИЯ ДНЯ 3: Клиенты и банк")

    bank = Bank("Демо-Банк", clock=lambda: datetime(2026, 1, 15, 12, 0))
    client = bank.add_client("Иван Иванов", age=30, pin="1111")
    card = bank.open_account(
        client.client_id, "BankAccount", balance=2000.0
    )
    savings = bank.open_account(
        client.client_id,
        "SavingsAccount",
        balance=5000.0,
        min_balance=1000.0,
    )
    print(client)
    print(card)
    print(savings)

    print(
        "Успешная аутентификация:",
        bank.authenticate_client(client.client_id, "1111"),
    )

    for attempt in range(1, 4):
        try:
            bank.authenticate_client(client.client_id, "0000")
        except AuthenticationError as error:
            print(f"Неверный PIN, попытка {attempt}: {error}")
        except ClientLockedError as error:
            print(f"Попытка {attempt}: {error}")

    print("Статус клиента после трёх ошибок:", client.status.value)
    print("Поиск счетов по запросу «Иванов»:", len(bank.search_accounts("Иванов")))
    print("Общий баланс банка:", bank.get_total_balance())
    print(
        "Рейтинг клиентов:",
        [(item.full_name, total) for item, total in bank.get_clients_ranking()],
    )

    bank.freeze_account(card.account_id)
    print("Счёт после заморозки:", card)
    bank.unfreeze_account(card.account_id)
    print("Счёт после разморозки:", card)


def demo_day4() -> None:
    print_section("ДЕМОНСТРАЦИЯ ДНЯ 4: Очередь транзакций")

    sender = BankAccount(
        "Отправитель", account_id="DEMO-SENDER", balance=10000.0
    )
    recipient = BankAccount(
        "Получатель", account_id="DEMO-RECIPIENT", balance=500.0
    )
    queue = TransactionQueue()
    processor = TransactionProcessor(
        {sender.account_id: sender, recipient.account_id: recipient}
    )

    transactions = [
        Transaction(
            TransactionType.EXTERNAL,
            1000.0,
            "RUB",
            sender_id=sender.account_id,
            recipient_id=recipient.account_id,
            priority=0,
        ),
        Transaction(
            TransactionType.TRANSFER,
            2000.0,
            "RUB",
            sender_id=sender.account_id,
            recipient_id=recipient.account_id,
            priority=1,
        ),
        Transaction(
            TransactionType.DEPOSIT,
            500.0,
            "RUB",
            recipient_id=recipient.account_id,
            priority=2,
        ),
    ]

    print("Транзакции в очереди:")
    for transaction in transactions:
        queue.add(transaction)
        print(" ", transaction)

    processed = processor.process_queue(queue)
    print("\nПорядок и результат обработки:")
    for number, transaction in enumerate(processed, 1):
        print(f"  {number}. {transaction}")

    print("\nБаланс отправителя:", sender._balance)
    print("Баланс получателя:", recipient._balance)
    print("Ошибок обработки:", len(processor.error_log))


def demo_day5() -> None:
    print_section("ДЕМОНСТРАЦИЯ ДНЯ 5: Аудит и анализ рисков")

    risk_clock = {"now": datetime(2026, 1, 15, 12, 0)}
    bank = Bank("Банк с риск-контролем", clock=lambda: risk_clock["now"])
    alice = bank.add_client("Алиса", 30, pin="1111")
    boris = bank.add_client("Борис", 35, pin="2222")
    sender = bank.open_account(
        alice.client_id, "BankAccount", balance=200000.0
    )
    recipient = bank.open_account(
        boris.client_id, "BankAccount", balance=0.0
    )
    moment = datetime(2025, 1, 15, 12, 0)

    medium_tx = Transaction(
        TransactionType.TRANSFER,
        1000.0,
        "RUB",
        sender_id=sender.account_id,
        recipient_id=recipient.account_id,
    )
    medium_tx.created_at = moment
    risk_clock["now"] = moment
    result = bank.process_transaction(medium_tx)
    print("Небольшой перевод на новый счёт:")
    print("  выполнена:", result, "| статус:", medium_tx.status.value)

    high_tx = Transaction(
        TransactionType.TRANSFER,
        100000.0,
        "RUB",
        sender_id=sender.account_id,
        recipient_id=recipient.account_id,
    )
    high_tx.created_at = moment + timedelta(minutes=2)
    risk_clock["now"] = moment + timedelta(minutes=2)
    result = bank.process_transaction(high_tx)
    print("Крупный перевод:")
    print("  выполнена:", result, "| статус:", high_tx.status.value)
    print("  причина отказа:", high_tx.rejection_reason)
    print("  баланс отправителя:", sender.get_account_info()["balance"])
    print("  баланс получателя:", recipient.get_account_info()["balance"])

    print("\nЗаписи аудита не ниже WARNING:")
    for record in bank.audit_log.filter(min_level=AuditLevel.WARNING):
        print(f"  [{record.level.name}] {record.event}: {record.message}")

    reporter = AuditReporter(bank.audit_log)
    suspicious = reporter.suspicious_operations()
    print("\nКоличество подозрительных операций:", len(suspicious))
    print("Риск-профиль Алисы:", reporter.client_risk_profile(alice.client_id))
    print("Статистика ошибок:", reporter.error_statistics())


def demo() -> None:
    """Последовательно показать возможности Дней 1–5."""
    demo_day1()
    demo_day2()
    demo_day3()
    demo_day4()
    demo_day5()


if __name__ == "__main__":
    demo()
