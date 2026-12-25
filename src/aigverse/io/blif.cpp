#include "aigverse/clone.hpp"
#include "aigverse/types.hpp"

#include <lorina/blif.hpp>
#include <lorina/common.hpp>
#include <lorina/diagnostics.hpp>
#include <mockturtle/io/blif_reader.hpp>
#include <mockturtle/io/write_blif.hpp>
#include <mockturtle/utils/name_utils.hpp>
#include <nanobind/nanobind.h>
#include <nanobind/stl/filesystem.h>  // NOLINT(misc-include-cleaner)

#include <filesystem>
#include <fstream>
#include <ios>
#include <sstream>
#include <stdexcept>
#include <type_traits>

namespace aigverse
{
namespace
{
namespace nb = nanobind;

named_klut read_blif_into_klut(const std::filesystem::path& filename)
{
    std::ifstream input(filename, std::ios::binary);
    if (!input)
    {
        throw std::runtime_error("Error opening BLIF file");
    }
    lorina::text_diagnostics  consumer{};
    lorina::diagnostic_engine diag{&consumer};
    named_klut                ntk{};
    {
        // The native reader creates the primary outputs when it is destroyed.
        const mockturtle::blif_reader<named_klut> reader(ntk);
        if (lorina::read_blif_model(input, reader, &diag) != lorina::return_code::success)
        {
            throw std::runtime_error("Error reading BLIF file");
        }
    }
    return ntk;
}

template <typename Ntk>
void bind_write_blif(nb::module_& m)
{
    // Builds a view on shared storage, so it retains the GIL.
    m.def(
        "write_blif",
        [](const Ntk& ntk, const std::filesystem::path& filename)
        {
            const auto isolated = isolate(ntk);
            // Buffered in memory because the writer rejects invalid names, which must not leave a file behind.
            std::ostringstream buffer;
            if constexpr (std::is_same_v<Ntk, named_klut>)
            {
                // Gate names are not part of the interface and would cost a buffer in front of the outputs.
                named_klut output(static_cast<const klut&>(isolated));
                mockturtle::restore_pio_names_by_order(isolated, output);
                mockturtle::write_blif(output, buffer);
            }
            else
            {
                mockturtle::write_blif(isolated, buffer);
            }
            std::ofstream stream(filename);
            if (!stream)
            {
                throw std::runtime_error("Error opening BLIF output file");
            }
            stream << buffer.str();
            stream.close();
            if (!stream)
            {
                throw std::runtime_error("Error writing BLIF file");
            }
        },
        nb::arg("ntk"), nb::arg("filename"),
        R"pb(Writes a combinational k-LUT network as BLIF.

Cover generation and output size can grow exponentially with LUT fanin count.

Args:
    ntk: Network to serialize. NamedKlut preserves PI/PO names and order; internal names are regenerated, and the
        model is always named ``top``.
    filename: Destination path.

Raises:
    ValueError: If interface names are invalid or assign one name to different drivers.
    RuntimeError: If the destination cannot be opened or written.)pb");
}
}  // namespace

void bind_blif(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    m.def("read_blif_into_klut", &read_blif_into_klut, nb::arg("filename"),
          R"pb(Reads the first flat combinational model of a BLIF file into a NamedKlut.

Nonempty covers expand to dense truth tables whose memory grows exponentially with fanin count.

Args:
    filename: Source path. Only .model, .inputs, .outputs, .names, and .end are supported.

Returns:
    The parsed network with primary-input and primary-output names and order preserved.

Raises:
    RuntimeError: If the file is malformed, has missing drivers, or uses unsupported directives such as hierarchy.
    ValueError: If the model has latches or a cover with more than 32 inputs.)pb",
          nb::call_guard<nb::gil_scoped_release>());
    // Named networks must precede the base overload or nanobind discards their interface names.
    bind_write_blif<named_klut>(m);
    bind_write_blif<klut>(m);
}
}  // namespace aigverse
