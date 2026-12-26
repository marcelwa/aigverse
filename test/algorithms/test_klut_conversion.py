from __future__ import annotations

from hashlib import shake_256

import pytest

from aigverse.algorithms import convert_klut_to_aig, simulate
from aigverse.networks import Aig, Klut, NamedAig, NamedKlut
from aigverse.utils import TruthTable, cofactor0, cofactor1


def test_conversion_preserves_named_interface(named_klut_basic: NamedKlut) -> None:
    """Test that a NamedKlut converts to an independent NamedAig with the same names."""
    converted = convert_klut_to_aig(named_klut_basic)

    assert isinstance(converted, NamedAig)
    assert converted.get_network_name() == "conjunction"
    assert converted.get_name(converted.make_signal(converted.pi_at(0))) == "a"
    assert converted.get_output_name(0) == "out"
    assert simulate(converted) == simulate(named_klut_basic)
    converted.create_pi()
    assert named_klut_basic.num_pis == 2


@pytest.mark.parametrize("name", ["a", ""])
def test_conversion_keeps_input_names_of_reduced_gates(name: str) -> None:
    """Test that a gate reducing to a wire does not rename the input it forwards."""
    ntk = NamedKlut()
    a = ntk.create_pi(name)
    double_inversion = ntk.create_not(ntk.create_not(a))
    ntk.set_name(double_inversion, "alias")
    ntk.create_po(double_inversion, "out")

    converted = convert_klut_to_aig(ntk)

    signal = converted.make_signal(converted.pi_at(0))
    assert converted.has_name(signal) == bool(name)
    assert not name or converted.get_name(signal) == name
    assert converted.get_output_name(0) == "out"


def test_conversion_preserves_asymmetric_function(asymmetric_klut: Klut) -> None:
    """Test that conversion respects LUT fanin order."""
    converted = convert_klut_to_aig(asymmetric_klut)

    assert type(converted) is Aig
    assert simulate(converted)[0].to_binary() == "0010"


@pytest.mark.parametrize(
    ("num_inputs", "hexadecimal"),
    [(6, "e39a51c6872d04bf"), (12, shake_256(b"aigverse wide LUT conversion").hexdigest(512))],
    ids=["six-input", "twelve-input"],
)
def test_conversion_decomposes_wide_lut(num_inputs: int, hexadecimal: str) -> None:
    """Test that a wide LUT with full support converts correctly, including inverted and constant outputs."""
    ntk = Klut()
    inputs = [ntk.create_pi() for _ in range(num_inputs)]
    function = TruthTable(num_inputs)
    function.create_from_hex_string(hexadecimal)
    assert all(cofactor0(function, i) != cofactor1(function, i) for i in range(num_inputs))
    gate = ntk.create_node(inputs, function)
    for signal in (gate, gate, ntk.create_not(gate), ntk.get_constant(False), ntk.get_constant(True)):
        ntk.create_po(signal)

    outputs = simulate(convert_klut_to_aig(ntk))

    assert outputs[:3] == [function, function, ~function]
    assert outputs[3].is_const0()
    assert outputs[4].is_const1()
