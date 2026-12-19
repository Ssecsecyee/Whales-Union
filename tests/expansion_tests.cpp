#include "whales_union/expand.hpp"

#include <symengine/basic.h>
#include <symengine/parser.h>

#include <exception>
#include <iostream>

namespace {

struct ExpansionCase {
    const char* input;
    const char* expected;
};

const ExpansionCase expansion_cases[] = {
    // Integer coefficients and cancellation.
    {"(x+1)^2", "x^2+2*x+1"},
    {"(x-2)^3", "x^3-6*x^2+12*x-8"},
    {"(2*x+3)*(x-4)", "2*x^2-5*x-12"},
    {"(x+1)*(x-1)-(x^2-1)", "0"},
    {"(x+1)^0", "1"},
    {"(x+1)^1", "x+1"},

    // Exact rational coefficients.
    {"(x/2+1/3)^2", "x^2/4+x/3+1/9"},
    {"(x-3/2)*(x+3/2)", "x^2-9/4"},
    {"1/3+1/6", "1/2"},
    {"(2/3)*(3*x+6)", "2*x+4"},

    // Multivariate expressions and implicit multiplication.
    {"(x+y)^2", "x^2+2*x*y+y^2"},
    {"(x+y)*(x-y)", "x^2-y^2"},
    {"(x+2*y)*(y+z)", "x*y+x*z+2*y^2+2*y*z"},
    {"2x+3x", "5*x"},
    {"2(x+1)", "2*x+2"},
    {"(x+1)(x-1)", "x^2-1"},
};

const char* invalid_cases[] = {
    "",
    "x+",
    "(x+1",
    "x+1)",
    "1/0",
    "x/0",
    "1/(2-2)",
};

bool check_expansion(const ExpansionCase& test)
{
    try {
        const auto result = whales_union::expand_expression(test.input);
        if (!result.ok || result.expression.empty() || !result.error.empty()) {
            std::cerr << "Expansion failed for [" << test.input
                      << "]: " << result.error << '\n';
            return false;
        }

        // Parse the manually derived answer and compare canonical structures.
        // Do not expand either expression here: an unexpanded result must fail
        // even if it is mathematically equivalent to the expected polynomial.
        const auto actual = SymEngine::parse(result.expression);
        const auto expected = SymEngine::parse(test.expected);
        if (!SymEngine::eq(*actual, *expected)) {
            std::cerr << "Wrong expansion for [" << test.input << "]\n"
                      << "  expected: " << test.expected << '\n'
                      << "  actual:   " << result.expression << '\n';
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Exception for [" << test.input
                  << "]: " << error.what() << '\n';
        return false;
    }
}

bool check_error(const char* input)
{
    try {
        const auto result = whales_union::expand_expression(input);
        if (result.ok || result.error.empty()) {
            std::cerr << "Expected a reported error for [" << input
                      << "], got expression [" << result.expression
                      << "] and error [" << result.error << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped the expansion API for [" << input
                  << "]: " << error.what() << '\n';
        return false;
    }
}

} // namespace

int main()
{
    int passed = 0;
    int failed = 0;

    for (const auto& test : expansion_cases) {
        if (check_expansion(test)) {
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
