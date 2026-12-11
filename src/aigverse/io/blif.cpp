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
#include <optional>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

#include <pyerrors.h>

namespace aigverse
{
namespace
{
namespace nb = nanobind;

bool valid_name(const std::string& name)
{
    return !name.empty() && std::none_of(name.begin(), name.end(),
                                         [](const char c)
                                         {
                                             const auto byte = static_cast<unsigned char>(c);
                                             return byte <= 0x20 || byte == 0x7f || c == '#' || c == '\\';
                                         });
}

void check_name_encoding(const std::unordered_set<std::string>& names)
{
    if (names.empty())
    {
        return;
    }
    const nb::gil_scoped_acquire acquire;
    for (const auto& name : names)
    {
        try
        {
            static_cast<void>(nb::str(name.data(), name.size()));
        }
        catch (const nb::python_error& error)
        {
            if (!error.matches(PyExc_UnicodeDecodeError))
            {
                throw;
            }
            throw std::runtime_error("Invalid UTF-8 in BLIF name");
        }
    }
}

// Adds what the native reader leaves open: no latches, at most klut::max_fanin_size fanins, valid UTF-8 names.
struct checked_blif_reader final : mockturtle::blif_reader<named_klut>
{
    using base = mockturtle::blif_reader<named_klut>;
    using base::base;

    void on_model(const std::string& name) const override
    {
        model = true;
        check(name);
        base::on_model(name);
    }

    void on_input(const std::string& name) const override
    {
        check(name);
        base::on_input(name);
    }

    void on_output(const std::string& name) const override
    {
        check(name);
        base::on_output(name);
    }

    void on_latch(const std::string&, const std::string&, const std::optional<latch_type>&,
                  const std::optional<std::string>&, const std::optional<latch_init_value>&) const override
    {
        throw std::runtime_error(
            "Unsupported BLIF directive: .latch; only flat combinational .names models are supported");
    }

    void on_gate(const std::vector<std::string>& inputs, const std::string& output,
                 const output_cover_t& cover) const override
    {
        if (inputs.size() > klut::max_fanin_size)
        {
            throw std::runtime_error("BLIF .names supports at most 32 fanins");
        }
        check(output);
        base::on_gate(inputs, output, cover);
    }

    void on_end() const override
    {
        ended = true;
    }

    void check(const std::string& name) const
    {
        if (!valid_name(name))
        {
            throw std::runtime_error("Invalid BLIF name");
        }
        if (std::any_of(name.begin(), name.end(), [](const char c) { return static_cast<unsigned char>(c) >= 0x80; }))
        {
            unicode_names.insert(name);
        }
    }

    mutable bool                            model = false;
    mutable bool                            ended = false;
    mutable std::unordered_set<std::string> unicode_names;
};

struct blif_diagnostic final : lorina::diagnostic_consumer
{
    void handle_diagnostic(lorina::diagnostic_level, const std::string& message) const override
    {
        if (first.empty())
        {
            first = message;
        }
    }

    mutable std::string first;
};

named_klut read_blif_into_klut(const std::filesystem::path& filename)
{
    std::ifstream input(filename, std::ios::binary);
    if (!input)
    {
        throw std::runtime_error("Error opening BLIF file");
    }
    blif_diagnostic                 consumer;
    lorina::diagnostic_engine       diag{&consumer};
    named_klut                      ntk;
    std::unordered_set<std::string> unicode_names;
    {
        // The native reader creates the primary outputs when it is destroyed.
        const checked_blif_reader reader(ntk);
        if (lorina::read_blif_model(input, reader, &diag) != lorina::return_code::success)
        {
            const nb::gil_scoped_acquire acquire;
            const nb::bytes              raw(consumer.first.data(), consumer.first.size());
            const nb::str                message(raw.attr("decode")("utf-8", "backslashreplace"));
            throw std::runtime_error(fmt::format("Error reading BLIF file: {}", message.c_str()));
        }
        if (!reader.model)
        {
            throw std::runtime_error("BLIF must start with .model");
        }
        std::string rest;
        for (std::string line; std::getline(input, line);)
        {
            rest += line.substr(0, line.find('#'));
        }
        if (!reader.ended || rest.find_first_not_of(" \t\r\f\v") != std::string::npos)
        {
            throw std::runtime_error("BLIF must contain a single model ending at .end");
        }
        unicode_names = std::move(reader.unicode_names);
    }
    check_name_encoding(unicode_names);
    return ntk;
}

template <typename Ntk>
auto blif_output(const Ntk& ntk)
{
    // topo_view writes shared traversal state, so free-threaded writers need private node storage.
#ifdef NB_FREE_THREADED
    const auto network = static_cast<const klut&>(ntk).clone();
#else
    const auto& network = static_cast<const klut&>(ntk);
#endif
    if constexpr (std::is_same_v<Ntk, named_klut>)
    {
        named_klut                                output(network);
        std::unordered_map<std::string, uint64_t> drivers{{"new_n0", 0}, {"new_n1", 1}};
        const auto                                define = [&](const std::string& name, const uint64_t signal)
        {
            if (!valid_name(name))
            {
                throw nb::value_error("Invalid BLIF interface name");
            }
            const auto [it, inserted] = drivers.emplace(name, signal);
            if (!inserted && it->second != signal)
            {
                const auto message = fmt::format("BLIF interface name '{}' has conflicting drivers", name);
                throw nb::value_error(message.c_str());
            }
        };
        ntk.foreach_pi(
            [&](const auto n)
            {
                if (ntk.has_name(n))
                {
                    const auto name = ntk.get_name(n);
                    define(name, n);
                    output.set_name(n, name);
                }
            });
        ntk.foreach_po(
            [&](const auto f, const auto index)
            {
                if (ntk.has_output_name(index))
                {
                    const auto name = ntk.get_output_name(index);
                    define(name, f);
                    output.set_output_name(index, name);
                }
            });
        // Native default names are distinct. Only override names that collide with an explicit name.
        const auto avoid_collision = [&](std::string name, const auto& set_name)
        {
            if (drivers.count(name) != 0)
            {
                name += '_';
                while (drivers.count(name) != 0)
                {
                    name += '_';
                }
                set_name(name);
            }
        };
        ntk.foreach_pi(
            [&](const auto n)
            {
                if (!output.has_name(n))
                {
                    avoid_collision(fmt::format("pi{}", n), [&](const auto& name) { output.set_name(n, name); });
                }
            });
        ntk.foreach_po(
            [&](const auto, const auto index)
            {
                if (!output.has_output_name(index))
                {
                    avoid_collision(fmt::format("po{}", index),
                                    [&](const auto& name) { output.set_output_name(index, name); });
                }
            });
        ntk.foreach_gate(
            [&](const auto n)
            { avoid_collision(fmt::format("new_n{}", n), [&](const auto& name) { output.set_name(n, name); }); });
        return output;
    }
    else
    {
        return network;
    }
}

template <typename Ntk>
void write_blif(const Ntk& ntk, const std::filesystem::path& filename)
{
    const auto    output = blif_output(ntk);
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
}

template <typename Ntk>
void bind_write_blif(nb::module_& m)
{
    // Normal builds retain the GIL to protect topo_view's shared traversal flags.
    m.def("write_blif", &write_blif<Ntk>, nb::arg("ntk"), nb::arg("filename"),
          R"pb(Writes a combinational k-LUT network as BLIF.

Cover generation and output size can grow exponentially with LUT fanin count.

Args:
    ntk: Network to serialize. NamedKlut preserves PI/PO names and order; internal names are regenerated.
    filename: Destination path.

Raises:
    ValueError: If interface names are invalid or assign one name to different drivers.
    RuntimeError: If the destination cannot be opened or written.)pb");
}
}  // namespace

void bind_blif(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    m.def("read_blif_into_klut", &read_blif_into_klut, nb::arg("filename"),
          R"pb(Reads a flat combinational BLIF model into a NamedKlut.

Nonempty covers expand to dense truth tables whose memory grows exponentially with fanin count.

Args:
    filename: Source path. Only .model, .inputs, .outputs, .names, and .end are supported.

Returns:
    The parsed network with primary-input and primary-output names and order preserved.

Raises:
    RuntimeError: If the file is malformed, has missing drivers, or uses unsupported
        directives such as latches or hierarchy.)pb",
          nb::call_guard<nb::gil_scoped_release>());
    // Named networks must precede the base overload or nanobind discards their interface names.
    bind_write_blif<named_klut>(m);
    bind_write_blif<klut>(m);
}
}  // namespace aigverse
