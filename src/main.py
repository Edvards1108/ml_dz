from models import (
    SavingsAccount,
    PremiumAccount,
    InvestmentAccount,
    InsufficientFundsError,
)


def demo():
    print("=" * 60)
    print("ДЕМОНСТРАЦИЯ ДНЯ 2: Продвинутые типы счетов")
    print("=" * 60)

    print("\n=== SavingsAccount ===")
    savings = SavingsAccount("Анна Смирнова", min_balance=500, monthly_rate=0.006, balance=2000, currency="RUB")
    print(savings)
    interest = savings.apply_monthly_interest()
    print(f"Начислено процентов: {interest:.2f}")
    print(f"После начисления: {savings}")

    try:
        savings.withdraw(1600)
    except InsufficientFundsError as e:
        print(f"Ошибка снятия: {e}")

    savings.withdraw(1000)
    print(f"После допустимого снятия: {savings}")

    print("\n=== PremiumAccount ===")
    premium = PremiumAccount("Дмитрий Козлов", overdraft_limit=10000, commission=100, balance=3000, currency="RUB")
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
    for acc in (savings, premium, invest):
        print(acc.get_account_info())
        print("-" * 40)


if __name__ == "__main__":
    demo()