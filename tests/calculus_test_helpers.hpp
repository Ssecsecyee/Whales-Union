#pragma once

#include "whales_union/calculus.hpp"
#include "whales_union/calculus_steps.hpp"

#include <cctype>
#include <iostream>
#include <string>
#include <vector>

namespace calculus_test {

struct Condition {
    const char* expression;
    const char* relation;
};

struct InvalidCase {
    const char* input;
    const char* variable = "x";
};

inline std::string compact(const std::string& expression)
{
    std::string result;
    for (unsigned char ch : expression) {
        if (!std::isspace(ch)) {
            result += static_cast<char>(ch);
        }
    }
    return result;
}

inline bool equivalent(const std::string& left, const std::string& right,
                       const std::string& variable)
{
    return whales_union::equivalent_calculus_expressions(left, right, variable);
}

inline bool has_condition(const std::vector<std::string>& actual,
                          const Condition& expected, const std::string& variable)
{
    const std::string relation = expected.relation;
    for (const auto& condition : actual) {
        const auto text = compact(condition);
        const auto position = text.find(relation);
        if (position == std::string::npos) {
            continue;
        }
        const auto left = text.substr(0, position);
        const auto right = text.substr(position + relation.size());
        if (equivalent(left, expected.expression, variable) && equivalent(right, "0", variable)) {
            return true;
        }
    }
    return false;
}

inline bool check_conditions(const std::vector<std::string>& actual,
                             const std::vector<Condition>& expected,
                             const char* input, const char* variable)
{
    if (expected.empty() && !actual.empty()) {
        std::cerr << "Unexpected domain restrictions for [" << input << "]\n";
        return false;
    }
    for (const auto& condition : expected) {
        if (!has_condition(actual, condition, variable)) {
            std::cerr << "Missing condition for [" << input << "]: "
                      << condition.expression << condition.relation << "0\n";
            for (const auto& reported : actual) {
                std::cerr << "  actual: " << reported << '\n';
            }
            return false;
        }
    }
    return true;
}

inline bool clean_failure(const whales_union::CalculusStepsResult& result)
{
    return !result.ok && result.expression.empty() && !result.error.empty() &&
           result.steps.empty() && result.conditions.empty();
}

inline bool clean_failure(const whales_union::CalculusExpressionResult& result)
{
    return !result.ok && result.expression.empty() && !result.error.empty() &&
           result.conditions.empty();
}

inline const InvalidCase invalid_math_cases[] = {
    {""}, {"x+"}, {"(x+1"}, {"sin x"}, {"sin()"}, {"sin"},
    {"x^x"}, {"x^(-x)"}, {"x*y"}, {"x+y-y"}, {"x/0"}, {"1/(2-2)"},
    {"log(0)"}, {"log(-1)"}, {"sqrt(-1)"}, {"(-1)^(1/2)"},
    {"tan(pi/2)"}, {"log(abs(0))"}, {"2.5*x"}, {"abs(x)"},
    {"x=1"}, {"x^"}, {"x", "2x"},
};

} // namespace calculus_test
