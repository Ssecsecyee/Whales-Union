#pragma once

#include <string>
#include <vector>

namespace whales_union {

struct CalculusStep {
    std::string rule_id;
    std::string input;
    std::string result;
    std::string variable;
};

struct CalculusStepsResult {
    bool ok;
    std::string expression;
    std::string error;
    std::vector<std::string> conditions;
    std::vector<CalculusStep> steps;
};

// Each step differentiates or integrates the displayed local subexpression.
// Errors have an empty expression, conditions and steps. The integral result
// is one verified primitive, without an arbitrary integration constant.
CalculusStepsResult differentiate_with_steps(const std::string& input, const std::string& variable = "x");
CalculusStepsResult integrate_with_steps(const std::string& input, const std::string& variable = "x");

struct DefiniteIntegralResult {
    bool ok;
    std::string expression;
    std::string error;
    std::string primitive;
    std::string lower_value;
    std::string upper_value;
    std::vector<CalculusStep> steps;
};

// Uses a verified primitive on a closed, finite real interval. The original
// integrand and primitive must both be certified continuous on that interval.
DefiniteIntegralResult integrate_definite(const std::string& input, const std::string& lower,
                                          const std::string& upper, const std::string& variable = "x");

} // namespace whales_union
