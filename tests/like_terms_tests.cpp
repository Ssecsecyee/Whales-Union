#include "whales_union/collect.hpp"
#include "whales_union/expand.hpp"

#include <symengine/basic.h>
#include <symengine/parser.h>

#include <exception>
#include <iostream>
#include <string>

namespace {

struct CollectCase {
    const char* input;
    const char* expected;
    bool requires_grouping;
};

const CollectCase collect_cases[] = {
    {"3*x*y+2*y*x", "5*x*y", true},
    {"x*y-y*x", "0", true},
    {"x^2+x*(-y)+y*x-y^2", "x^2-y^2", true},
    {"2*x^2*y+3*y*x^2-5*x*y^2", "5*x^2*y-5*x*y^2", true},
    {"1/3*x*y+1/6*y*x", "x*y/2", true},
    {"2+3-7", "-2", true},
    {"2*x^2*y-5*x*y^2+7", "2*x^2*y-5*x*y^2+7", false},
    {"  -(2*x*y) + (-3*y*x) - (-x*y)  ", "-4*x*y", true},
    {"x*y+xy+2*xy", "x*y+3*xy", true},
};

const char* invalid_cases[] = {
    "x/x",
    "1/0",
    "x^(-1)",
    "x+",
    "(x+y)(x-y)",
    "(x+y)^2",
};

bool check_equivalence(const std::string& expression,
                       const SymEngine::Basic& expected,
                       const char* input,
                       const std::string& context)
{
    const auto expanded = whales_union::expand_expression(expression);
    if (!expanded.ok || expanded.expression.empty() || !expanded.error.empty()) {
        std::cerr << "Invalid " << context << " for [" << input << "]\n"
                  << "  expression: " << expression << '\n'
                  << "  error:      " << expanded.error << '\n';
        return false;
    }

    const auto actual = SymEngine::parse(expanded.expression);
    if (!SymEngine::eq(*actual, expected)) {
        std::cerr << "Incorrect " << context << " for [" << input << "]\n"
                  << "  expected:   " << expected.__str__() << '\n'
                  << "  expression: " << expression << '\n'
                  << "  expanded:   " << expanded.expression << '\n';
        return false;
    }
    return true;
}

bool check_collect(const CollectCase& test)
{
    try {
        const auto result = whales_union::collect_like_terms(test.input);
        if (!result.ok || result.expression.empty() || !result.error.empty()) {
            std::cerr << "Collection failed for [" << test.input
                      << "]: " << result.error << '\n';
            return false;
        }

        // The answer is manually derived. D1 independently expands the input,
        // final answer and both sides of every step before structural comparison.
        const auto expected = SymEngine::parse(test.expected);
        if (!check_equivalence(test.input, *expected, test.input, "original input") ||
            !check_equivalence(result.expression, *expected, test.input, "final result")) {
            return false;
        }

        bool has_grouping = false;
        for (const auto& step : result.steps) {
            if (step.rule_id != "NORMALIZE_MONOMIALS" &&
                step.rule_id != "COLLECT_LIKE_TERMS" &&
                step.rule_id != "ADD_POLYNOMIAL_TERMS") {
                std::cerr << "Unexpected rule [" << step.rule_id << "] for ["
                          << test.input << "]\n";
                return false;
            }
            if (step.rule_id == "COLLECT_LIKE_TERMS") {
                has_grouping = true;
            }

            if (!check_equivalence(step.before, *expected, test.input, step.rule_id + " before") ||
                !check_equivalence(step.after, *expected, test.input, step.rule_id + " after")) {
                return false;
            }
        }

        if (test.requires_grouping && !has_grouping) {
            std::cerr << "Missing COLLECT_LIKE_TERMS step for [" << test.input << "]\n";
            return false;
        }

        return true;
    } catch (const std::exception& error) {
        std::cerr << "Exception for [" << test.input << "]: " << error.what() << '\n';
        return false;
    }
}

bool check_error(const char* input)
{
    try {
        const auto result = whales_union::collect_like_terms(input);
        if (result.ok || !result.expression.empty() || result.error.empty() || !result.steps.empty()) {
            std::cerr << "Expected rejection for [" << input << "]\n"
                      << "  expression: " << result.expression << '\n'
                      << "  error:      " << result.error << '\n'
                      << "  steps:      " << result.steps.size() << '\n';
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped the collection API for [" << input << "]: "
                  << error.what() << '\n';
        return false;
    }
}

} // namespace

int main()
{
    int passed = 0;
    int failed = 0;
    for (const auto& test : collect_cases) {
        if (check_collect(test)) {
            ++passed;
        } else {
            ++failed;
        }
    }
    for (const auto* input : invalid_cases) {
        if (check_error(input)) {
            ++passed;
        } else {
            ++failed;
        }
    }

    std::cout << passed << " passed, " << failed << " failed\n";
    return failed == 0 ? 0 : 1;
}
