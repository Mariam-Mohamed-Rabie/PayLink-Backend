
from abc import ABC, abstractmethod
from decimal import ROUND_HALF_UP, Decimal


class FeeStrategy(ABC):

    @abstractmethod
    def calculate(self, amount: Decimal) -> Decimal:
        pass


class FixedFeeStrategy(FeeStrategy):

    def __init__(self, fee: Decimal):
        self.fee = fee

    def calculate(self, amount: Decimal) -> Decimal:
        return self.fee

class PercentageFeeStrategy(FeeStrategy):

    def __init__(
        self,
        percentage: Decimal,
        minimum_fee: Decimal
    ):
        self.percentage = percentage
        self.minimum_fee = minimum_fee

    def calculate(self, amount: Decimal) -> Decimal:
        calculated_fee = amount * self.percentage
        final_fee = max(calculated_fee, self.minimum_fee)

        return final_fee.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP
        )

class TieredFeeStrategy(FeeStrategy):

    def __init__(
        self,
        threshold: Decimal,
        lower_fee: Decimal,
        upper_fee: Decimal
    ):
        self.threshold = threshold
        self.lower_fee = lower_fee
        self.upper_fee = upper_fee

    def calculate(self, amount: Decimal) -> Decimal:
        if amount <= self.threshold:
            return self.lower_fee

        return self.upper_fee


class FeeCalculator:

    def __init__(self, strategies: dict[str, FeeStrategy]):
        self.strategies = strategies

    def calculate_fee(
        self,
        service_type: str,
        amount: Decimal,
        promotion_active: bool = False,
    ) -> Decimal:

        # An active promotion waives the service fee.
        if promotion_active:
            return Decimal("0.00")

        strategy = self.strategies.get(service_type)

        if strategy is None:
            raise ValueError(
                f"No fee strategy configured for service: {service_type}"
            )

        return strategy.calculate(amount)
