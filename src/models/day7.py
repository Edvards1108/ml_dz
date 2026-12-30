"""
День 7. Система отчётности и визуализации банковских данных.

ReportBuilder получает результаты BankSimulation и умеет:
- строить текстовые отчёты по клиенту, банку и рискам;
- экспортировать данные в JSON и CSV;
- сохранять диаграммы matplotlib в PNG.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Union

from .base import AccountStatus
from .day4 import Transaction
from .day5 import AuditReporter

if TYPE_CHECKING:
    from day6_demo import BankSimulation


class ReportBuilder:
    """Формирует отчёты, таблицы и диаграммы по данным симуляции Дня 6."""

    ACCOUNT_TYPE_LABELS = {
        "BankAccount": "Обычный счёт",
        "SavingsAccount": "Сберегательный счёт",
        "PremiumAccount": "Премиум-счёт",
        "InvestmentAccount": "Инвестиционный счёт",
    }
    RISK_LEVEL_LABELS = {
        "LOW": "низкий",
        "MEDIUM": "средний",
        "HIGH": "высокий",
    }

    def __init__(
        self,
        simulation: BankSimulation,
        output_dir: Union[str, Path] = "reports",
    ) -> None:
        # Повторный вызов run() безопасен: BankSimulation возвращает готовый отчёт.
        simulation.run()
        self.simulation = simulation
        self.bank = simulation.bank
        self.clients = simulation.clients
        self.reporter = AuditReporter(self.bank.audit_log)
        self.output_dir = Path(output_dir)

    # ------------------------------------------------------------------
    # Преобразование моделей в JSON-совместимые словари
    # ------------------------------------------------------------------

    @staticmethod
    def _transaction_to_dict(tx: Transaction) -> Dict[str, Any]:
        return {
            "tx_id": tx.tx_id,
            "created_at": tx.created_at.isoformat(),
            "processed_at": (
                tx.processed_at.isoformat() if tx.processed_at else None
            ),
            "type": tx.tx_type.value,
            "amount": tx.amount,
            "currency": tx.currency,
            "commission": tx.commission,
            "status": tx.status.value,
            "sender_id": tx.sender_id,
            "recipient_id": tx.recipient_id,
            "rejection_reason": tx.rejection_reason,
        }

    @staticmethod
    def _format_time(value: Optional[str]) -> str:
        if not value:
            return "—"
        return value[:16].replace("T", " ")

    def _client_report_data(self, client_id: str) -> Dict[str, Any]:
        client = self.bank.clients.get(client_id)
        if client is None:
            raise KeyError(f"Клиент {client_id} не найден")

        accounts = self.bank.get_client_accounts(client_id)
        account_ids = {account.account_id for account in accounts}
        history = [
            tx
            for tx in self.simulation.transactions
            if tx.sender_id in account_ids or tx.recipient_id in account_ids
        ]
        suspicious = [
            record
            for record in self.reporter.suspicious_operations()
            if record.client_id == client_id
        ]
        total_balance = self.bank.get_client_balance_in_rub(client_id)

        return {
            "client": {
                "client_id": client.client_id,
                "full_name": client.full_name,
                "age": client.age,
                "status": client.status.value,
                "accounts_count": len(accounts),
                "total_balance": total_balance,
            },
            "accounts": [
                account.get_account_info() for account in accounts
            ],
            "history": [
                self._transaction_to_dict(tx) for tx in history
            ],
            "risk_profile": self.reporter.client_risk_profile(client_id),
            "suspicious_operations": [
                record.to_dict() for record in suspicious
            ],
        }

    def _bank_report_data(self) -> Dict[str, Any]:
        ranking = self.bank.get_clients_ranking()[:3]
        accounts_by_type: Dict[str, Dict[str, float]] = {}

        for account in self.bank.accounts.values():
            if account.status == AccountStatus.CLOSED:
                continue
            account_info = account.get_account_info()
            type_name = account_info["type"]
            bucket = accounts_by_type.setdefault(
                type_name, {"count": 0, "balance": 0.0}
            )
            bucket["count"] += 1
            bucket["balance"] += self.bank.convert_to_rub(
                account_info["balance"], account_info["currency"]
            )

        return {
            "bank_name": self.bank.name,
            "clients_count": len(self.bank.clients),
            "accounts_count": len(self.bank.accounts),
            "total_balance": self.bank.get_total_balance(),
            "total_balance_rub": self.bank.get_total_balance_in_rub(),
            "top_clients": [
                {
                    "place": place,
                    "client_id": client.client_id,
                    "full_name": client.full_name,
                    "balance": total,
                }
                for place, (client, total) in enumerate(ranking, 1)
            ],
            "transaction_statistics": (
                self.simulation.transaction_statistics()
            ),
            "accounts_by_type": accounts_by_type,
        }

    def _risk_report_data(self) -> Dict[str, Any]:
        risk_records = [
            record
            for record in self.bank.audit_log.all_records()
            if record.event == "risk_assessment"
        ]
        level_counts = {"LOW": 0, "MEDIUM": 0, "HIGH": 0}
        reason_counts: Dict[str, int] = {}

        for record in risk_records:
            level = record.details.get("risk_level")
            if level in level_counts:
                level_counts[level] += 1
            for reason in record.details.get("reasons", []):
                reason_counts[reason] = reason_counts.get(reason, 0) + 1

        suspicious = self.reporter.suspicious_operations()
        blocked = [
            record
            for record in suspicious
            if record.details.get("risk_level") == "HIGH"
        ]

        return {
            "risk_levels": level_counts,
            "reason_counts": reason_counts,
            "suspicious_operations": [
                record.to_dict() for record in suspicious
            ],
            "blocked_count": len(blocked),
            "error_statistics": self.reporter.error_statistics(),
            "client_profiles": {
                client.client_id: self.reporter.client_risk_profile(
                    client.client_id
                )
                for client in self.clients
            },
        }

    # ------------------------------------------------------------------
    # Текстовые отчёты
    # ------------------------------------------------------------------

    def build_client_report(self, client_id: str) -> str:
        """Сформировать текстовый отчёт по клиенту."""
        data = self._client_report_data(client_id)
        client = data["client"]
        lines = [
            "ОТЧЁТ ПО КЛИЕНТУ",
            "=" * 60,
            f"Клиент: {client['full_name']} ({client['client_id']})",
            f"Возраст: {client['age']} | Статус: {client['status']}",
            (
                f"Счетов: {client['accounts_count']} | "
                f"Общий баланс: {client['total_balance']:.2f} RUB"
            ),
            "",
            "Счета клиента:",
        ]
        for account in data["accounts"]:
            lines.append(
                f"  {account['account_id']} | {account['type']} | "
                f"{account['balance']:.2f} {account['currency']} | "
                f"{account['status']}"
            )

        lines.append("")
        lines.append("История операций:")
        for tx in data["history"]:
            reason = (
                f" | причина: {tx['rejection_reason']}"
                if tx["rejection_reason"]
                else ""
            )
            lines.append(
                f"  {self._format_time(tx['created_at'])} | "
                f"{tx['type']} {tx['amount']:.2f} {tx['currency']} | "
                f"{tx['status']}{reason}"
            )

        profile = data["risk_profile"]
        lines.append("")
        lines.append("Риск-профиль:")
        lines.append(
            f"  Проверено операций: {profile['operations_checked']}"
        )
        lines.append(
            f"  Подозрительных операций: {profile['suspicious_count']}"
        )
        for code in ("LOW", "MEDIUM", "HIGH"):
            lines.append(
                f"  {self.RISK_LEVEL_LABELS[code]}: "
                f"{profile['risk_counts'][code]}"
            )
        highest = profile["highest_risk"]
        highest_label = (
            self.RISK_LEVEL_LABELS.get(highest, highest)
            if highest is not None
            else "нет данных"
        )
        lines.append(f"  Максимальный риск: {highest_label}")
        lines.append("  Причины риска:")
        for reason, count in profile["reason_counts"].items():
            lines.append(f"    {reason}: {count}")
        return "\n".join(lines)

    def build_bank_report(self) -> str:
        """Сформировать текстовый отчёт по банку."""
        data = self._bank_report_data()
        stats = data["transaction_statistics"]
        lines = [
            "ОТЧЁТ ПО БАНКУ",
            "=" * 60,
            f"Банк: {data['bank_name']}",
            f"Клиентов: {data['clients_count']}",
            f"Счетов: {data['accounts_count']}",
            "",
            "Общий баланс по валютам:",
        ]
        for currency, amount in sorted(data["total_balance"].items()):
            lines.append(f"  {currency}: {amount:.2f}")
        lines.append(
            f"  В рублёвом эквиваленте: "
            f"{data['total_balance_rub']:.2f} RUB"
        )

        lines.extend(["", "Топ-3 клиентов:"])
        for client in data["top_clients"]:
            lines.append(
                f"  {client['place']}. {client['full_name']}: "
                f"{client['balance']:.2f} RUB"
            )

        lines.extend(
            [
                "",
                "Статистика транзакций:",
                f"  Всего транзакций: {stats['total']}",
                f"  Выполнено: {stats['completed']}",
                f"  Отклонено: {stats['failed']}",
                f"  Ожидает: {stats['pending']}",
                f"  Подозрительных: {stats['suspicious']}",
                f"  Заблокировано: {stats['blocked']}",
                "  По статусам:",
            ]
        )
        for status, count in stats["by_status"].items():
            lines.append(f"    {status}: {count}")

        lines.append("  По типам операций:")
        for tx_type, count in stats["by_type"].items():
            lines.append(f"    {tx_type}: {count}")

        lines.extend(["", "Балансы по типам счетов:"])
        for type_name, values in data["accounts_by_type"].items():
            label = self.ACCOUNT_TYPE_LABELS.get(type_name, type_name)
            lines.append(
                f"  {label}: {values['count']} шт., "
                f"{values['balance']:.2f} RUB"
            )
        return "\n".join(lines)

    def build_risk_report(self) -> str:
        """Сформировать текстовый отчёт по рискам."""
        data = self._risk_report_data()
        levels = data["risk_levels"]
        errors = data["error_statistics"]

        lines = ["ОТЧЁТ ПО РИСКАМ", "=" * 60, "Оценки риска:"]
        for code in ("LOW", "MEDIUM", "HIGH"):
            lines.append(
                f"  {self.RISK_LEVEL_LABELS[code]}: {levels[code]}"
            )

        lines.extend(
            [
                f"Заблокировано высокорисковых операций: "
                f"{data['blocked_count']}",
                "",
                "Причины срабатывания:",
            ]
        )
        for reason, count in sorted(
            data["reason_counts"].items(),
            key=lambda item: (-item[1], item[0]),
        ):
            lines.append(f"  {reason}: {count}")

        lines.extend(["", "Подозрительные операции:"])
        for record in data["suspicious_operations"]:
            reasons = ", ".join(record["details"].get("reasons", []))
            lines.append(
                f"  [{record['level']}] {record['timestamp']} | "
                f"клиент: {record['client_id']} | "
                f"транзакция: {record['tx_id']} | {reasons}"
            )

        lines.extend(
            [
                "",
                "Статистика ошибок:",
                f"  Всего записей ERROR/CRITICAL: {errors['total']}",
                f"  ERROR: {errors['by_level']['ERROR']}",
                f"  CRITICAL: {errors['by_level']['CRITICAL']}",
                "  По событиям:",
            ]
        )
        for event, count in errors["by_event"].items():
            lines.append(f"    {event}: {count}")
        return "\n".join(lines)

    def build_all_text_reports(self) -> Dict[str, str]:
        if not self.clients:
            raise ValueError("В банке нет клиентов для отчёта")
        return {
            "client": self.build_client_report(self.clients[0].client_id),
            "bank": self.build_bank_report(),
            "risk": self.build_risk_report(),
        }

    # ------------------------------------------------------------------
    # Экспорт JSON
    # ------------------------------------------------------------------

    def export_to_json(
        self,
        file_path: Optional[Union[str, Path]] = None,
    ) -> Path:
        target = (
            Path(file_path)
            if file_path is not None
            else self.output_dir / "report.json"
        )
        payload = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "bank_report": self._bank_report_data(),
            "risk_report": self._risk_report_data(),
            "client_reports": {
                client.client_id: self._client_report_data(client.client_id)
                for client in self.clients
            },
        }

        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as stream:
            json.dump(payload, stream, ensure_ascii=False, indent=2)
        return target

    # ------------------------------------------------------------------
    # Экспорт CSV
    # ------------------------------------------------------------------

    @staticmethod
    def _write_csv(
        path: Path,
        fieldnames: List[str],
        rows: List[Dict[str, Any]],
    ) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        return path

    def export_to_csv(
        self,
        output_dir: Optional[Union[str, Path]] = None,
    ) -> List[Path]:
        target = (
            Path(output_dir)
            if output_dir is not None
            else self.output_dir
        )
        target.mkdir(parents=True, exist_ok=True)

        client_rows = []
        account_rows = []
        for client in self.clients:
            data = self._client_report_data(client.client_id)
            info = data["client"]
            profile = data["risk_profile"]
            client_rows.append(
                {
                    "client_id": client.client_id,
                    "full_name": client.full_name,
                    "age": client.age,
                    "status": client.status.value,
                    "accounts_count": info["accounts_count"],
                    "total_balance": info["total_balance"],
                    "highest_risk": profile["highest_risk"] or "",
                    "suspicious_count": profile["suspicious_count"],
                }
            )
            for account in data["accounts"]:
                account_rows.append(
                    {
                        "client_id": client.client_id,
                        "owner": account["owner"],
                        "account_id": account["account_id"],
                        "type": account["type"],
                        "balance": account["balance"],
                        "currency": account["currency"],
                        "status": account["status"],
                    }
                )

        transaction_rows = []
        for tx in self.simulation.transactions:
            item = self._transaction_to_dict(tx)
            transaction_rows.append(
                {
                    "tx_id": item["tx_id"],
                    "created_at": item["created_at"],
                    "processed_at": item["processed_at"] or "",
                    "type": item["type"],
                    "amount": item["amount"],
                    "currency": item["currency"],
                    "commission": item["commission"],
                    "status": item["status"],
                    "sender_id": item["sender_id"] or "",
                    "recipient_id": item["recipient_id"] or "",
                    "rejection_reason": item["rejection_reason"] or "",
                }
            )

        risk_rows = []
        for record in self.bank.audit_log.all_records():
            if record.event != "risk_assessment":
                continue
            risk_rows.append(
                {
                    "timestamp": record.timestamp,
                    "level": record.level.name,
                    "client_id": record.client_id or "",
                    "tx_id": record.tx_id or "",
                    "risk_level": record.details.get("risk_level", ""),
                    "risk_score": record.details.get("risk_score", ""),
                    "reasons": "; ".join(
                        record.details.get("reasons", [])
                    ),
                }
            )

        return [
            self._write_csv(
                target / "clients.csv",
                [
                    "client_id", "full_name", "age", "status",
                    "accounts_count", "total_balance",
                    "highest_risk", "suspicious_count",
                ],
                client_rows,
            ),
            self._write_csv(
                target / "accounts.csv",
                [
                    "client_id", "owner", "account_id", "type",
                    "balance", "currency", "status",
                ],
                account_rows,
            ),
            self._write_csv(
                target / "transactions.csv",
                [
                    "tx_id", "created_at", "processed_at", "type",
                    "amount", "currency", "commission", "status",
                    "sender_id", "recipient_id", "rejection_reason",
                ],
                transaction_rows,
            ),
            self._write_csv(
                target / "risks.csv",
                [
                    "timestamp", "level", "client_id", "tx_id",
                    "risk_level", "risk_score", "reasons",
                ],
                risk_rows,
            ),
        ]

    # ------------------------------------------------------------------
    # Диаграммы matplotlib
    # ------------------------------------------------------------------

    @staticmethod
    def _load_pyplot() -> Any:
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError as exc:
            raise RuntimeError(
                "Для графиков установите matplotlib: "
                "python -m pip install -r requirements.txt"
            ) from exc
        matplotlib.rcParams["font.family"] = "DejaVu Sans"
        return plt

    def _save_account_types_chart(self, plt: Any, path: Path) -> Path:
        totals: Dict[str, float] = {}
        for account in self.bank.accounts.values():
            if account.status == AccountStatus.CLOSED:
                continue
            info = account.get_account_info()
            totals[info["type"]] = (
                totals.get(info["type"], 0.0)
                + self.bank.convert_to_rub(
                    info["balance"], info["currency"]
                )
            )

        positive = {key: value for key, value in totals.items() if value > 0}
        fig, axis = plt.subplots(figsize=(8, 6))
        if positive:
            labels = [
                self.ACCOUNT_TYPE_LABELS.get(key, key) for key in positive
            ]
            axis.pie(
                list(positive.values()),
                labels=labels,
                autopct="%1.1f%%",
                startangle=90,
            )
            axis.axis("equal")
        else:
            axis.text(0.5, 0.5, "Нет положительных балансов", ha="center")
        axis.set_title("Структура балансов по типам счетов")
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

    def _save_transaction_statuses_chart(
        self, plt: Any, path: Path
    ) -> Path:
        stats = self.simulation.transaction_statistics()["by_status"]
        fig, axis = plt.subplots(figsize=(10, 6))
        bars = axis.bar(
            list(stats.keys()),
            list(stats.values()),
            color="#4C78A8",
        )
        axis.set_title("Транзакции по итоговым статусам")
        axis.set_xlabel("Статус")
        axis.set_ylabel("Количество")
        axis.tick_params(axis="x", rotation=20)
        axis.bar_label(bars)
        axis.grid(axis="y", alpha=0.25)
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

    def _save_balance_history_chart(self, plt: Any, path: Path) -> Path:
        history = self.simulation.balance_history
        fig, axis = plt.subplots(figsize=(10, 6))
        if history:
            steps = list(range(len(history)))
            balances = [item[1] for item in history]
            axis.plot(steps, balances, marker="o", linewidth=2, markersize=4)
        else:
            axis.text(0.5, 0.5, "История баланса отсутствует", ha="center")
        axis.set_title("Движение общего баланса банка")
        axis.set_xlabel("Номер шага (0 — до операций)")
        axis.set_ylabel("Общий баланс, RUB")
        axis.grid(alpha=0.25)
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

    def _save_risk_levels_chart(self, plt: Any, path: Path) -> Path:
        levels = self._risk_report_data()["risk_levels"]
        positive = {
            self.RISK_LEVEL_LABELS[key]: value
            for key, value in levels.items()
            if value > 0
        }

        fig, axis = plt.subplots(figsize=(8, 6))
        if positive:
            axis.pie(
                list(positive.values()),
                labels=list(positive.keys()),
                autopct="%1.1f%%",
                startangle=90,
            )
            axis.axis("equal")
        else:
            axis.text(0.5, 0.5, "Оценок риска нет", ha="center")
        axis.set_title("Распределение операций по уровням риска")
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

    def _save_risk_reasons_chart(self, plt: Any, path: Path) -> Path:
        reasons = self._risk_report_data()["reason_counts"]
        ordered = sorted(
            reasons.items(), key=lambda item: (item[1], item[0])
        )

        fig, axis = plt.subplots(figsize=(10, 6))
        if ordered:
            labels = [item[0] for item in ordered]
            counts = [item[1] for item in ordered]
            bars = axis.barh(labels, counts, color="#E45756")
            axis.bar_label(bars)
        else:
            axis.text(0.5, 0.5, "Причины риска отсутствуют", ha="center")
        axis.set_title("Количество срабатываний причин риска")
        axis.set_xlabel("Количество операций")
        axis.grid(axis="x", alpha=0.25)
        fig.tight_layout()
        fig.savefig(path, dpi=150)
        plt.close(fig)
        return path

    def save_charts(
        self,
        output_dir: Optional[Union[str, Path]] = None,
    ) -> List[Path]:
        target = (
            Path(output_dir)
            if output_dir is not None
            else self.output_dir
        )
        target.mkdir(parents=True, exist_ok=True)
        plt = self._load_pyplot()

        return [
            self._save_account_types_chart(
                plt, target / "account_types_pie.png"
            ),
            self._save_transaction_statuses_chart(
                plt, target / "transaction_statuses_bar.png"
            ),
            self._save_balance_history_chart(
                plt, target / "balance_history_line.png"
            ),
            self._save_risk_levels_chart(
                plt, target / "risk_levels_pie.png"
            ),
            self._save_risk_reasons_chart(
                plt, target / "risk_reasons_bar.png"
            ),
        ]
