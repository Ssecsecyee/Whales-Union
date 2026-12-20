#include "whales_union/calculus_steps.hpp"
#include "whales_union/collect.hpp"
#include "whales_union/equation.hpp"
#include "whales_union/expand.hpp"
#include "whales_union/factor.hpp"
#include "whales_union/steps.hpp"

#include <algorithm>
#include <charconv>
#include <chrono>
#include <cstdint>
#include <exception>
#include <iomanip>
#include <iostream>
#include <locale>
#include <optional>
#include <string>
#include <string_view>
#include <system_error>
#include <vector>

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <psapi.h>
#elif defined(__linux__)
#include <sys/resource.h>
#endif

namespace {

enum class Operation { expand, collect, steps, factor, equation, derivative, integral, definite_integral };

struct BenchmarkCase {
    const char* name;
    Operation operation;
    std::string input;
    const char* size_metric;
    unsigned size;
    std::size_t iterations;
    const char* lower = "";
    const char* upper = "";
};

const BenchmarkCase cases[] = {
    {"expand_binomial", Operation::expand, "(x+1)^8", "expanded_terms", 9, 300},
    {"expand_trinomial", Operation::expand, "(x+y+z)^12", "expanded_terms", 91, 100},
    {"collect_multivariate", Operation::collect, "3*x*y+2*y*x+x^2*y-2*y*x^2+7-3", "expanded_terms", 3, 200},
    {"collect_rational", Operation::collect, "1/3*x*y+1/6*y*x+2/5*x-1/5*x+7-7", "expanded_terms", 2, 200},
    {"steps_difference_squares", Operation::steps, "(x+y)(x-y)", "expanded_terms", 2, 100},
    {"steps_binomial", Operation::steps, "(x+1)^5", "expanded_terms", 6, 30},
    {"factor_integer", Operation::factor, "x^2-5*x+6", "degree", 2, 200},
    {"factor_rational", Operation::factor, "1/2*x^2-3/2*x+1", "degree", 2, 200},
    {"equation_linear", Operation::equation, "2*x+3=7", "degree", 1, 200},
    {"equation_radical", Operation::equation, "2*x^2+2*x-1=0", "degree", 2, 200},
    // Calculus complexity is the count of input operator, function and leaf nodes.
    {"derivative_product", Operation::derivative, "x^2*sin(x)", "expression_nodes", 6, 100},
    {"derivative_chain", Operation::derivative, "sin(3*x+1)", "expression_nodes", 6, 100},
    {"derivative_quotient", Operation::derivative, "sin(x)/(x+1)", "expression_nodes", 6, 100},
    {"integral_polynomial", Operation::integral, "3*x^2-2*x+4", "expression_nodes", 11, 100},
    {"integral_substitution", Operation::integral, "2*x*cos(x^2)", "expression_nodes", 8, 50},
    {"integral_parts", Operation::integral, "x*exp(x)", "expression_nodes", 4, 50},
    {"integral_partial_fractions", Operation::integral, "1/(x^2-1)", "expression_nodes", 7, 30},
    {"derivative_arcsin", Operation::derivative, "asin(x/2)", "expression_nodes", 4, 100},
    {"derivative_arctan", Operation::derivative, "atan(3*x+1)", "expression_nodes", 6, 100},
    {"integral_arctan", Operation::integral, "1/(x^2+2*x+2)", "expression_nodes", 11, 50},
    {"integral_repeated_parts", Operation::integral, "x^2*exp(x)", "expression_nodes", 6, 30},
    {"integral_trig_power", Operation::integral, "sin(x)^3", "expression_nodes", 4, 50},
    {"definite_sine", Operation::definite_integral, "sin(x)", "integrand_nodes", 2, 50, "0", "pi"},
    {"definite_arctan", Operation::definite_integral, "1/(1+x^2)", "integrand_nodes", 7, 30, "-1", "1"},
};

const char* operation_name(Operation op)
{
    switch (op) {
    case Operation::expand: return "expand";
    case Operation::collect: return "collect";
    case Operation::steps: return "steps";
    case Operation::factor: return "factor";
    case Operation::equation: return "equation";
    case Operation::derivative: return "derivative";
    case Operation::integral: return "integral";
    case Operation::definite_integral: return "definite_integral";
    }
    return "unknown";
}

std::string displayed_input(const BenchmarkCase& entry)
{
    if (entry.operation == Operation::definite_integral) {
        return entry.input + " [" + entry.lower + ", " + entry.upper + "]";
    }
    return entry.input;
}

std::size_t input_bytes(const BenchmarkCase& entry)
{
    return entry.input.size() + std::string_view(entry.lower).size() +
           std::string_view(entry.upper).size();
}

template <class Result>
bool successful(const Result& result, std::string& error)
{
    if (result.ok && !result.expression.empty() && result.error.empty()) {
        return true;
    }
    error = result.error.empty() ? "missing successful expression" : result.error;
    return false;
}

bool run_case(const BenchmarkCase& entry, std::string& error)
{
    switch (entry.operation) {
    case Operation::expand:
        return successful(whales_union::expand_expression(entry.input), error);
    case Operation::collect:
        return successful(whales_union::collect_like_terms(entry.input), error);
    case Operation::steps:
        return successful(whales_union::expand_with_steps(entry.input), error);
    case Operation::factor:
        return successful(whales_union::factor_polynomial(entry.input), error);
    case Operation::derivative:
        return successful(whales_union::differentiate_with_steps(entry.input), error);
    case Operation::integral:
        return successful(whales_union::integrate_with_steps(entry.input), error);
    case Operation::definite_integral:
        return successful(whales_union::integrate_definite(entry.input, entry.lower, entry.upper), error);
    case Operation::equation: {
        const auto result = whales_union::solve_equation(entry.input);
        if (result.status == whales_union::EquationStatus::solved &&
            !result.roots.empty() && result.error.empty()) {
            return true;
        }
        error = result.error.empty() ? "missing successful roots" : result.error;
        return false;
    }
    }
    error = "unknown operation";
    return false;
}

std::optional<std::uint64_t> peak_rss_bytes()
{
#if defined(_WIN32)
    PROCESS_MEMORY_COUNTERS counters{};
    counters.cb = sizeof(counters);
    if (GetProcessMemoryInfo(GetCurrentProcess(), &counters, counters.cb)) {
        return static_cast<std::uint64_t>(counters.PeakWorkingSetSize);
    }
#elif defined(__linux__)
    rusage usage{};
    if (getrusage(RUSAGE_SELF, &usage) == 0 && usage.ru_maxrss >= 0) {
        // Linux reports the maximum resident set size in KiB.
        return static_cast<std::uint64_t>(usage.ru_maxrss) * 1024;
    }
#endif
    return std::nullopt;
}

const char* peak_rss_description()
{
#if defined(_WIN32)
    return "Windows GetProcessMemoryInfo PeakWorkingSetSize (bytes)";
#elif defined(__linux__)
    return "Linux getrusage(RUSAGE_SELF).ru_maxrss (KiB converted to bytes)";
#else
    return "Unsupported platform";
#endif
}

bool benchmark(const BenchmarkCase& entry, std::size_t iterations)
{
    // Verify normal execution before collecting measurements. No result
    // printing, reference-CAS comparison or file I/O is in the timed loop.
    std::string error;
    if (!run_case(entry, error)) {
        std::cerr << "Warm-up failed for " << entry.name << ": " << error << '\n';
        return false;
    }

    using Clock = std::chrono::steady_clock;
    std::vector<double> microseconds;
    microseconds.reserve(iterations);
    for (std::size_t i = 0; i < iterations; ++i) {
        const auto start = Clock::now();
        const bool ok = run_case(entry, error);
        const auto end = Clock::now();
        if (!ok) {
            std::cerr << "Iteration " << i + 1 << " failed for "
                      << entry.name << ": " << error << '\n';
            return false;
        }
        microseconds.push_back(std::chrono::duration<double, std::micro>(end - start).count());
    }

    std::sort(microseconds.begin(), microseconds.end());
    const auto middle = iterations / 2;
    const double median = iterations % 2 != 0
        ? microseconds[middle]
        : (microseconds[middle - 1] + microseconds[middle]) / 2.0;
    // Nearest-rank 95th percentile: ceil(0.95 * N), with zero-based indexing.
    const double p95 = microseconds[iterations - iterations / 20 - 1];
    const auto peak = peak_rss_bytes();
    if (!peak) {
        std::cerr << "Could not measure process peak RSS for " << entry.name << '\n';
        return false;
    }

    std::cout << entry.name << '\t' << operation_name(entry.operation) << '\t'
              << displayed_input(entry) << '\t' << input_bytes(entry) << '\t'
              << entry.size_metric << '\t' << entry.size << '\t'
              << iterations << '\t' << std::fixed << std::setprecision(3)
              << median << '\t' << p95 << '\t' << *peak << '\n';
    return true;
}

void usage()
{
    std::cout << "Usage: wu_benchmark [--case NAME] [--iterations N]\n"
              << "       wu_benchmark --list\n"
              << "Without --case, all cases run in one process. For isolated "
                 "process peak RSS, run each --case in a fresh process.\n";
}

const BenchmarkCase* find_case(std::string_view name)
{
    for (const auto& entry : cases) {
        if (name == entry.name) {
            return &entry;
        }
    }
    return nullptr;
}

int run(int argc, char** argv)
{
    const BenchmarkCase* selected = nullptr;
    std::optional<std::size_t> iterations;
    for (int i = 1; i < argc; ++i) {
        const std::string_view argument(argv[i]);
        if (argument == "--help") {
            usage();
            return 0;
        }
        if (argument == "--list" && argc == 2) {
            for (const auto& entry : cases) {
                std::cout << entry.name << '\t' << operation_name(entry.operation)
                          << '\t' << displayed_input(entry) << '\n';
            }
            return 0;
        }
        if (argument == "--case" && i + 1 < argc && selected == nullptr) {
            selected = find_case(argv[++i]);
            if (selected == nullptr) {
                std::cerr << "Unknown benchmark case: " << argv[i] << '\n';
                return 2;
            }
        } else if (argument == "--iterations" && i + 1 < argc && !iterations) {
            const std::string_view value(argv[++i]);
            std::size_t count = 0;
            const auto conversion = std::from_chars(value.data(), value.data() + value.size(), count);
            if (conversion.ec != std::errc{} || conversion.ptr != value.data() + value.size() ||
                count == 0 || count > 1000000) {
                std::cerr << "Iterations must be an integer from 1 to 1000000\n";
                return 2;
            }
            iterations = count;
        } else {
            std::cerr << "Invalid option: " << argument << '\n';
            usage();
            return 2;
        }
    }

    std::cout.imbue(std::locale::classic());
    std::cout << "# build_config=" << WU_BENCHMARK_BUILD_CONFIG << '\n'
              << "# timing=steady_clock API call, status check and result destruction; one unmeasured warm-up\n"
              << "# p95=nearest-rank; duration unit=microseconds\n"
              << "# process_peak_rss=" << peak_rss_description()
              << "; lifetime maximum including warm-up, engine and benchmark harness\n"
              << "# peak_scope=" << (selected ? "single-case process" : "cumulative across cases in process") << '\n'
              << "case\toperation\tinput\tinput_bytes\tsize_metric\tsize\titerations"
                 "\tmedian_us\tp95_us\tprocess_peak_rss_bytes\n";

    if (selected) {
        return benchmark(*selected, iterations.value_or(selected->iterations)) ? 0 : 1;
    }
    for (const auto& entry : cases) {
        if (!benchmark(entry, iterations.value_or(entry.iterations))) {
            return 1;
        }
    }
    return 0;
}

} // namespace

int main(int argc, char** argv)
{
    try {
        return run(argc, argv);
    } catch (const std::exception& error) {
        std::cerr << "Benchmark failed: " << error.what() << '\n';
        return 1;
    }
}
