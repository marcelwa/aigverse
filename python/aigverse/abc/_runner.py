"""Invocation of the external ABC process."""

from __future__ import annotations

import re
import shlex
import subprocess
import tempfile
from dataclasses import dataclass
from keyword import iskeyword
from pathlib import Path
from typing import TYPE_CHECKING, TypeVar, overload

from typing_extensions import override

from ..networks import Aig, Klut, NamedAig, NamedKlut, SequentialAig
from ._binary import abc_binary, abc_rc, validate_binary
from ._errors import AbcExecutionError, AbcTimeoutError

if TYPE_CHECKING:
    import os
    from collections.abc import Sequence
    from typing import Any, Literal

__all__ = ["Command", "CommandWrapper", "run_commands", "run_script"]

AigT = TypeVar("AigT", bound=Aig)
NetworkT = TypeVar("NetworkT", bound=Aig | Klut)

_INPUT_FILE = "in.aig"
_OUTPUT_FILE = "out.aig"

# A name that BLIF reads back as one token and ABC does not give to an internal node.
_BLIF_NAME = re.compile(r"(?!new_n[0-9]+(_[0-9]+)?\Z)[^\0-\x20\x7f#\\]+")

# Extra seconds granted to the process on top of a budget ABC was given itself.
# ABC needs to write its result out after its internal limit expires, and killing
# it in that window would throw away exactly the work the budget was meant to
# preserve.
_BACKSTOP_MARGIN = 60.0

# Substrings that mark a failure in ABC's output. ABC exits with status 0 even for
# unknown commands and unreadable files, so its output is the only signal available.
# Deliberately a whitelist rather than a bare search for "error", which would match
# benign banner text.
_ERROR_MARKERS = (
    "** cmd error",
    "unknown command",
    "cannot open",
    "cannot read",
    "cannot write",
    "wrong number of arguments",
    "there is no current network",
    "there is no aig",
    "empty network",
    "syntax error",
    # emitted when the script left a mapped netlist or a LUT network behind,
    # which ABC refuses to write as AIGER
    "only possible for structurally hashed",
    # `if` reports this but succeeds, leaving the unmapped network behind
    "fpga mapping has failed",
)


def _find_error(output: str) -> str | None:
    """Scans captured ABC output for a known failure marker.

    Args:
        output: The output captured from ABC.

    Returns:
        The first offending line, or ``None`` if no marker was found.
    """
    for line in output.splitlines():
        lowered = line.lower()
        for marker in _ERROR_MARKERS:
            if marker in lowered:
                return line.strip()
    return None


@dataclass(frozen=True)
class Command:
    """One ABC command with its switches, built without being run.

    Every wrapper's ``cmd()`` returns one of these, e.g.
    ``abc.rewrite.cmd(zero_cost=True)``. It renders as the command ABC takes, and
    :func:`run_script`, :func:`run_commands` and
    :func:`~aigverse.abc.run_many` accept it wherever they accept a command
    string -- a whole script is a sequence of them.
    """

    #: The command as ABC takes it, e.g. ``"rewrite -z"``.
    text: str

    @override
    def __str__(self) -> str:
        """Renders the command in ABC's own syntax.

        Returns:
            The command as ABC takes it.
        """
        return self.text


class CommandWrapper:
    """What every wrapper is: callable on a network, with a ``cmd()`` that only builds.

    ``abc.rewrite`` and its siblings are module-level instances of one subclass each,
    so a subclass's lowercased name is the instance's public name, with an
    underscore appended for Python keywords. ``repr()`` shows that name in
    place of an object address.
    """

    cmd: staticmethod[..., Command]
    """Builds the wrapper's command without running it.

    Each wrapper declares its own options here; its ``__call__`` takes the same
    ones plus the run parameters.
    """

    @override
    def __repr__(self) -> str:
        """Renders the wrapper as the public name it is reached by.

        Returns:
            The dotted name, e.g. ``aigverse.abc.rewrite`` or ``aigverse.abc.gia.dc2``.
        """
        module = type(self).__module__.removesuffix("._commands")
        name = type(self).__name__.lower()
        return f"{module}.{name}{'_' if iskeyword(name) else ''}"


def join_commands(commands: str | Command | Sequence[str | Command]) -> str:
    """Normalizes user-supplied ABC commands into a single command string.

    Args:
        commands: A single ``;``-separated command string, a :class:`Command`, or
            a sequence of individual commands.

    Returns:
        The commands as one ``;``-separated string.

    Raises:
        ValueError: If no command was given, or a command contains a NUL byte.
    """
    joined = str(commands) if isinstance(commands, (str, Command)) else "; ".join(str(command) for command in commands)
    if not joined.strip():
        msg = "no ABC commands given"
        raise ValueError(msg)
    if "\0" in joined:
        msg = "ABC commands must not contain NUL bytes"
        raise ValueError(msg)
    return joined


def budgeted_timeout(timeout: float | None) -> float | None:
    """Turns a user-facing budget into the process timeout that backs it.

    Commands that accept a budget of their own are given it, so that ABC stops on
    its own terms and returns the best result it has. The process timeout is then
    only a backstop for the case where ABC does not honour its budget at all --
    it is deliberately generous, because killing the process discards the work.

    Args:
        timeout: The budget the caller asked for, or ``None`` for no limit.

    Returns:
        The process timeout to enforce, or ``None`` for no limit.
    """
    return None if timeout is None else timeout + _BACKSTOP_MARGIN


def resolve_binary(binary: str | os.PathLike[str] | None) -> Path:
    """Resolves the ABC executable a call should use.

    A per-call override is validated exactly as
    :func:`~aigverse.abc.set_abc_binary` validates the process-wide one, so a
    path that does not exist or is not executable is reported as an
    :exc:`AbcNotFoundError` rather than escaping as an ``OSError`` from
    :mod:`subprocess`.

    Args:
        binary: An explicit override, or ``None`` to use the configured one.

    Returns:
        Path to the ABC executable.

    Raises:
        AbcNotFoundError: If no ABC executable could be located, or the given
            override does not point at an executable file.
    """
    if binary is None:
        return abc_binary()
    return validate_binary(Path(binary), source="the binary argument")


def check_supported(ntk: Aig) -> None:
    """Rejects anything that is not an AIG.

    Args:
        ntk: The network handed to the bridge.

    Raises:
        TypeError: If ``ntk`` is not an ``Aig``.
    """
    if not isinstance(ntk, Aig):
        msg = f"expected an Aig, got {type(ntk).__name__}"
        raise TypeError(msg)


def check_gia_supported(ntk: Aig) -> None:
    """Rejects networks the GIA store would silently reshape.

    ABC's ``&read`` rewrites a flip-flop whose reset is neither 0 nor 1 -- it
    reports *Converted 0 1-valued FFs and 1 DC-valued FFs* and models the
    undefined value with an extra primary input, an extra register, and three AND
    nodes. The result would come back with a different interface than it went in
    with, so the network is refused before ABC is started. The classic store
    carries the same network across untouched.

    A reset of 1 is converted too, by complementing the flip-flop, but that costs
    no input and no register and leaves an equivalent network, so it is allowed
    through -- it comes back with a reset of 0.

    Args:
        ntk: The network handed to a ``&``-space command.

    Raises:
        ValueError: If ``ntk`` has a register whose reset value is undefined.
    """
    if not isinstance(ntk, SequentialAig):
        return

    for index in range(ntk.num_registers):
        # mockturtle's `register_init`: 0 and 1 are the defined resets, while
        # `dont_care` (2) and `unknown` (3) both mean "no reset value".
        if ntk.register_at(index).init not in {0, 1}:
            msg = (
                f"register {index} has no defined reset value, which ABC's GIA store cannot "
                "represent: `&read` would model it with an extra primary input and register. "
                "Set an explicit reset of 0 or 1 with `set_register`, or use the classic "
                "namespace, which transfers the network unchanged."
            )
            raise ValueError(msg)


def _check_blif_names(ntk: NamedAig | NamedKlut) -> None:
    """Rejects interface names BLIF cannot carry, which ABC may misread silently.

    Args:
        ntk: The network to transfer as BLIF in either direction.

    Raises:
        ValueError: If a name is not a single BLIF token or labels two signals.
    """
    pis: list[Any] = [ntk.make_signal(node) for node in ntk.pis()]
    named = [(ntk.get_name(signal), signal) for signal in pis if ntk.has_name(signal)]
    named += [(ntk.get_output_name(i), signal) for i, signal in enumerate(ntk.pos()) if ntk.has_output_name(i)]
    signals: dict[str, Any] = {}
    for name, signal in named:
        if not _BLIF_NAME.fullmatch(name) or signals.setdefault(name, signal) != signal:
            msg = (
                f"BLIF cannot carry the interface name {name!r}: names must be nonempty, free of "
                "whitespace, control characters, '#' and '\\', unlike ABC's own 'new_n<number>' and "
                "'new_n<number>_<number>', and must not label two signals"
            )
            raise ValueError(msg)


def _gia_read_drops_names(ntk: Aig) -> bool:
    """Whether ``&read`` loses names, which it keeps only if there are inputs and outputs and all have one.

    Args:
        ntk: The network to inspect.

    Returns:
        ``True`` if the network has names and ``&read`` would drop them.
    """
    if not isinstance(ntk, NamedAig):
        return False
    inputs = [ntk.has_name(ntk.make_signal(node)) for node in ntk.pis()]
    outputs = [ntk.has_output_name(i) for i in range(ntk.num_pos)]
    return any(inputs + outputs) and not (inputs and outputs and all(inputs + outputs))


def check_output_type(output_type: Literal["aig", "klut"]) -> None:
    """Validates the requested output representation.

    Args:
        output_type: The requested output representation.

    Raises:
        ValueError: If the selector is neither ``'aig'`` nor ``'klut'``.
    """
    if not isinstance(output_type, str) or output_type not in {"aig", "klut"}:
        msg = "output_type must be 'aig' or 'klut'"
        raise ValueError(msg)


def check_transfer(ntk: Aig | Klut, output_type: Literal["aig", "klut"], *, gia: bool) -> None:
    """Validates a network and its requested transfer representation.

    Args:
        ntk: The input network.
        output_type: The requested output representation.
        gia: Whether the script uses the GIA store.

    Raises:
        TypeError: If the input is neither an AIG nor a k-LUT network.
        ValueError: If the selector is invalid, LUT output was requested for a
            sequential network, an interface name does not survive BLIF, or the
            GIA store cannot represent a register's reset.
    """
    check_output_type(output_type)
    if not isinstance(ntk, (Aig, Klut)):
        msg = f"expected an Aig or Klut, got {type(ntk).__name__}"
        raise TypeError(msg)
    if output_type == "klut" and isinstance(ntk, SequentialAig):
        msg = "LUT output requires a combinational network"
        raise ValueError(msg)
    if isinstance(ntk, NamedKlut) or (output_type == "klut" and isinstance(ntk, NamedAig)):
        _check_blif_names(ntk)
    if gia and isinstance(ntk, Aig):
        check_gia_supported(ntk)


def run_aig_script(
    ntk: AigT,
    commands: str | Command | Sequence[str | Command],
    *,
    timeout: float | None = None,
    gia: bool = False,
    verbose: bool = False,
    binary: str | os.PathLike[str] | None = None,
) -> AigT:
    """Runs an AIG-only optimization wrapper without widening its input contract.

    Args:
        ntk: The AIG to optimize.
        commands: The optimization script.
        timeout: Seconds to wait for ABC to terminate, or ``None`` for no limit.
        gia: If ``True``, load the network into ABC9's GIA store.
        verbose: If ``True``, print everything ABC wrote.
        binary: Overrides the resolved ABC executable for this call only.

    Returns:
        The optimized network, of the same type as ``ntk``.
    """
    check_supported(ntk)
    return run_script(ntk, commands, timeout=timeout, gia=gia, verbose=verbose, binary=binary)


def run_commands(
    commands: str | Command | Sequence[str | Command],
    *,
    timeout: float | None = None,
    use_init_file: bool = False,
    cwd: str | os.PathLike[str] | None = None,
    binary: str | os.PathLike[str] | None = None,
) -> str:
    """Runs raw ABC commands and returns their combined output.

    No network is transferred; this is the escape hatch for commands such as
    ``version`` or ``print_stats`` on files the caller manages themselves.

    Args:
        commands: A single ``;``-separated command string, a :class:`Command`,
            or a sequence of individual commands.
        timeout: Seconds to wait for ABC to terminate, or ``None`` for no limit.
        use_init_file: If ``False`` (default), ABC is invoked with ``-s`` so that
            no ``abc.rc`` is read and behaviour does not depend on the local
            install. Set to ``True`` to let ABC pick up an ``abc.rc`` from the
            working directory. Prefer :func:`~aigverse.abc.set_abc_rc`, which
            loads one specific file and keeps the isolation.
        cwd: Working directory for the ABC process. Defaults to a fresh
            temporary directory, because ABC writes an ``abc.history`` file into
            wherever it runs. Pass a directory explicitly if the commands refer
            to files by relative path.
        binary: Overrides the resolved ABC executable for this call only.

    Returns:
        Everything ABC wrote to its output.

    Raises:
        ValueError: If no command was given.
        AbcNotFoundError: If no ABC executable could be located.
        AbcTimeoutError: If ABC did not terminate within ``timeout`` seconds.
        AbcExecutionError: If ABC reported an error.
    """
    command = join_commands(commands)
    executable = resolve_binary(binary)

    if cwd is None:
        with tempfile.TemporaryDirectory(prefix="aigverse-abc-") as scratch:
            return run_commands(
                command,
                timeout=timeout,
                use_init_file=use_init_file,
                cwd=scratch,
                binary=executable,
            )

    # A resource file registered via set_abc_rc() is loaded explicitly rather than
    # by dropping -s, so it stays the only one ABC reads and behaviour does not
    # depend on whichever abc.rc happens to sit in the working directory.
    resource_file = abc_rc()
    if resource_file is not None:
        command = f"source {shlex.quote(str(resource_file))}; {command}"

    argv = [str(executable)]
    if not use_init_file:
        argv.append("-s")
    argv += ["-q", command]

    try:
        completed = subprocess.run(
            argv,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        output = exc.output or ""
        if isinstance(output, bytes):
            output = output.decode("utf-8", errors="replace")
        msg = f"ABC did not terminate within {timeout} seconds"
        raise AbcTimeoutError(msg, binary=str(executable), command=command, output=output) from exc

    output = completed.stdout or ""

    # ABC always exits 0, so a non-zero status means it died (signal, OOM).
    if completed.returncode != 0:
        msg = f"ABC terminated with exit code {completed.returncode}"
        raise AbcExecutionError(msg, binary=str(executable), command=command, output=output)

    offending = _find_error(output)
    if offending is not None:
        msg = f"ABC reported an error: {offending}"
        raise AbcExecutionError(msg, binary=str(executable), command=command, output=output)

    return output


@overload
def run_script(
    ntk: AigT,
    commands: str | Command | Sequence[str | Command],
    *,
    output_type: Literal["aig"] = "aig",
    timeout: float | None = ...,
    use_init_file: bool = ...,
    gia: bool = ...,
    verbose: bool = ...,
    binary: str | os.PathLike[str] | None = ...,
) -> AigT: ...


@overload
def run_script(
    ntk: NamedKlut,
    commands: str | Command | Sequence[str | Command],
    *,
    output_type: Literal["aig"] = "aig",
    timeout: float | None = ...,
    use_init_file: bool = ...,
    gia: bool = ...,
    verbose: bool = ...,
    binary: str | os.PathLike[str] | None = ...,
) -> NamedAig: ...


@overload
def run_script(
    ntk: Klut,
    commands: str | Command | Sequence[str | Command],
    *,
    output_type: Literal["aig"] = "aig",
    timeout: float | None = ...,
    use_init_file: bool = ...,
    gia: bool = ...,
    verbose: bool = ...,
    binary: str | os.PathLike[str] | None = ...,
) -> Aig: ...


@overload
def run_script(
    ntk: NamedAig | NamedKlut,
    commands: str | Command | Sequence[str | Command],
    *,
    output_type: Literal["klut"],
    timeout: float | None = ...,
    use_init_file: bool = ...,
    gia: bool = ...,
    verbose: bool = ...,
    binary: str | os.PathLike[str] | None = ...,
) -> NamedKlut: ...


@overload
def run_script(
    ntk: Aig | Klut,
    commands: str | Command | Sequence[str | Command],
    *,
    output_type: Literal["klut"],
    timeout: float | None = ...,
    use_init_file: bool = ...,
    gia: bool = ...,
    verbose: bool = ...,
    binary: str | os.PathLike[str] | None = ...,
) -> Klut: ...


def run_script(
    ntk: Aig | Klut,
    commands: str | Command | Sequence[str | Command],
    *,
    output_type: Literal["aig", "klut"] = "aig",
    timeout: float | None = None,
    use_init_file: bool = False,
    gia: bool = False,
    verbose: bool = False,
    binary: str | os.PathLike[str] | None = None,
) -> Aig | Klut:
    """Runs a network through an external ABC process.

    AIG input is transferred as binary AIGER; k-LUT input as combinational BLIF.
    The result is an AIG by default, or a k-LUT network with ``output_type='klut'``.
    Named inputs yield named results with input/output names and order preserved.
    A ``SequentialAig`` can only produce AIG output and keeps its registers.
    Classic scripts requesting AIG output must leave a structurally hashed AIG.
    GIA's ``&write`` also accepts a mapped graph: its underlying AIG is returned,
    and its mapping metadata is not imported into the Python result.

    ABC keeps two independent network stores, and a command only ever sees the
    one it belongs to. By default the network is loaded with ``read_aiger`` into
    the classic store, where the commands without a ``&`` prefix operate
    (``balance``, ``rewrite``, ``refactor``, ``resub``, and hence every script in
    :data:`~aigverse.abc.SCRIPTS`). The ``&``-prefixed commands of ABC9 operate
    on a separate store, the GIA, which stays empty in that mode -- a script such
    as ``"&syn2"`` fails with *there is no AIG* unless it starts with ``&get``.
    Set ``gia=True`` to load AIG input into the GIA. LUT input keeps its mapping
    there, for which ABC supports LUTs of at most 12 inputs.

    ``commands`` must not contain the read and write steps; they are added
    automatically. Only commands the resolved ABC binary knows are valid --
    ``resyn2`` and friends are ``abc.rc`` aliases rather than builtins, so use
    the wrappers in this module or :data:`~aigverse.abc.SCRIPTS`.

    Args:
        ntk: The network to optimize.
        commands: A single ``;``-separated ABC command string, a
            :class:`Command`, or a sequence of individual commands.
        output_type: ``'aig'`` (default) or ``'klut'``. The script must produce
            a network that ABC can write in that representation.
        timeout: Seconds to wait for ABC to terminate, or ``None`` for no limit.
            Network serialization and result parsing are outside this limit.
        use_init_file: If ``False`` (default), ABC is invoked with ``-s`` so that
            no ``abc.rc`` is read and results do not depend on the local install.
            A resource file registered with :func:`~aigverse.abc.set_abc_rc` is
            loaded regardless, making its aliases available.
        gia: If ``True``, transfer through ABC9's GIA store instead of the classic
            one, so that ``&``-prefixed commands operate on the network.
        verbose: If ``True``, print everything ABC wrote. This is the captured
            output, not ABC's own ``-v`` reporting -- that differs per command and
            is left to the caller to add to ``commands``.
        binary: Overrides the resolved ABC executable for this call only.

    Returns:
        The requested representation, preserving whether the input was named.

    Raises:
        TypeError: If ``ntk`` is neither an ``Aig`` nor a ``Klut``.
        ValueError: If the selector is invalid, LUT output is requested for a
            sequential network, no command was given, the GIA store cannot
            represent a register's reset value, or a name in a transfer through
            BLIF is empty, contains whitespace, ``#``, or a backslash, has ABC's
            internal form ``new_n<number>`` or ``new_n<number>_<number>``, or labels
            two different signals.
        AbcNotFoundError: If no ABC executable could be located.
        AbcTimeoutError: If ABC did not terminate within ``timeout`` seconds.
        AbcExecutionError: If ABC reported an error or produced no usable output.
    """
    check_transfer(ntk, output_type, gia=gia)
    command = join_commands(commands)

    # Resolved once, up front: discovery walks PATH, and the error paths below need
    # the same executable that actually ran. Re-resolving afterwards would discard a
    # successful result whenever the binary disappeared while ABC was running.
    executable = resolve_binary(binary)

    from ..io import read_aiger_into_aig, read_aiger_into_sequential_aig, read_blif_into_klut, write_aiger, write_blif

    # SequentialAig must be tested before Aig: it is registered as a subclass on
    # the C++ side, so an `isinstance` check against Aig would accept it and pick
    # the combinational reader, which does not preserve registers.
    sequential = isinstance(ntk, SequentialAig)

    with tempfile.TemporaryDirectory(prefix="aigverse-abc-") as tmpdir:
        directory = Path(tmpdir)
        if isinstance(ntk, Klut):
            write_blif(ntk, directory / "in.blif")
            read_cmd = "read_blif in.blif" + ("; &get -m -n" if gia else "")
        else:
            write_aiger(ntk, directory / _INPUT_FILE)
            read_cmd = f"read_aiger {_INPUT_FILE}"
            if gia:
                # `&get` completes the names, but `read_aiger` rejects names that label two signals.
                read_cmd = f"{read_cmd}; &get -n" if _gia_read_drops_names(ntk) else f"&read {_INPUT_FILE}"
        if output_type == "klut":
            output_file = "out.blif"
            write_cmd = ("&put; " if gia else "") + f"write_blif {output_file}"
        else:
            output_file = _OUTPUT_FILE
            # Classic -s keeps symbols; GIA -n adds the required AIGER comment separator.
            write_cmd = f"{'&write -n' if gia else 'write_aiger -s'} {output_file}"

        # ABC tokenizes the command string itself, so a temporary directory
        # containing a space would break the file names. Running with cwd set to
        # the temporary directory keeps them bare and relative.
        script = f"{read_cmd}; {command}; {write_cmd}"
        output = run_commands(
            script,
            timeout=timeout,
            use_init_file=use_init_file,
            cwd=directory,
            binary=executable,
        )

        if verbose:
            print(output)  # ruff: ignore[print]

        result_path = directory / output_file
        if not result_path.is_file() or result_path.stat().st_size == 0:
            msg = "ABC produced no output network"
            raise AbcExecutionError(msg, binary=str(executable), command=script, output=output)

        if output_type == "klut":
            reader = read_blif_into_klut
        else:
            reader = read_aiger_into_sequential_aig if sequential else read_aiger_into_aig
        try:
            result = reader(result_path)
        except (RuntimeError, ValueError) as exc:
            msg = f"could not read the network ABC produced: {exc}"
            raise AbcExecutionError(msg, binary=str(executable), command=script, output=output) from exc

    if sequential or isinstance(ntk, (NamedAig, NamedKlut)):
        return result
    if isinstance(result, Klut):
        return Klut(result)
    return Aig(result)
