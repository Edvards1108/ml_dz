import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from models import SavingsAccount, PremiumAccount, InvestmentAccount, InsufficientFundsError, InvalidOperationError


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


if __name__ == "__main__":
    test_savings_account()
    test_premium_account()
    test_investment_account()
    print("\nВсе тесты пройдены!")