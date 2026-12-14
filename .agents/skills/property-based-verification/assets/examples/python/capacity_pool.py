class InvalidAmountError(ValueError):
    pass


class InsufficientCapacityError(ValueError):
    pass


class InsufficientReservationError(ValueError):
    pass


class CapacityPool:
    def __init__(self) -> None:
        self._reserved: int = 0

    @property
    def reserved(self) -> int:
        return self._reserved

    def reserve(self, amount: int) -> None:
        self._validate_amount(amount)
        if self._reserved + amount > 100:
            raise InsufficientCapacityError()
        self._reserved += amount

    def release(self, amount: int) -> None:
        self._validate_amount(amount)
        if amount > self._reserved:
            raise InsufficientReservationError()
        self._reserved -= amount

    @staticmethod
    def _validate_amount(amount: int) -> None:
        if type(amount) is not int or amount <= 0:
            raise InvalidAmountError()
