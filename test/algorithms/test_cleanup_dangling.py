from __future__ import annotations

from aigverse.algorithms import cleanup_dangling, simulate
from aigverse.networks import Klut


def test_cleanup_plain_klut(asymmetric_klut: Klut) -> None:
    """Test that cleanup removes a dangling LUT without changing the input."""
    asymmetric_klut.create_xor(asymmetric_klut.pi_at(0), asymmetric_klut.pi_at(1))

    result = cleanup_dangling(asymmetric_klut)

    assert type(result) is Klut
    assert result.num_gates == 1
    assert asymmetric_klut.num_gates == 2
    assert simulate(result)[0].to_binary() == "0010"
