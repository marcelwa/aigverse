#include "aigverse/clone.hpp"
#include "aigverse/types.hpp"

#include <fmt/format.h>
#include <lorina/blif.hpp>
#include <lorina/common.hpp>
#include <lorina/diagnostics.hpp>
#include <mockturtle/io/blif_reader.hpp>
#include <mockturtle/io/write_blif.hpp>
#include <nanobind/nanobind.h>
#include <nanobind/stl/filesystem.h>  // NOLINT(misc-include-cleaner)

#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <ios>
#include <stdexcept>
#include <string>
#include <unordered_map>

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

bool valid_name(const std::string& name)
{
    return !name.empty() && std::none_of(name.begin(), name.end(),
                                         [](const char c)
                                         {
                                             const auto byte = static_cast<unsigned char>(c);
                                             return byte <= 0x20 || byte == 0x7f || c == '#' || c == '\\';
                                         });
}

/**
 * Keeps the interface names and names every other node apart from them: the native writer assumes that names are
 * distinct and would silently connect equal ones.
 */
named_klut with_blif_names(const named_klut& ntk)
{
    named_klut                                result(static_cast<const klut&>(ntk));
    std::unordered_map<std::string, uint64_t> drivers{{"new_n0", 0}, {"new_n1", 1}};

    const auto define = [&drivers](const std::string& name, const uint64_t driver)
    {
        if (!valid_name(name))
        {
            throw nb::value_error("Invalid BLIF interface name");
        }
        if (drivers.emplace(name, driver).first->second != driver)
        {
            throw nb::value_error(fmt::format("BLIF interface name '{}' has conflicting drivers", name).c_str());
        }
        return name;
    };
    const auto generate = [&drivers](std::string name)
    {
        while (drivers.count(name) != 0)
        {
            name += '_';
        }
        return name;
    };

    ntk.foreach_pi(
        [&](const auto n)
        {
            if (ntk.has_name(n))
            {
                result.set_name(n, define(ntk.get_name(n), n));
            }
        });
    ntk.foreach_po(
        [&](const auto f, const auto index)
        {
            if (ntk.has_output_name(index))
            {
                result.set_output_name(index, define(ntk.get_output_name(index), f));
            }
        });
    ntk.foreach_pi(
        [&](const auto n)
        {
            if (!ntk.has_name(n))
            {
                result.set_name(n, generate(fmt::format("pi{}", n)));
            }
        });
    ntk.foreach_po(
        [&](const auto, const auto index)
        {
            if (!ntk.has_output_name(index))
            {
                result.set_output_name(index, generate(fmt::format("po{}", index)));
            }
        });
    // A gate that carries the name of an output it drives needs no buffer in front of that output.
    ntk.foreach_po(
        [&](const auto f, const auto index)
        {
            if (!ntk.is_constant(f) && !result.has_name(f))
            {
                result.set_name(f, result.get_output_name(index));
            }
        });
    ntk.foreach_gate(
        [&](const auto n)
        {
            if (!result.has_name(n))
            {
                result.set_name(n, generate(fmt::format("new_n{}", n)));
            }
        });
    return result;
}

template <typename Ntk>
void bind_write_blif(nb::module_& m)
{
    // Builds a view on shared storage, so it retains the GIL.
    m.def(
        "write_blif",
        [](const Ntk& ntk, const std::filesystem::path& filename)
        {
            const auto    output = with_blif_names(named_klut(isolate(ntk)));
            std::ofstream stream(filename);
            if (!stream)
            {
                throw std::runtime_error("Error opening BLIF output file");
            }
            mockturtle::write_blif(output, stream);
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
