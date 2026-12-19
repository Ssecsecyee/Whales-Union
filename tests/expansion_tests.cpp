#include "whales_union/expand.hpp"

#include <symengine/basic.h>
#include <symengine/parser.h>

#include <exception>
#include <iostream>
#include <string>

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

    // Representative specification cases and operator precedence.
    {"-3*(2*x-5)", "-6*x+15"},
    {"(x+y)(x-y)", "x^2-y^2"},
    {"(x/2+1/3)*(x-1/2)", "x^2/2+x/12-1/6"},
    {"3*x^2+2x-5*x^2+7*x-4", "-2*x^2+9*x-4"},
    {"(x+2)^2-(x^2+4*x+4)", "0"},
    {"-x^2", "-1*x^2"},
    {"(-x)^2", "x^2"},
    {"8/4/2", "1"},
    {"2^3^2", "512"},
    {"-x^2+(-x)^2+8/4/2", "1"},
    {"1/2x", "x/2"},
    {"x/(1+2)", "x/3"},
    {"x(y+1)", "x*y+x"},
    {"(x+1)y", "x*y+y"},
    {"(xy+1)^2", "xy^2+2*xy+1"},
    {"alpha*(x+1)", "alpha*x+alpha"},
};

struct ErrorCase {
    const char* input;
    const char* error_kind;
    const char* diagnostic_fragment;
};

const ErrorCase invalid_cases[] = {
    {"", "syntax error", "Expression is empty"},
    {" ", "syntax error", "Expression is empty"},
    {"x+", "syntax error", "syntax error"},
    {"(x+1", "syntax error", "syntax error"},
    {"x+1)", "syntax error", "syntax error"},
    {"2*(x+", "syntax error", "syntax error"},
    {"1/0", "division by zero", "Division by zero"},
    {"x/0", "division by zero", "Division by zero"},
    {"1/(2-2)", "division by zero", "Division by zero"},

    // Reject unsupported domains before CAS simplification loses information.
    {"1/x", "unsupported variable denominator", "Variable denominators"},
    {"x/x", "unsupported variable denominator", "Variable denominators"},
    {"(x^2-1)/(x-1)", "unsupported variable denominator", "Variable denominators"},
    {"x^-1", "unsupported exponent", "nonnegative integer"},
    {"x^(1/2)", "unsupported exponent", "nonnegative integer"},
    {"x^y", "unsupported exponent", "Variable exponents"},
    {"0^0", "unsupported zero to the zero power", "Zero to the power of zero"},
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
        // The printed expression must itself be valid expansion input.
        const auto roundtrip = whales_union::expand_expression(result.expression);
        if (!roundtrip.ok || roundtrip.expression.empty() || !roundtrip.error.empty()) {
            std::cerr << "Round-trip failed for [" << test.input << "]\n"
                      << "  input: " << result.expression << '\n'
                      << "  error: " << roundtrip.error << '\n';
            return false;
        }

        const auto roundtrip_actual = SymEngine::parse(roundtrip.expression);
        if (!SymEngine::eq(*roundtrip_actual, *expected)) {
            std::cerr << "Wrong round-trip expansion for [" << test.input << "]\n"
                      << "  expected: " << test.expected << '\n'
                      << "  actual:   " << roundtrip.expression << '\n';
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Exception for [" << test.input
                  << "]: " << error.what() << '\n';
        return false;
    }
}

bool check_error(const ErrorCase& test)
{
    try {
        const auto result = whales_union::expand_expression(test.input);
        if (result.ok || !result.expression.empty() || result.error.empty()) {
            std::cerr << "Expected " << test.error_kind << " for [" << test.input
                      << "], got expression [" << result.expression
                      << "] and error [" << result.error << "]\n";
            return false;
        }

        // The current API exposes diagnostic text rather than an error code.
        // Match diagnostic fragments from the core or parser, pending error codes.
        if (result.error.find(test.diagnostic_fragment) == std::string::npos) {
            std::cerr << "Wrong diagnostic for [" << test.input << "]\n"
                      << "  expected: " << test.error_kind << '\n'
                      << "  actual:   " << result.error << '\n';
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped the expansion API for [" << test.input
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
    for (const auto& test : invalid_cases) {
        if (check_error(test)) {
            ++passed;
        } else {
            ++failed;
        }
    }

    std::cout << passed << " passed, " << failed << " failed\n";
    return failed == 0 ? 0 : 1;
}
