from __future__ import annotations

from aigverse.algorithms import cleanup_dangling, simulate
from aigverse.networks import Klut, NamedKlut


def test_cleanup_plain_klut(asymmetric_klut: Klut) -> None:
    """Test that cleanup removes a dangling LUT without changing the input."""
    asymmetric_klut.create_xor(asymmetric_klut.pi_at(0), asymmetric_klut.pi_at(1))

    result = cleanup_dangling(asymmetric_klut)

    assert type(result) is Klut
    assert result.num_gates == 1
    assert asymmetric_klut.num_gates == 2
    assert simulate(result)[0].to_binary() == "0010"


def test_cleanup_named_klut(named_klut_basic: NamedKlut) -> None:
    """Test that cleanup keeps names and realigns output names after removing redundant outputs."""
    ntk = named_klut_basic
    gate = ntk.po_at(0)
    ntk.set_name(gate, "g")
    ntk.create_xor(ntk.pi_at(0), ntk.create_pi("unused"))
    ntk.create_po(ntk.pi_at(0), "direct")
    ntk.create_po(ntk.get_constant(False), "zero")
    ntk.create_po(gate)
    ntk.create_po(gate, "duplicate")

    result = cleanup_dangling(ntk)

    assert isinstance(result, NamedKlut)
    assert result.num_gates == 1
    assert ntk.num_gates == 2
    assert simulate(result) == simulate(ntk)
    assert result.get_network_name() == "top"
    assert result.get_name(result.pi_at(2)) == "unused"
    assert result.get_output_name(1) == "direct"

    compact = cleanup_dangling(result, remove_dangling_pis=True, remove_redundant_pos=True)

    assert compact.num_pis == 2
    assert compact.num_pos == 3
    assert compact.get_output_name(0) == "out"
    assert not compact.has_output_name(1)
    assert compact.get_output_name(2) == "duplicate"
    assert compact.get_name(compact.po_at(0)) == "g"
    assert result.get_output_name(1) == "direct"
