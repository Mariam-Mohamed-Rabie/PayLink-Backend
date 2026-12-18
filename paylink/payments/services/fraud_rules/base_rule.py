
from abc import ABC, abstractmethod


class FraudRule(ABC):
    def __init__(self):
        self.next_rule = None

    def set_next(self, rule):
        self.next_rule = rule
        return rule

    async def check(self, context):
        passed = await self.validate(context)

        if not passed:
            return False

        if self.next_rule:
            return await self.next_rule.check(context)

        return True

    @abstractmethod
    async def validate(self, context):
        pass
