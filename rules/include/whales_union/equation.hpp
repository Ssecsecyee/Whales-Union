#pragma once

#include <whales_union/collect.hpp>

namespace whales_union {

enum class EquationStatus { solved, no_real_roots, all_real_numbers, error };

struct EquationResult {
    EquationStatus status;
    std::vector<std::string> roots;
    std::string error;
    std::vector<SolutionStep> steps;
};

// Solves a single equality over the reals using the D1 grammar on each side.
// Only the specified variable may appear, and the difference must have degree
// at most two. Finite roots are exact, distinct and ordered from least to
// greatest. Errors return no roots or partial steps.
EquationResult solve_equation(const std::string& input, const std::string& variable = "x");

} // namespace whales_union
