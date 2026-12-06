"""Integer calculations for the D-07 FUNCTIONAL_TEST referral policy."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CaptureFunding:
    promotional: int
    referral: int
    paid: int
    unknown_legacy: int

    def __post_init__(self):
        if any(type(amount) is not int or amount < 0 for amount in self.amounts):
            raise ValueError("funding amounts must be nonnegative integers")

    @property
    def amounts(self) -> tuple[int, int, int, int]:
        return self.promotional, self.referral, self.paid, self.unknown_legacy


def cumulative_refund(capture: CaptureFunding, returned: int) -> CaptureFunding:
    """Allocate a cumulative refund using highest averages and stable category order.

    Each category contributes a sequence with priorities weight/1, weight/2,
    and so on, stopping at its original capture. A larger refund takes a
    longer prefix of the same merged sequence. All entries at or above
    total/returned can be counted in bulk using integer division.
    """
    weights = capture.amounts
    total = sum(weights)
    if type(returned) is not int or not 0 <= returned <= total:
        raise ValueError("cumulative refund exceeds capture or is invalid")
    if not returned:
        return CaptureFunding(0, 0, 0, 0)

    allocated = [returned * weight // total for weight in weights]
    for _ in range(returned - sum(allocated)):
        best = None
        for index, weight in enumerate(weights):
            if allocated[index] == weight:
                continue
            if best is None or weight * (allocated[best] + 1) > weights[best] * (allocated[index] + 1):
                best = index
        allocated[best] += 1
    return CaptureFunding(*allocated)


def reward_tokens(capture: CaptureFunding, returned: int, rate_bps: int) -> int:
    """Recalculate the allowed reward from the original eligible paid amount."""
    if type(rate_bps) is not int or not 0 <= rate_bps <= 10_000:
        raise ValueError("invalid basis point rate")
    refunded = cumulative_refund(capture, returned)
    return (capture.paid - refunded.paid) * rate_bps // 10_000


def allocate_reserve(available: CaptureFunding, amount: int) -> CaptureFunding:
    """Select sources in approved spend order from a locked balance snapshot."""
    if type(amount) is not int or not 0 <= amount <= sum(available.amounts):
        raise ValueError("reserve exceeds available funds or is invalid")
    allocations = []
    for balance in available.amounts:
        used = min(balance, amount)
        allocations.append(used)
        amount -= used
    return CaptureFunding(*allocations)


CAPTURE_V1_TRIGGER = 'CAPTURE_V1'
TOPUP_V2_TRIGGER = 'TOPUP_V2'
UNKNOWN_LEGACY_MARKER = 'UNKNOWN_LEGACY'
SUPPORTED_TRIGGER_MODES = frozenset({CAPTURE_V1_TRIGGER, TOPUP_V2_TRIGGER})
ELIGIBLE_V2_SOURCE_KINDS = frozenset({'paid_topup', 'stars_topup', 'gateway_topup'})
EXCLUDED_V2_SOURCE_KINDS = frozenset({
    'demo', 'test', 'manual_credit', 'promotional', 'referral_reward', 'unverified',
})


def topup_v2_reward_tokens(basis_units: int, rate_bps: int, min_eligible_units: int = 1) -> int:
    """Integer floor reward for a confirmed purchased top-up (FC11)."""
    if type(basis_units) is not int or basis_units < 0:
        raise ValueError("basis_units must be a nonnegative integer")
    if type(rate_bps) is not int or not 0 <= rate_bps <= 10_000:
        raise ValueError("invalid basis point rate")
    if type(min_eligible_units) is not int or min_eligible_units < 1:
        raise ValueError("min_eligible_units must be a positive integer")
    if basis_units < min_eligible_units:
        return 0
    return (basis_units * rate_bps) // 10_000


def topup_v2_cumulative_returned_units(
    basis_units: int,
    cumulative_returned_minor: int,
    original_minor: int,
) -> int:
    """Exact integer ceiling of returned purchased basis units (FC12)."""
    if type(basis_units) is not int or basis_units <= 0:
        raise ValueError("basis_units must be a positive integer")
    if type(original_minor) is not int or original_minor <= 0:
        raise ValueError("original_minor must be a positive integer")
    if type(cumulative_returned_minor) is not int or not 0 <= cumulative_returned_minor <= original_minor:
        raise ValueError("cumulative_returned_minor out of bounds")
    if cumulative_returned_minor == 0:
        return 0
    returned = (basis_units * cumulative_returned_minor + original_minor - 1) // original_minor
    return min(basis_units, returned)


def topup_v2_refund_reversal_delta(
    *,
    basis_units: int,
    original_minor: int,
    cumulative_returned_minor: int,
    original_rate_bps: int,
    original_reward: int,
    previously_reversed: int = 0,
) -> tuple[int, int, int, int]:
    """Compute (returned_units, permitted_remaining, cumulative_reversed, delta_reversed) per FC12."""
    if type(original_reward) is not int or original_reward < 0:
        raise ValueError("original_reward must be a nonnegative integer")
    if type(previously_reversed) is not int or not 0 <= previously_reversed <= original_reward:
        raise ValueError("previously_reversed out of bounds")
    returned_units = topup_v2_cumulative_returned_units(
        basis_units, cumulative_returned_minor, original_minor,
    )
    remaining_basis = max(0, basis_units - returned_units)
    permitted_remaining = topup_v2_reward_tokens(remaining_basis, original_rate_bps, min_eligible_units=1)
    desired_cumulative = max(previously_reversed, min(original_reward, max(0, original_reward - permitted_remaining)))
    delta_reversed = desired_cumulative - previously_reversed
    return returned_units, permitted_remaining, desired_cumulative, delta_reversed
