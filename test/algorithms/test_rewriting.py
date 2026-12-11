from __future__ import annotations

from aigverse.algorithms import aig_cut_rewriting, equivalence_checking
from aigverse.networks import Aig


def test_empty_aigs() -> None:
    aig1 = Aig()
    aig2 = aig1.clone()

    aig1 = aig_cut_rewriting(aig1)

    assert equivalence_checking(aig1, aig2) is True


def test_simple_aigs(equivalent_two_output_aigs: tuple[Aig, Aig]) -> None:
    aig1, aig2 = equivalent_two_output_aigs

    aig1 = aig_cut_rewriting(aig1)

    assert equivalence_checking(aig1, aig2) is True
    assert equivalence_checking(aig1, aig1.clone()) is True


def test_aig_and_its_negated_copy(aig_and_negated_copy_pair: tuple[Aig, Aig]) -> None:
    aig1, aig2 = aig_and_negated_copy_pair

    aig1 = aig_cut_rewriting(aig1)

    assert equivalence_checking(aig1, aig2) is False

    aig2 = aig_cut_rewriting(aig2)

    assert equivalence_checking(aig1, aig2) is False


def test_equivalent_node_merger(implicant_reduction_aig: Aig) -> None:
    # x0 * !(!x0 * !x1) == > x0
    aig1 = implicant_reduction_aig

    aig_before = aig1.clone()

    aig1 = aig_cut_rewriting(aig1)

    assert equivalence_checking(aig1, aig_before) is True


def test_positive_divisor_substitution(positive_divisor_substitution_aig: Aig) -> None:
    # x1 * ( x0 * x1 ) ==> x0 * x1
    aig2 = positive_divisor_substitution_aig

    aig_before = aig2.clone()

    aig2 = aig_cut_rewriting(aig2)

    assert equivalence_checking(aig2, aig_before) is True


def test_negative_divisor_substitution(implicant_reduction_aig: Aig) -> None:
    # x0 * !(!x0 * !x1) == > x0
    aig = implicant_reduction_aig

    aig_before = aig.clone()

    aig = aig_cut_rewriting(aig)

    assert equivalence_checking(aig, aig_before) is True


def test_parameters(implicant_reduction_aig: Aig) -> None:
    aig = implicant_reduction_aig

    aig2 = aig.clone()

    aig = aig_cut_rewriting(
        aig,
        cut_size=8,
        cut_limit=12,
        minimize_truth_table=False,
        allow_zero_gain=True,
        use_dont_cares=True,
        min_cand_cut_size=4,
        min_cand_cut_size_override=5,
        preserve_depth=True,
        verbose=True,
        very_verbose=True,
    )

    assert equivalence_checking(aig, aig2) is True


def test_return_new_does_not_mutate_input(implicant_reduction_aig: Aig) -> None:
    aig = implicant_reduction_aig

    aig_before = aig.clone()
    aig_before_index_list = aig_before.to_index_list().raw()
    result = aig_cut_rewriting(aig)

    assert result is not None
    assert result.to_index_list().raw() == aig_before_index_list
    assert equivalence_checking(result, aig_before) is True
