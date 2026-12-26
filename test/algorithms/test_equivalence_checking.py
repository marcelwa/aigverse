from __future__ import annotations

import pytest

from aigverse.algorithms import equivalence_checking
from aigverse.networks import Aig, Klut
from aigverse.utils import TruthTable


def test_empty_aigs() -> None:
    aig1 = Aig()
    aig2 = Aig()

    assert equivalence_checking(aig1, aig2) is True


@pytest.mark.parametrize("functional_reduction", [True, False])
@pytest.mark.parametrize("equivalent", [True, False])
def test_constant_aigs(*, functional_reduction: bool, equivalent: bool) -> None:
    aig1 = Aig()
    aig2 = Aig()
    aig1.create_po(aig1.get_constant(False))
    aig2.create_po(aig2.get_constant(not equivalent))

    assert equivalence_checking(aig1, aig2, functional_reduction=functional_reduction) is equivalent


def test_simple_aigs(equivalent_two_output_aigs: tuple[Aig, Aig]) -> None:
    aig1, aig2 = equivalent_two_output_aigs

    assert equivalence_checking(aig1, aig2) is True
    assert equivalence_checking(aig1, aig1.clone()) is True

    extra = aig2.create_pi()
    aig2.create_po(extra)

    with pytest.raises(RuntimeError, match=r".*"):
        equivalence_checking(aig1, aig2)


def test_aig_and_its_negated_copy(aig_and_negated_copy_pair: tuple[Aig, Aig]) -> None:
    aig1, aig2 = aig_and_negated_copy_pair

    assert equivalence_checking(aig1, aig2) is False


@pytest.mark.parametrize("functional_reduction", [True, False])
@pytest.mark.parametrize("left_klut", [True, False])
@pytest.mark.parametrize("right_klut", [True, False])
def test_aig_and_klut_pairs(
    asymmetric_klut: Klut, *, functional_reduction: bool, left_klut: bool, right_klut: bool
) -> None:
    aig = Aig()
    a, b = aig.create_pi(), aig.create_pi()
    aig.create_po(aig.create_and(a, ~b))
    left = asymmetric_klut if left_klut else aig
    right = asymmetric_klut if right_klut else aig

    assert equivalence_checking(left, right, functional_reduction=functional_reduction) is True

    other = Klut()
    x, y = other.create_pi(), other.create_pi()
    other.create_po(other.create_and(x, y))

    assert equivalence_checking(left, other, functional_reduction=functional_reduction) is False


def test_klut_pairs_reject_mismatched_interfaces(simple_and_aig: Aig) -> None:
    with pytest.raises(RuntimeError, match="PIs or POs"):
        equivalence_checking(simple_and_aig, Klut())


def test_lut_too_wide_for_cnf_is_rejected_on_either_side() -> None:
    # The 32-variable truth table makes this test peak at about 2 GB, so both sides share one network.
    wide, narrow = Klut(), Klut()
    function = TruthTable(32)
    function.set_bit(0)
    wide.create_po(wide.create_node([wide.create_pi() for _ in range(32)], function))
    narrow.create_po(narrow.get_constant(False))

    for spec, impl in ((wide, narrow), (narrow, wide)):
        with pytest.raises(ValueError, match="fewer than 32 fanins"):
            equivalence_checking(spec, impl)
