#include "calculus_test_helpers.hpp"

#include <exception>
#include <iostream>
#include <vector>

namespace {

using calculus_test::Condition;
using calculus_test::equivalent;

struct DerivativeCase {
    const char* input;
    const char* expected;
    std::vector<Condition> conditions;
    const char* required_rule;
    const char* variable = "x";
    std::vector<Condition> allowed_result_tautologies = {};
};

const DerivativeCase cases[] = {
    {"7", "0", {}, "DIFF_CONSTANT"},
    {"pi+E", "0", {}, "DIFF_CONSTANT"},
    {"x", "1", {}, "DIFF_VARIABLE"},
    {"3*x^4-2*x+5", "12*x^3-2", {}, "DIFF_SUM"},
    {"x^(-2)", "-2/x^3", {{"x", "!="}}, "DIFF_POWER"},
    {"x^(1/2)", "1/(2*sqrt(x))", {{"x", ">"}}, "DIFF_POWER"},
    {"x^(3/2)", "3*sqrt(x)/2", {{"x", ">"}}, "DIFF_POWER"},
    {"sqrt(2*x+1)", "1/sqrt(2*x+1)", {{"2*x+1", ">"}}, "DIFF_CHAIN"},
    {"x^2*sin(x)", "2*x*sin(x)+x^2*cos(x)", {}, "DIFF_PRODUCT"},
    {"sin(x)/(x+1)", "((x+1)*cos(x)-sin(x))/(x+1)^2", {{"x+1", "!="}}, "DIFF_QUOTIENT"},
    {"1/x", "-1/x^2", {{"x", "!="}}, "DIFF_QUOTIENT"},
    {"sin(3*x+1)", "3*cos(3*x+1)", {}, "DIFF_CHAIN"},
    {"cos(x^2)", "-2*x*sin(x^2)", {}, "DIFF_CHAIN"},
    {"tan(2*x)", "2*(1+tan(2*x)^2)", {{"cos(2*x)", "!="}}, "DIFF_CHAIN"},
    {"exp(2*x-1)", "2*exp(2*x-1)", {}, "DIFF_CHAIN"},
    {"ln(3*x+2)", "3/(3*x+2)", {{"3*x+2", ">"}}, "DIFF_CHAIN"},
    {"log(abs(x+1))", "1/(x+1)", {{"x+1", "!="}}, "DIFF_CHAIN"},
    {"2x*sin(x)", "2*sin(x)+2*x*cos(x)", {}, "DIFF_PRODUCT"},
    {"1/2x", "1/2", {}, "DIFF_SCALAR"},
    {"-x^2", "-2*x", {}, "DIFF_NEGATE"},
    {"(-x)^2", "2*x", {}, "DIFF_POWER"},
    {"2^3^2", "0", {}, "DIFF_CONSTANT"},
    {"t^3+sin(t)", "3*t^2+cos(t)", {}, "DIFF_SUM", "t"},
    {"asin(x)", "1/sqrt(1-x^2)", {{"1-x^2", ">"}}, "DIFF_CHAIN"},
    {"acos(x)", "-1/sqrt(1-x^2)", {{"1-x^2", ">"}}, "DIFF_CHAIN"},
    {"atan(x)", "1/(1+x^2)", {}, "DIFF_CHAIN", "x", {{"1+x^2", "!="}}},
    {"asin(x/2)", "1/(2*sqrt(1-x^2/4))", {{"1-x^2/4", ">"}}, "DIFF_CHAIN"},
    {"acos(2*x-1)", "-2/sqrt(1-(2*x-1)^2)", {{"1-(2*x-1)^2", ">"}}, "DIFF_CHAIN"},
    {"atan(3*x+1)", "3/(1+(3*x+1)^2)", {}, "DIFF_CHAIN", "x", {{"1+(3*x+1)^2", "!="}}},
    {"asin(1)", "0", {}, "DIFF_CONSTANT"},
    {"acos(-1)", "0", {}, "DIFF_CONSTANT"},
    {"arcsin(x)", "1/sqrt(1-x^2)", {{"1-x^2", ">"}}, "DIFF_CHAIN"},
    {"arccos(x/2)", "-1/(2*sqrt(1-x^2/4))", {{"1-x^2/4", ">"}}, "DIFF_CHAIN"},
    {"arctan(2*x)", "2/(1+4*x^2)", {}, "DIFF_CHAIN", "x", {{"1+4*x^2", "!="}}},
};

bool check_derivative(const DerivativeCase& test)
{
    try {
        const auto normalized = whales_union::normalize_calculus_expression(test.input, test.variable);
        const auto direct = whales_union::differentiate_expression(test.input, test.variable);
        const auto result = whales_union::differentiate_with_steps(test.input, test.variable);
        if (!normalized.ok || normalized.expression.empty() || !normalized.error.empty() ||
            !direct.ok || direct.expression.empty() || !direct.error.empty() ||
            !result.ok || result.expression.empty() || !result.error.empty()) {
            std::cerr << "Derivative failed for [" << test.input << "]\n"
                      << "  normalize: " << normalized.error << '\n'
                      << "  direct:    " << direct.error << '\n'
                      << "  steps:     " << result.error << '\n';
            return false;
        }

        if (!equivalent(normalized.expression, test.input, test.variable) ||
            !equivalent(direct.expression, test.expected, test.variable) ||
            !equivalent(result.expression, test.expected, test.variable)) {
            std::cerr << "Wrong derivative for [" << test.input << "]\n"
                      << "  expected: " << test.expected << '\n'
                      << "  direct:   " << direct.expression << '\n'
                      << "  steps:    " << result.expression << '\n';
            return false;
        }
        if (!calculus_test::check_conditions(normalized.conditions, test.conditions, test.input, test.variable) ||
            !calculus_test::check_conditions(direct.conditions, test.conditions, test.input, test.variable) ||
            !calculus_test::check_conditions(result.conditions, test.conditions, test.input, test.variable,
                                             test.allowed_result_tautologies)) {
            return false;
        }

        bool full_derivative_seen = false;
        for (const auto& step : result.steps) {
            if (step.rule_id.empty() || step.variable.empty() || step.input.empty() || step.result.empty()) {
                std::cerr << "Incomplete derivative step for [" << test.input << "]\n";
                return false;
            }

            const auto verified = whales_union::differentiate_expression(step.input, step.variable);
            if (!verified.ok || verified.expression.empty() || !verified.error.empty() ||
                !equivalent(step.result, verified.expression, step.variable)) {
                std::cerr << "Incorrect derivative step [" << step.rule_id << "] for [" << test.input
                          << "]: " << step.input << " -> " << step.result << '\n';
                return false;
            }

            if (step.rule_id == test.required_rule && step.variable == test.variable &&
                equivalent(step.input, test.input, test.variable) &&
                equivalent(step.result, test.expected, test.variable)) {
                full_derivative_seen = true;
            }
        }

        if (!full_derivative_seen) {
            std::cerr << "No required rule verifies the full derivative for [" << test.input << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Derivative exception for [" << test.input << "]: " << error.what() << '\n';
        return false;
    }
}

bool check_invalid(const calculus_test::InvalidCase& test)
{
    try {
        if (!calculus_test::clean_failure(whales_union::normalize_calculus_expression(test.input, test.variable)) ||
            !calculus_test::clean_failure(whales_union::differentiate_expression(test.input, test.variable)) ||
            !calculus_test::clean_failure(whales_union::differentiate_with_steps(test.input, test.variable))) {
            std::cerr << "Expected complete derivative rejection for [" << test.input << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped derivative API for [" << test.input << "]: " << error.what() << '\n';
        return false;
    }
}

} // namespace

int main()
{
    int passed = 0;
    int failed = 0;
    for (const auto& test : cases) {
        if (check_derivative(test)) {
            ++passed;
        } else {
            ++failed;
        }
    }
    for (const auto& test : calculus_test::invalid_math_cases) {
        if (check_invalid(test)) {
            ++passed;
        } else {
            ++failed;
        }
    }

    std::cout << passed << " passed, " << failed << " failed\n";
    return failed == 0 ? 0 : 1;
}
