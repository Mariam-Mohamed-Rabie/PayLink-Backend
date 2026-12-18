
from abc import ABC, abstractmethod


class FraudRule(ABC):

    def __init__(self):
        self.next_rule = None

    def set_next(self, rule):
        self.next_rule = rule
        return rule

    def check(self, context):

        passed = self.validate(context)

        if not passed:
            return False

        if self.next_rule:
            return self.next_rule.check(context)

        return True

    @abstractmethod
    def validate(self, context):
        pass
