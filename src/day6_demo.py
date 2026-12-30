"""
День 6. Комплексная демонстрация банковской системы.

Создаются банк, 8 клиентов, 12 счетов и очередь из 40 транзакций.
Сценарий показывает постановку операций в очередь, выполнение и отклонение,
затем счета и историю клиента, подозрительные операции и итоговые отчёты.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from models.base import AbstractAccount
from models.day3 import Bank, Client
from models.day4 import (
    Transaction,
    TransactionQueue,
    TransactionStatus,
    TransactionType,
)
from models.day5 import AuditReporter, RiskLevel


# =============================================================================
# 1. ВРЕМЯ СЦЕНАРИЯ И СОГЛАШЕНИЯ ПО ДАННЫМ
# Фиксированные моменты времени делают результат воспроизводимым: риск-анализ
# зависит от времени операции. Обычные операции идут с интервалом 20 минут,
# чтобы случайно не срабатывало правило частых операций.
# =============================================================================
SIMULATION_START = datetime(2026, 1, 15, 6, 0)
DEMO_CLOCK_TIME = datetime(2026, 1, 15, 12, 0)
TRANSACTION_INTERVAL_MINUTES = 20
FREQUENT_OPERATION_TIMES = (
    datetime(2026, 1, 15, 15, 0),
    datetime(2026, 1, 15, 15, 1),
    datetime(2026, 1, 15, 15, 2),
)


# =============================================================================
# 2. ИСХОДНЫЕ ДАННЫЕ: 8 КЛИЕНТОВ И 12 СЧЕТОВ
# Таблица нужна, чтобы в одном месте были видны все участники демонстрации
# и начальные условия. Счета создаются через Bank, а не в обход него.
# =============================================================================
CLIENT_SPECS: List[Dict[str, Any]] = [
    {
        "full_name": "Анна Смирнова",
        "age": 28,
        "pin": "1111",
        "accounts": [
            ("ACC-01", "BankAccount", {"balance": 200_000.0}),
            (
                "ACC-02",
                "SavingsAccount",
                {
                    "balance": 80_000.0,
                    "min_balance": 10_000.0,
                    "monthly_rate": 0.01,
                },
            ),
        ],
    },
    {
        "full_name": "Борис Петров",
        "age": 35,
        "pin": "2222",
        "accounts": [
            ("ACC-03", "BankAccount", {"balance": 90_000.0}),
            (
                "ACC-04",
                "PremiumAccount",
                {
                    "balance": 20_000.0,
                    "overdraft_limit": 50_000.0,
                    "commission": 100.0,
                },
            ),
        ],
    },
    {
        "full_name": "Виктор Орлов",
        "age": 42,
        "pin": "3333",
        "accounts": [
            ("ACC-05", "BankAccount", {"balance": 15_000.0}),
            ("ACC-06", "InvestmentAccount", {"balance": 60_000.0}),
        ],
    },
    {
        "full_name": "Галина Волкова",
        "age": 37,
        "pin": "4444",
        "accounts": [
            ("ACC-07", "BankAccount", {"balance": 40_000.0}),
        ],
    },
    {
        "full_name": "Дмитрий Козлов",
        "age": 31,
        "pin": "5555",
        "accounts": [
            (
                "ACC-08",
                "PremiumAccount",
                {
                    "balance": 15_000.0,
                    "overdraft_limit": 30_000.0,
                    "commission": 100.0,
                },
            ),
            ("ACC-09", "InvestmentAccount", {"balance": 50_000.0}),
        ],
    },
    {
        "full_name": "Елена Морозова",
        "age": 26,
        "pin": "6666",
        "accounts": [
            ("ACC-10", "BankAccount", {"balance": 25_000.0}),
        ],
    },
    {
        "full_name": "Жанна Лебедева",
        "age": 33,
        "pin": "7777",
        "accounts": [
            ("ACC-11", "BankAccount", {"balance": 35_000.0}),
        ],
    },
    {
        "full_name": "Игорь Соколов",
        "age": 45,
        "pin": "8888",
        "accounts": [
            ("ACC-12", "BankAccount", {"balance": 45_000.0}),
        ],
    },
]


# =============================================================================
# 3. ИТОГОВЫЙ ОТЧЁТ
# Объект нужен, чтобы демонстрация возвращала результат в структурированном
# виде: его можно проверить тестами и использовать в Дне 7.
# =============================================================================
@dataclass
class SimulationReport:
    clients_count: int
    accounts_count: int
    transaction_statistics: Dict[str, Any]
    top_clients: List[Tuple[str, float]]
    total_balance: Dict[str, float]


# =============================================================================
# 4. СИМУЛЯЦИЯ: СОЗДАНИЕ БАНКА И ХРАНЕНИЕ СОСТОЯНИЯ
# Банк получает фиксированные часы. Остальные контейнеры собирают клиентов,
# счета, очередь, обработанные операции и снимки общего баланса.
# =============================================================================
class BankSimulation:
    FROZEN_ACCOUNT_ID = "ACC-12"

    def __init__(self) -> None:
        self._now = DEMO_CLOCK_TIME
        self.bank = Bank(
            "Демонстрационный банк Дня 6",
            clock=lambda: self._now,
        )
        self.clients: List[Client] = []
        self.accounts: Dict[str, AbstractAccount] = {}
        self.queue = TransactionQueue()
        self.transactions: List[Transaction] = []
        self.processed: List[Transaction] = []
        self.balance_history: List[Tuple[datetime, float]] = []
        self._account_clients: Dict[str, str] = {}
        self._report: Optional[SimulationReport] = None

        self._create_clients_and_accounts()
        self._build_queue()

    # -------------------------------------------------------------------------
    # 4.1. Инициализация банка: создаём клиентов и счета через Bank.
    # Один счёт заранее замораживаем — позже на нём будет ошибка операции.
    # -------------------------------------------------------------------------
    def _create_clients_and_accounts(self) -> None:
        for spec in CLIENT_SPECS:
            client = self.bank.add_client(
                spec["full_name"],
                age=spec["age"],
                pin=spec["pin"],
            )
            self.clients.append(client)

            for account_id, account_type, parameters in spec["accounts"]:
                account = self.bank.open_account(
                    client.client_id,
                    account_type,
                    account_id=account_id,
                    **parameters,
                )
                self.accounts[account_id] = account
                self._account_clients[account.account_id] = client.client_id

        self.bank.freeze_account(self.FROZEN_ACCOUNT_ID)

    # -------------------------------------------------------------------------
    # 4.2. Общий способ поставить транзакцию в очередь.
    # Здесь же фиксируем событие transaction_enqueued в AuditLog, потому что
    # сама TransactionQueue не ведёт журнал.
    # -------------------------------------------------------------------------
    def _client_id_for_transaction(self, tx: Transaction) -> Optional[str]:
        account_id = tx.sender_id or tx.recipient_id
        if account_id is None:
            return None
        return self._account_clients.get(account_id)

    def _add_transaction(
        self,
        tx_type: TransactionType,
        amount: float,
        sender: Optional[str] = None,
        recipient: Optional[str] = None,
        currency: str = "RUB",
        created_at: Optional[datetime] = None,
    ) -> Transaction:
        tx = Transaction(
            tx_type,
            float(amount),
            currency,
            sender_id=self.accounts[sender].account_id if sender else None,
            recipient_id=(
                self.accounts[recipient].account_id if recipient else None
            ),
        )

        if created_at is not None:
            tx.created_at = created_at
        else:
            # Интервал выдерживаем только для обычных операций. Частые
            # операции получат время явно и попадут в одно окно.
            tx.created_at = SIMULATION_START + timedelta(
                minutes=TRANSACTION_INTERVAL_MINUTES * len(self.transactions)
            )

        self.transactions.append(tx)
        self.queue.add(tx)

        self.bank.audit_log.info(
            "transaction_enqueued",
            f"{tx.tx_type.value}: {tx.amount:.2f} {tx.currency}",
            client_id=self._client_id_for_transaction(tx),
            tx_id=tx.tx_id,
            details={
                "tx_type": tx.tx_type.value,
                "amount": tx.amount,
                "currency": tx.currency,
                "priority": tx.priority,
            },
            timestamp=tx.created_at,
        )
        return tx

    # -------------------------------------------------------------------------
    # 5. СЦЕНАРИЙ: 40 ТРАНЗАКЦИЙ ШЕСТЬЮ ГРУППАМИ
    # Порядок групп важен: сначала знакомим анализатор с получателями,
    # затем выполняем обычные операции, высокорисковые и ошибочные.
    # -------------------------------------------------------------------------
    def _build_queue(self) -> None:
        self._enqueue_new_recipient_operations()
        self._enqueue_regular_operations()
        self._enqueue_frequent_operations()
        self._enqueue_large_operations()
        self._enqueue_error_operations()
        self._enqueue_extra_new_recipient_operation()

    # -------------------------------------------------------------------------
    # 5.1. Три первых перевода на новые счета: средний риск, разрешены.
    # Они также запоминают получателей для последующих обычных переводов.
    # -------------------------------------------------------------------------
    def _enqueue_new_recipient_operations(self) -> None:
        self._add_transaction(
            TransactionType.TRANSFER, 1000.0,
            sender="ACC-01", recipient="ACC-03",
        )
        self._add_transaction(
            TransactionType.TRANSFER, 2000.0,
            sender="ACC-05", recipient="ACC-07",
        )
        self._add_transaction(
            TransactionType.TRANSFER, 1500.0,
            sender="ACC-10", recipient="ACC-08",
        )

    # -------------------------------------------------------------------------
    # 5.2. 24 обычные успешные операции: низкий риск.
    # Есть пополнения, снятия, переводы, внешний перевод и две валюты.
    # -------------------------------------------------------------------------
    def _enqueue_regular_operations(self) -> None:
        self._add_transaction(
            TransactionType.WITHDRAW, 5000.0, sender="ACC-01"
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 10000.0, recipient="ACC-02"
        )
        self._add_transaction(
            TransactionType.TRANSFER, 3000.0,
            sender="ACC-01", recipient="ACC-03",
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 15000.0, sender="ACC-02"
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 5000.0, recipient="ACC-03"
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 5000.0, sender="ACC-04"
        )
        self._add_transaction(
            TransactionType.EXTERNAL, 1000.0,
            sender="ACC-05", recipient="ACC-07",
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 3000.0, recipient="ACC-05"
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 5000.0, sender="ACC-06"
        )
        self._add_transaction(
            TransactionType.TRANSFER, 100.0,
            sender="ACC-01", recipient="ACC-03", currency="USD",
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 2500.0, recipient="ACC-07"
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 4000.0, sender="ACC-08"
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 7000.0, recipient="ACC-09"
        )
        self._add_transaction(
            TransactionType.TRANSFER, 300.0,
            sender="ACC-07", recipient="ACC-08", currency="EUR",
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 2000.0, sender="ACC-05"
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 1500.0, recipient="ACC-05"
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 3000.0, sender="ACC-07"
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 8000.0, recipient="ACC-04"
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 25000.0, sender="ACC-04"
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 2500.0, recipient="ACC-09"
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 4000.0, sender="ACC-10"
        )
        self._add_transaction(
            TransactionType.TRANSFER, 2000.0,
            sender="ACC-10", recipient="ACC-07",
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 5000.0, sender="ACC-09"
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 5000.0, recipient="ACC-02"
        )

    # -------------------------------------------------------------------------
    # 5.3. Три снятия подряд за две минуты.
    # Первые два проходят, третье блокируется как частое (высокий риск).
    # -------------------------------------------------------------------------
    def _enqueue_frequent_operations(self) -> None:
        for moment, amount in zip(
            FREQUENT_OPERATION_TIMES, (1000.0, 2000.0, 3000.0)
        ):
            self._add_transaction(
                TransactionType.WITHDRAW, amount,
                sender="ACC-11", created_at=moment,
            )

    # -------------------------------------------------------------------------
    # 5.4. Четыре крупные операции: высокий риск, все блокируются банком.
    # -------------------------------------------------------------------------
    def _enqueue_large_operations(self) -> None:
        self._add_transaction(
            TransactionType.TRANSFER, 100000.0,
            sender="ACC-01", recipient="ACC-03",
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 150000.0, recipient="ACC-03"
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 120000.0, sender="ACC-07"
        )
        self._add_transaction(
            TransactionType.EXTERNAL, 110000.0,
            sender="ACC-10", recipient="ACC-07",
        )

    # -------------------------------------------------------------------------
    # 5.5. Пять ошибочных операций: после трёх попыток они получают FAILED.
    # Причины: недостаток средств, замороженный счёт, неподдерживаемая валюта.
    # -------------------------------------------------------------------------
    def _enqueue_error_operations(self) -> None:
        self._add_transaction(
            TransactionType.WITHDRAW, 50000.0, sender="ACC-05"
        )
        self._add_transaction(
            TransactionType.TRANSFER, 50000.0,
            sender="ACC-10", recipient="ACC-07",
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 1000.0, sender="ACC-12"
        )
        self._add_transaction(
            TransactionType.WITHDRAW, 75000.0, sender="ACC-02"
        )
        self._add_transaction(
            TransactionType.DEPOSIT, 100.0,
            recipient="ACC-06", currency="GBP",
        )

    # -------------------------------------------------------------------------
    # 5.6. Ещё один перевод на новый счёт: средний риск, разрешён.
    # Ночные операции банк запрещает, поэтому все действия сценария дневные.
    # -------------------------------------------------------------------------
    def _enqueue_extra_new_recipient_operation(self) -> None:
        self._add_transaction(
            TransactionType.TRANSFER, 1000.0,
            sender="ACC-09", recipient="ACC-06",
        )

    # -------------------------------------------------------------------------
    # 6. ОБРАБОТКА ОЧЕРЕДИ И СНИМКИ БАЛАНСА
    # max_count=1 даёт повторные попытки внутри process_queue и позволяет
    # после каждой итоговой транзакции записать общий баланс для Дня 7.
    # -------------------------------------------------------------------------
    def run(self) -> SimulationReport:
        if self._report is not None:
            return self._report

        initial_total = self.bank.get_total_balance_in_rub()
        self.balance_history = [
            (SIMULATION_START - timedelta(minutes=1), initial_total)
        ]

        for scheduled_tx in self.transactions:
            # Время банка и риск-анализатора равно времени исполнения операции.
            self._now = scheduled_tx.created_at
            batch = self.bank.process_queue(self.queue, max_count=1)
            if not batch:
                break

            tx = batch[0]
            self.processed.append(tx)
            total_balance = self.bank.get_total_balance_in_rub()
            self.balance_history.append(
                (tx.processed_at or tx.created_at, total_balance)
            )

        self._report = self.build_report()
        return self._report

    # -------------------------------------------------------------------------
    # 7. ОТЧЁТЫ: статистика, топ-3 и общий баланс
    # Статусы берём по всем транзакциям, а риски — из AuditLog.
    # -------------------------------------------------------------------------
    def get_top_clients(self, limit: int = 3) -> List[Tuple[str, float]]:
        ranking = self.bank.get_clients_ranking()
        return [
            (client.full_name, total)
            for client, total in ranking[:limit]
        ]

    def transaction_statistics(self) -> Dict[str, Any]:
        by_status = {status.value: 0 for status in TransactionStatus}
        by_type = {tx_type.value: 0 for tx_type in TransactionType}

        for tx in self.transactions:
            by_status[tx.status.value] += 1
            by_type[tx.tx_type.value] += 1

        suspicious = AuditReporter(
            self.bank.audit_log
        ).suspicious_operations()
        blocked = sum(
            1
            for record in suspicious
            if record.details.get("risk_level") == RiskLevel.HIGH.name
        )
        pending = sum(
            by_status[status.value]
            for status in (
                TransactionStatus.PENDING,
                TransactionStatus.DELAYED,
                TransactionStatus.PROCESSING,
            )
        )

        return {
            "total": len(self.transactions),
            "completed": by_status[TransactionStatus.COMPLETED.value],
            "failed": by_status[TransactionStatus.FAILED.value],
            "pending": pending,
            "suspicious": len(suspicious),
            "blocked": blocked,
            "by_status": by_status,
            "by_type": by_type,
        }

    def build_report(self) -> SimulationReport:
        return SimulationReport(
            clients_count=len(self.clients),
            accounts_count=len(self.accounts),
            transaction_statistics=self.transaction_statistics(),
            top_clients=self.get_top_clients(3),
            total_balance=self.bank.get_total_balance(),
        )

    # -------------------------------------------------------------------------
    # 8. ПОЛЬЗОВАТЕЛЬСКИЙ СЦЕНАРИЙ
    # Для выбранного клиента возвращаем счета, историю его операций
    # и только его подозрительные операции из журнала рисков.
    # -------------------------------------------------------------------------
    def client_scenario(self, client_id: str) -> Dict[str, Any]:
        client = self.bank.clients.get(client_id)
        if client is None:
            raise KeyError(f"Клиент {client_id} не найден")

        accounts = self.bank.get_client_accounts(client_id)
        account_ids = {account.account_id for account in accounts}
        history = [
            tx
            for tx in self.transactions
            if tx.sender_id in account_ids
            or tx.recipient_id in account_ids
        ]
        suspicious = [
            record
            for record in AuditReporter(
                self.bank.audit_log
            ).suspicious_operations()
            if record.client_id == client_id
        ]
        return {
            "client": client,
            "accounts": accounts,
            "history": history,
            "suspicious_operations": suspicious,
        }


# =============================================================================
# 9. КОНСОЛЬНАЯ ДЕМОНСТРАЦИЯ
# Логика уже выполнена в BankSimulation. Здесь только показываем этапы:
# инициализацию, журнал очереди, результаты, сценарий клиента и отчёты.
# =============================================================================
def print_section(title: str) -> None:
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def run_day6_demo() -> SimulationReport:
    print_section("ДЕНЬ 6: КОМПЛЕКСНАЯ ДЕМОНСТРАЦИЯ БАНКОВСКОЙ СИСТЕМЫ")

    simulation = BankSimulation()
    print(simulation.bank)
    print("Клиентов:", len(simulation.clients))
    print("Счетов:", len(simulation.accounts))
    print("Транзакций поставлено в очередь:", len(simulation.transactions))

    print("\nКлиенты и их счета:")
    for client in simulation.clients:
        print(f"- {client.full_name}:")
        for account in simulation.bank.get_client_accounts(client.client_id):
            print(f"    {account}")

    # Постановка в очередь: события transaction_enqueued из AuditLog.
    print("\n=== ЖУРНАЛ ПОСТАНОВКИ В ОЧЕРЕДЬ ===")
    for record in simulation.bank.audit_log.filter(
        event="transaction_enqueued"
    ):
        print(f"  [ОЧЕРЕДЬ] {record.tx_id} | {record.message}")

    report = simulation.run()

    # Итог по каждой операции: выполнена или отклонена с причиной.
    print("\n=== РЕЗУЛЬТАТЫ ОБРАБОТКИ ===")
    for tx in simulation.processed:
        if tx.status == TransactionStatus.COMPLETED:
            print(f"  [ВЫПОЛНЕНО] {tx}")
        else:
            print(f"  [ОТКЛОНЕНО] {tx} | Причина: {tx.rejection_reason}")

    # Сценарий клиента: счета, история и подозрительные операции Анны.
    client = simulation.clients[0]
    scenario = simulation.client_scenario(client.client_id)

    print("\n=== СЦЕНАРИЙ КЛИЕНТА:", client.full_name, "===")
    print("Счета клиента:")
    for account in scenario["accounts"]:
        print(f"  {account}")

    print("История операций клиента:")
    for tx in scenario["history"]:
        reason = (
            f" | причина: {tx.rejection_reason}"
            if tx.rejection_reason
            else ""
        )
        print(f"  {tx.created_at:%d.%m.%Y %H:%M} | {tx}{reason}")

    print("Подозрительные операции клиента:")
    for record in scenario["suspicious_operations"]:
        reasons = ", ".join(record.details.get("reasons", []))
        score = record.details.get("risk_score", 0)
        print(
            f"  [{record.level.name}] {record.tx_id} | "
            f"баллы: {score} | причины: {reasons}"
        )

    # Итоговые отчёты: топ-3, статистика, общий баланс.
    stats = report.transaction_statistics

    print("\n=== ИТОГОВЫЕ ОТЧЁТЫ ===")
    print("Топ-3 клиентов по общему балансу:")
    for place, (name, total) in enumerate(report.top_clients, 1):
        print(f"  {place}. {name}: {total:.2f} RUB")

    print("Статистика транзакций:")
    print("  Всего:", stats["total"])
    print("  Выполнено:", stats["completed"])
    print("  Отклонено:", stats["failed"])
    print("  Ожидает:", stats["pending"])
    print("  Подозрительных:", stats["suspicious"])
    print("  Заблокировано риск-анализом:", stats["blocked"])
    print("  По статусам:", stats["by_status"])
    print("  По типам:", stats["by_type"])

    print("Общий баланс банка:", report.total_balance)
    return report


if __name__ == "__main__":
    run_day6_demo()
