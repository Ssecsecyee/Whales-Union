#include "calculus_test_helpers.hpp"

#include <exception>
#include <iostream>
#include <vector>

namespace {

using calculus_test::Condition;
using calculus_test::equivalent;

struct IntegralCase {
    const char* input;
    const char* expected;
    std::vector<Condition> conditions;
    const char* required_rule;
    const char* variable = "x";
    bool requires_log_abs = false;
    std::vector<Condition> allowed_domain_tautologies = {};
};

const IntegralCase cases[] = {
    {"0", "0", {}, "INT_CONSTANT"},
    {"5", "5*x", {}, "INT_CONSTANT"},
    {"pi+E", "(pi+E)*x", {}, "INT_CONSTANT"},
    {"x", "x^2/2", {}, "INT_POWER"},
    {"x^3", "x^4/4", {}, "INT_POWER"},
    {"3*x^2-2*x+4", "x^3-x^2+4*x", {}, "INT_SUM"},
    {"x^(-2)", "-1/x", {{"x", "!="}}, "INT_POWER"},
    {"x^(1/2)", "2*x^(3/2)/3", {{"x", ">"}}, "INT_POWER"},
    {"sqrt(x)", "2*x^(3/2)/3", {{"x", ">"}}, "INT_POWER"},
    {"1/x", "log(abs(x))", {{"x", "!="}}, "INT_RECIPROCAL", "x", true},
    {"x^(-1)", "log(abs(x))", {{"x", "!="}}, "INT_RECIPROCAL", "x", true},
    {"1/(2*x+3)", "log(abs(2*x+3))/2", {{"2*x+3", "!="}}, "INT_SUBSTITUTION", "x", true},
    {"sin(x)", "-cos(x)", {}, "INT_FUNCTION"},
    {"cos(x)", "sin(x)", {}, "INT_FUNCTION"},
    {"exp(x)", "exp(x)", {}, "INT_FUNCTION"},
    {"sin(2*x+1)", "-cos(2*x+1)/2", {}, "INT_SUBSTITUTION"},
    {"cos(3*x)", "sin(3*x)/3", {}, "INT_SUBSTITUTION"},
    {"exp(2*x+1)", "exp(2*x+1)/2", {}, "INT_SUBSTITUTION"},
    {"tan(2*x+1)", "-log(abs(cos(2*x+1)))/2", {{"cos(2*x+1)", "!="}}, "INT_SUBSTITUTION", "x", true},
    {"log(3*x+2)", "(3*x+2)*(log(3*x+2)-1)/3", {{"3*x+2", ">"}}, "INT_PARTS"},
    {"log(abs(2*x+1))", "(2*x+1)*(log(abs(2*x+1))-1)/2", {{"2*x+1", "!="}}, "INT_PARTS", "x", true},
    {"(2*x+1)^3", "(2*x+1)^4/8", {}, "INT_SUBSTITUTION"},
    {"2*x*cos(x^2)", "sin(x^2)", {}, "INT_SUBSTITUTION"},
    {"2*x*exp(x^2)", "exp(x^2)", {}, "INT_SUBSTITUTION"},
    {"x*(1+x^2)^2", "(1+x^2)^3/6", {}, "INT_SUBSTITUTION"},
    {"x*exp(x)", "(x-1)*exp(x)", {}, "INT_PARTS"},
    {"x*sin(x)", "sin(x)-x*cos(x)", {}, "INT_PARTS"},
    {"1/(x^2-1)", "(log(abs(x-1))-log(abs(x+1)))/2", {{"x^2-1", "!="}}, "INT_PARTIAL_FRACTIONS", "x", true},
    {"1/((x-1)*(x+1))", "(log(abs(x-1))-log(abs(x+1)))/2", {{"x^2-1", "!="}}, "INT_PARTIAL_FRACTIONS", "x", true},
    {"-x^2", "-x^3/3", {}, "INT_NEGATE"},
    {"2x", "x^2", {}, "INT_SCALAR"},
    {"t^2", "t^3/3", {}, "INT_POWER", "t"},
    {"1/(1+x^2)", "atan(x)", {}, "INT_ARCTAN", "x", false, {{"1+x^2", "!="}}},
    {"1/(x^2+1)", "atan(x)", {}, "INT_ARCTAN", "x", false, {{"1+x^2", "!="}}},
    {"1/(x^2+2*x+2)", "atan(x+1)", {}, "INT_ARCTAN", "x", false, {{"x^2+2*x+2", "!="}}},
    {"1/sqrt(1-x^2)", "asin(x)", {{"1-x^2", ">"}}, "INT_ARCSIN"},
    {"x^2*exp(x)", "(x^2-2*x+2)*exp(x)", {}, "INT_PARTS"},
    {"sin(x)^2", "x/2-sin(x)*cos(x)/2", {}, "INT_TRIG_POWER"},
    {"sin(x)^3", "-cos(x)+cos(x)^3/3", {}, "INT_TRIG_POWER"},
    {"cos(x)^2", "x/2+sin(x)*cos(x)/2", {}, "INT_TRIG_POWER"},
    {"cos(x)^3", "sin(x)-sin(x)^3/3", {}, "INT_TRIG_POWER"},
    {"sin(2*x+1)^2", "(2*x+1)/4-sin(2*x+1)*cos(2*x+1)/4", {}, "INT_TRIG_POWER"},
};

const calculus_test::InvalidCase unsupported_cases[] = {
    {"exp(x^2)"},
    {"sin(x^2)"},
    {"exp(x^3)"},
    {"sin(x^3)"},
    {"1/(x^3+1)"},
};

bool check_integral(const IntegralCase& test)
{
    try {
        const auto normalized = whales_union::normalize_calculus_expression(test.input, test.variable);
        const auto result = whales_union::integrate_with_steps(test.input, test.variable);
        if (!normalized.ok || normalized.expression.empty() || !normalized.error.empty() ||
            !result.ok || result.expression.empty() || !result.error.empty()) {
            std::cerr << "Integral failed for [" << test.input << "]\n"
                      << "  normalize: " << normalized.error << '\n'
                      << "  steps:     " << result.error << '\n';
            return false;
        }

        // Primitives can differ by a constant. Check both the independent
        // analytic answer and the actual answer by exact differentiation.
        if (!equivalent(normalized.expression, test.input, test.variable) ||
            !whales_union::verify_antiderivative(test.input, test.expected, test.variable) ||
            !whales_union::verify_antiderivative(test.input, result.expression, test.variable)) {
            std::cerr << "Wrong antiderivative for [" << test.input << "]\n"
                      << "  expected: " << test.expected << '\n'
                      << "  actual:   " << result.expression << '\n';
            return false;
        }
        if (!calculus_test::check_conditions(normalized.conditions, test.conditions, test.input, test.variable,
                                             test.allowed_domain_tautologies) ||
            !calculus_test::check_conditions(result.conditions, test.conditions, test.input, test.variable,
                                             test.allowed_domain_tautologies)) {
            return false;
        }
        if (test.requires_log_abs) {
            const auto compact = calculus_test::compact(result.expression);
            if (compact.find("log(abs(") == std::string::npos &&
                compact.find("ln(abs(") == std::string::npos) {
                std::cerr << "Missing real-domain log(abs(...)) for [" << test.input << "]\n";
                return false;
            }
            for (const auto& condition : result.conditions) {
                if (condition.find('>') != std::string::npos) {
                    std::cerr << "Improper positive-domain restriction for [" << test.input
                              << "]: " << condition << '\n';
                    return false;
                }
            }
        }

        bool full_integral_seen = false;
        for (const auto& step : result.steps) {
            if (step.rule_id.empty() || step.variable.empty() || step.input.empty() || step.result.empty() ||
                !whales_union::verify_antiderivative(step.input, step.result, step.variable)) {
                std::cerr << "Incorrect integration step [" << step.rule_id << "] for [" << test.input
                          << "]: " << step.input << " -> " << step.result << '\n';
                return false;
            }
            if (step.rule_id == test.required_rule && step.variable == test.variable &&
                equivalent(step.input, test.input, test.variable) &&
                whales_union::verify_antiderivative(test.input, step.result, test.variable)) {
                full_integral_seen = true;
            }
        }

        if (!full_integral_seen) {
            std::cerr << "No required rule verifies the full antiderivative for [" << test.input << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Integral exception for [" << test.input << "]: " << error.what() << '\n';
        return false;
    }
}

bool check_invalid(const calculus_test::InvalidCase& test, bool invalid_input)
{
    try {
        const auto normalized = whales_union::normalize_calculus_expression(test.input, test.variable);
        const auto result = whales_union::integrate_with_steps(test.input, test.variable);
        const bool expected_normalization = invalid_input
            ? calculus_test::clean_failure(normalized)
            : normalized.ok && !normalized.expression.empty() && normalized.error.empty();
        if (!expected_normalization || !calculus_test::clean_failure(result)) {
            std::cerr << "Expected complete integral rejection for [" << test.input << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped integration API for [" << test.input << "]: " << error.what() << '\n';
        return false;
    }
}

} // namespace

int main()
{
    int passed = 0;
    int failed = 0;
    for (const auto& test : cases) {
        if (check_integral(test)) {
            ++passed;
        } else {
            ++failed;
        }
    }
    for (const auto& test : calculus_test::invalid_math_cases) {
        if (check_invalid(test, true)) {
            ++passed;
        } else {
            ++failed;
        }
    }
    for (const auto& test : unsupported_cases) {
        if (check_invalid(test, false)) {
            ++passed;
        } else {
            ++failed;
        }
    }

    std::cout << passed << " passed, " << failed << " failed\n";
    return failed == 0 ? 0 : 1;
}
