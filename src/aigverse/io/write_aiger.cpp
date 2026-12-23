//
// Created by marcel on 03.09.25.
//

#include "aigverse/types.hpp"

#include <mockturtle/io/write_aiger.hpp>
#include <nanobind/nanobind.h>
#include <nanobind/stl/filesystem.h>  // NOLINT(misc-include-cleaner)

#include <filesystem>

namespace aigverse
{

namespace detail
{

template <typename Ntk>
void write_aiger(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    namespace nb = nanobind;  // NOLINT(misc-unused-alias-decls)

    m.def(
        "write_aiger", [](const Ntk& ntk, const std::filesystem::path& filename)
        { mockturtle::write_aiger(ntk, filename.string()); }, nb::arg("ntk"), nb::arg("filename"),
        R"pb(Writes a logic network to a binary AIGER file.

Binary AIGER numbers all inputs before all gates and leaves no gaps. If the
nodes of ``ntk`` are ordered differently, they are renumbered in the file.

Args:
    ntk: The network to serialize.
    filename: Destination path for the AIGER file.

Raises:
    ValueError: If a register lacks its input or output, or if an input or
        output name contains a line break or null byte.)pb",
        nb::call_guard<nb::gil_scoped_release>());
}

// Explicit instantiations
template void write_aiger<aigverse::sequential_aig>(nanobind::module_& m);
template void write_aiger<aigverse::named_aig>(nanobind::module_& m);
template void write_aiger<aigverse::aig>(nanobind::module_& m);

}  // namespace detail

void bind_write_aiger(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    // Registration order matters: nanobind resolves overloads in registration
    // order, and a NamedAig casts to `const aig&` through registered inheritance
    // already in the first pass. Registering the plain AIG first would therefore
    // swallow every NamedAig and silently drop its symbol table.
    detail::write_aiger<aigverse::sequential_aig>(m);
    detail::write_aiger<aigverse::named_aig>(m);
    detail::write_aiger<aigverse::aig>(m);
}

}  // namespace aigverse
