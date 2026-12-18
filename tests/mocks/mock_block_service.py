
class MockBlockService:

    def __init__(self):
        self.blocked_accounts = []

    def block_account(
        self,
        user_id: int,
        duration_minutes: int,
        reason: str
    ):
        block = {
            "user_id": user_id,
            "duration_minutes": duration_minutes,
            "reason": reason
        }

        self.blocked_accounts.append(block)
        return block

    def is_account_blocked(self, user_id: int):
        return any(
            block["user_id"] == user_id
            for block in self.blocked_accounts
        )
