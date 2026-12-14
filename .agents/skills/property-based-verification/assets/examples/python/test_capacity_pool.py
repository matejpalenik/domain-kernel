from typing import override

import pytest
from hypothesis import example, given, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule

from capacity_pool import (
    CapacityPool,
    InsufficientCapacityError,
    InsufficientReservationError,
    InvalidAmountError,
)


@given(amount=st.integers(min_value=1, max_value=100))
@example(amount=100)
def test_reserve_increases_reserved_units(amount: int) -> None:
    pool = CapacityPool()

    pool.reserve(amount)

    assert pool.reserved == amount


@given(initial=st.integers(min_value=1, max_value=100), data=st.data())
def test_rejected_reservation_preserves_state(initial: int, data: st.DataObject) -> None:
    pool = CapacityPool()
    pool.reserve(initial)
    amount = data.draw(st.integers(min_value=101 - initial, max_value=100))

    with pytest.raises(InsufficientCapacityError):
        pool.reserve(amount)

    assert pool.reserved == initial


@given(initial=st.integers(min_value=1, max_value=99), data=st.data())
def test_rejected_release_preserves_state(initial: int, data: st.DataObject) -> None:
    pool = CapacityPool()
    pool.reserve(initial)
    amount = data.draw(st.integers(min_value=initial + 1, max_value=100))

    with pytest.raises(InsufficientReservationError):
        pool.release(amount)

    assert pool.reserved == initial


def test_release_from_empty_pool_preserves_state() -> None:
    pool = CapacityPool()

    with pytest.raises(InsufficientReservationError):
        pool.release(1)

    assert pool.reserved == 0


@pytest.mark.parametrize("amount", [0, -1])
def test_invalid_reservation_preserves_state(amount: int) -> None:
    pool = CapacityPool()

    with pytest.raises(InvalidAmountError):
        pool.reserve(amount)

    assert pool.reserved == 0


class CapacityPoolMachine(RuleBasedStateMachine):
    @override
    def __init__(self) -> None:
        super().__init__()
        self._pool = CapacityPool()
        self._expected: int = 0

    @precondition(lambda self: self._expected < 100)
    @rule(data=st.data())
    def reserve(self, data: st.DataObject) -> None:
        amount = data.draw(st.integers(min_value=1, max_value=100 - self._expected))

        self._pool.reserve(amount)
        self._expected += amount

        assert self._pool.reserved == self._expected

    @precondition(lambda self: self._expected > 0)
    @rule(data=st.data())
    def release(self, data: st.DataObject) -> None:
        amount = data.draw(st.integers(min_value=1, max_value=self._expected))

        self._pool.release(amount)
        self._expected -= amount

        assert self._pool.reserved == self._expected

    @invariant()
    def reserved_units_match_the_contract(self) -> None:
        assert 0 <= self._pool.reserved <= 100
        assert self._pool.reserved == self._expected


TestCapacityPool = CapacityPoolMachine.TestCase
