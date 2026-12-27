"""Демонстрация системы отчётности и визуализации Дня 7."""
from __future__ import annotations

from pathlib import Path
from typing import Union

from day6_demo import BankSimulation
from models.day7 import ReportBuilder


def run_day7_demo(
    output_dir: Union[str, Path] = "reports",
) -> ReportBuilder:
    simulation = BankSimulation()
    simulation.run()
    builder = ReportBuilder(simulation, output_dir=output_dir)
    client = simulation.clients[0]

    print(builder.build_client_report(client.client_id))
    print("\n" + "=" * 70 + "\n")
    print(builder.build_bank_report())
    print("\n" + "=" * 70 + "\n")
    print(builder.build_risk_report())

    json_path = builder.export_to_json()
    csv_paths = builder.export_to_csv()
    chart_paths = builder.save_charts()

    print("\nСохранённые файлы:")
    print("  JSON:", json_path)
    for path in csv_paths:
        print("  CSV:", path)
    for path in chart_paths:
        print("  PNG:", path)

    return builder


if __name__ == "__main__":
    run_day7_demo()
