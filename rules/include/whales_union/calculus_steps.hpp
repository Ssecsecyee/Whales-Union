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

} // namespace whales_union
