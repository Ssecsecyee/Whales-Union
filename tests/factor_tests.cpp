#include "whales_union/expand.hpp"
#include "whales_union/factor.hpp"

#include <symengine/add.h>
#include <symengine/integer.h>
#include <symengine/mul.h>
#include <symengine/number.h>
#include <symengine/parser.h>
#include <symengine/pow.h>
#include <symengine/symbol.h>

#include <cctype>
#include <exception>
#include <iostream>
#include <string>

namespace {

enum class Shape { any, common_factor, linear_factors };

struct FactorCase {
    const char* input;
    const char* expected;
    Shape shape = Shape::any;
    const char* required_rule = nullptr;
    const char* variable = "x";
};

const FactorCase factor_cases[] = {
    {"0", "0"},
    {"-7/3", "-7/3"},
    {"x", "x"},
    {"2*x+4", "2*(x+2)", Shape::common_factor, "FACTOR_COMMON"},
    {"x^2-1", "(x-1)*(x+1)", Shape::linear_factors, "FACTOR_QUADRATIC"},
    {"x^2+2*x+1", "(x+1)^2", Shape::linear_factors, "FACTOR_QUADRATIC"},
    {"x^2-5*x+6", "(x-2)*(x-3)", Shape::linear_factors, "FACTOR_QUADRATIC"},
    {"2*x^2-3*x+1", "(2*x-1)*(x-1)", Shape::linear_factors, "FACTOR_QUADRATIC"},
    {"3*x^2+6*x", "3*x*(x+2)", Shape::linear_factors, "FACTOR_COMMON"},
    {"x^2-2", "x^2-2"},
    {"x^2+1", "x^2+1"},
    {"2*x^2+2", "2*(x^2+1)", Shape::common_factor, "FACTOR_COMMON"},
    {"(x-3)*(x+2)", "(x-3)*(x+2)", Shape::linear_factors},
    {"1/2*x^2-3/2*x+1", "(x-1)*(x-2)/2", Shape::linear_factors, "FACTOR_QUADRATIC"},
    {"-2*x^2+8", "-2*(x-2)*(x+2)", Shape::linear_factors, "FACTOR_QUADRATIC"},
    {"t^2-9", "(t-3)*(t+3)", Shape::linear_factors, "FACTOR_QUADRATIC", "t"},
    {"x^2", "x^2", Shape::linear_factors},
    {"x^3-x^3+x^2-1", "(x-1)*(x+1)", Shape::linear_factors, "FACTOR_QUADRATIC"},
};

struct ErrorCase {
    const char* input;
    const char* variable = "x";
};

const ErrorCase invalid_cases[] = {
    {"x^3+1"}, {"x*y+1"}, {"y+1"}, {"x^2+y^2"},
    {"x/x"}, {"1/0"}, {"x^-1"}, {"x^y"}, {"x^(1/2)"}, {"0^0"},
    {""}, {"x+"}, {"(x+1"}, {"x=1"},
    {"x^2-1", "2x"}, {"x^2-1", "y"}, {"x^2+y-y"},
};

std::string compact(const std::string& expression)
{
    std::string result;
    for (unsigned char ch : expression) {
        if (!std::isspace(ch)) {
            result += static_cast<char>(ch);
        }
    }
    return result;
}

// A linear factor is a sum of constants and scalar multiples of the variable.
// Accept equivalent distributions of nonzero rational scalar factors.
bool linear_term(const SymEngine::Basic& expression)
{
    if (SymEngine::is_a_Number(expression) || SymEngine::is_a<SymEngine::Symbol>(expression)) {
        return true;
    }
    if (!SymEngine::is_a<SymEngine::Mul>(expression)) {
        return false;
    }

    int variables = 0;
    for (const auto& arg : expression.get_args()) {
        if (SymEngine::is_a<SymEngine::Symbol>(*arg)) {
            ++variables;
        } else if (!SymEngine::is_a_Number(*arg)) {
            return false;
        }
    }
    return variables == 1;
}

bool linear_factor(const SymEngine::Basic& expression)
{
    if (SymEngine::is_a<SymEngine::Symbol>(expression)) {
        return true;
    }
    if (!SymEngine::is_a<SymEngine::Add>(expression)) {
        return false;
    }
    for (const auto& term : expression.get_args()) {
        if (!linear_term(*term)) {
            return false;
        }
    }
    return true;
}

// Count visible degree-one factors, including a repeated factor printed as
// a square. A non-linear additive factor cannot masquerade as a factorization.
int linear_factor_count(const SymEngine::Basic& expression)
{
    if (SymEngine::is_a_Number(expression)) {
        return 0;
    }
    if (linear_factor(expression)) {
        return 1;
    }
    if (SymEngine::is_a<SymEngine::Pow>(expression)) {
        const auto& power = static_cast<const SymEngine::Pow&>(expression);
        return SymEngine::eq(*power.get_exp(), *SymEngine::integer(2)) &&
                       linear_factor(*power.get_base()) ? 2 : -1;
    }
    if (SymEngine::is_a<SymEngine::Mul>(expression)) {
        int count = 0;
        for (const auto& arg : expression.get_args()) {
            const int factors = linear_factor_count(*arg);
            if (factors < 0) {
                return -1;
            }
            count += factors;
        }
        return count;
    }
    return -1;
}

bool matches_shape(const SymEngine::Basic& expression, Shape shape)
{
    if (shape == Shape::linear_factors) {
        return linear_factor_count(expression) == 2;
    }
    if (shape == Shape::common_factor) {
        if (!SymEngine::is_a<SymEngine::Mul>(expression)) {
            return false;
        }
        for (const auto& factor : expression.get_args()) {
            if (SymEngine::is_a<SymEngine::Add>(*factor)) {
                return true;
            }
        }
        return false;
    }
    return true;
}

bool equivalent(const std::string& expression, const SymEngine::Basic& expected)
{
    const auto expanded = whales_union::expand_expression(expression);
    return expanded.ok && !expanded.expression.empty() && expanded.error.empty() &&
           SymEngine::eq(*SymEngine::parse(expanded.expression), expected);
}

bool check_factor(const FactorCase& test)
{
    try {
        const auto result = whales_union::factor_polynomial(test.input, test.variable);
        if (!result.ok || result.expression.empty() || !result.error.empty()) {
            std::cerr << "Factorization failed for [" << test.input << "]: " << result.error << '\n';
            return false;
        }

        const auto expected = SymEngine::expand(SymEngine::parse(test.expected));
        if (!equivalent(test.input, *expected) || !equivalent(result.expression, *expected)) {
            std::cerr << "Wrong factorization round-trip for [" << test.input
                      << "]: " << result.expression << '\n';
            return false;
        }
        if (!matches_shape(*SymEngine::parse(result.expression), test.shape)) {
            std::cerr << "Missing actual factors for [" << test.input
                      << "]: " << result.expression << '\n';
            return false;
        }
        bool required_rule_seen = test.required_rule == nullptr;
        std::string previous = compact(test.input);
        for (const auto& step : result.steps) {
            if (test.required_rule != nullptr && step.rule_id == test.required_rule) {
                required_rule_seen = true;
            }
            const auto before = compact(step.before);
            const auto after = compact(step.after);
            if ((step.rule_id != "NORMALIZE_POLYNOMIAL" && step.rule_id != "FACTOR_COMMON" &&
                 step.rule_id != "FACTOR_QUADRATIC") ||
                before != previous || after.empty() || before == after ||
                !equivalent(step.before, *expected) || !equivalent(step.after, *expected)) {
                std::cerr << "Invalid factorization step [" << step.rule_id << "] for [" << test.input
                          << "]: " << step.before << " -> " << step.after << '\n';
                return false;
            }
            previous = after;
        }
        if (!required_rule_seen) {
            std::cerr << "Missing rule [" << test.required_rule << "] for [" << test.input << "]\n";
            return false;
        }
        if (!result.steps.empty() && previous != compact(result.expression)) {
            std::cerr << "Factorization trace does not reach result for [" << test.input << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Exception for [" << test.input << "]: " << error.what() << '\n';
        return false;
    }
}

bool check_error(const ErrorCase& test)
{
    try {
        const auto result = whales_union::factor_polynomial(test.input, test.variable);
        if (result.ok || result.error.empty() || !result.expression.empty() || !result.steps.empty()) {
            std::cerr << "Expected rejection without partial steps for [" << test.input << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped factorization API: " << error.what() << '\n';
        return false;
    }
}

} // namespace

int main()
{
    int passed = 0;
    int failed = 0;
    for (const auto& test : factor_cases) {
        if (check_factor(test)) {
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
