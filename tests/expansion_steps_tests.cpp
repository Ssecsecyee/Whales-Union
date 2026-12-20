#include "whales_union/expand.hpp"
#include "whales_union/steps.hpp"

#include <symengine/basic.h>
#include <symengine/parser.h>

#include <cctype>
#include <exception>
#include <iostream>
#include <string>

namespace {

enum RuleFlag : unsigned {
    normalize_monomials = 1 << 0,
    expand_exponent = 1 << 1,
    distribute = 1 << 2,
    collect_like_terms = 1 << 3,
    add_polynomial_terms = 1 << 4,
};

constexpr unsigned collect_and_add = collect_like_terms | add_polynomial_terms;
constexpr unsigned all_expansion_rules = expand_exponent | distribute | collect_and_add;

struct RuleId {
    const char* name;
    RuleFlag flag;
};

const RuleId rules[] = {
    {"NORMALIZE_MONOMIALS", normalize_monomials},
    {"EXPAND_EXPONENT", expand_exponent},
    {"DISTRIBUTE", distribute},
    {"COLLECT_LIKE_TERMS", collect_like_terms},
    {"ADD_POLYNOMIAL_TERMS", add_polynomial_terms},
};

struct StepCase {
    const char* input;
    const char* expected;
    unsigned required;
    unsigned forbidden = 0;
};

const StepCase step_cases[] = {
    {"2(x+1)", "2*x+2", distribute},
    {"(x+y)(x-y)", "x^2-y^2", distribute | collect_and_add},
    {"(x+1)^2", "x^2+2*x+1", expand_exponent | distribute | collect_and_add},
    {"(x-2)^3", "x^3-6*x^2+12*x-8", expand_exponent | distribute | collect_and_add},
    {"(x+1)(x+2)", "x^2+3*x+2", distribute | collect_and_add},
    {"-(x+y)", "-x-y", distribute},
    {"(x+y)/2", "x/2+y/2", distribute},
    {"(x/2+1/3)*(x-1/2)", "x^2/2+x/12-1/6", distribute | collect_and_add},
    {"2*(x+(y+1)*(x-1))", "2*x*y+4*x-2*y-2", distribute | collect_and_add},
    {"(x+1)^(1+2)", "x^3+3*x^2+3*x+1", expand_exponent | distribute | collect_and_add},
    {"(x+1)^0", "1", expand_exponent, distribute | collect_and_add},
    {"(x+1)^1", "x+1", expand_exponent, distribute | collect_and_add},

    // An already expanded polynomial must not acquire artificial expansion steps.
    {"x^2+y^2", "x^2+y^2", 0, all_expansion_rules},
    {"2^3^2", "512", 0, distribute | collect_and_add},
    {"-x^2", "-x^2", 0, all_expansion_rules},
    {"(-x)^2", "x^2", 0, distribute | collect_and_add},

    // Implicit multiplication and reuse of like-term rules.
    {"(x+1)y", "x*y+y", distribute},
    {"x(y+1)", "x*y+x", distribute},
    {"3(x+1)+2(x+1)", "5*x+5", distribute | collect_and_add},
    {"2*x+3*x", "5*x", collect_and_add, expand_exponent | distribute},
    {"1/2x", "x/2", 0, all_expansion_rules},
};

const char* invalid_cases[] = {
    "x/x",
    "(x^2-1)/(x-1)",
    "1/0",
    "1/(2-2)",
    "x^-1",
    "x^(1/2)",
    "x^y",
    "0^0",
    "2*(x+",
    "",
    "2*(x+1)+x/x",
    "2*(x+1)+1/0",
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

unsigned rule_flag(const std::string& name)
{
    for (const auto& rule : rules) {
        if (rule.name == name) {
            return rule.flag;
        }
    }
    return 0;
}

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

    if (!SymEngine::eq(*SymEngine::parse(expanded.expression), expected)) {
        std::cerr << "Incorrect " << context << " for [" << input << "]\n"
                  << "  expected:   " << expected.__str__() << '\n'
                  << "  expression: " << expression << '\n'
                  << "  expanded:   " << expanded.expression << '\n';
        return false;
    }
    return true;
}

bool check_expansion_steps(const StepCase& test)
{
    try {
        const auto result = whales_union::expand_with_steps(test.input);
        if (!result.ok || result.expression.empty() || !result.error.empty()) {
            std::cerr << "Expansion with steps failed for [" << test.input
                      << "]: " << result.error << '\n';
            return false;
        }

        const auto expected = SymEngine::parse(test.expected);
        if (!check_equivalence(test.input, *expected, test.input, "original input") ||
            !check_equivalence(result.expression, *expected, test.input, "final result")) {
            return false;
        }

        // A final answer must already be expanded. Parsing alone does not
        // distribute products of sums or expand polynomial powers.
        if (!SymEngine::eq(*SymEngine::parse(result.expression), *expected)) {
            std::cerr << "Final result is not expanded for [" << test.input
                      << "]: " << result.expression << '\n';
            return false;
        }

        unsigned observed = 0;
        std::string previous_after = compact(test.input);
        for (const auto& step : result.steps) {
            const auto flag = rule_flag(step.rule_id);
            if (flag == 0) {
                std::cerr << "Unknown rule [" << step.rule_id << "] for ["
                          << test.input << "]\n";
                return false;
            }
            observed |= flag;

            const auto before = compact(step.before);
            const auto after = compact(step.after);
            if (before.empty() || after.empty() || before == after) {
                std::cerr << "Empty or unchanged step [" << step.rule_id << "] for ["
                          << test.input << "]\n";
                return false;
            }
            if (previous_after != before) {
                std::cerr << "Discontinuous step [" << step.rule_id << "] for ["
                          << test.input << "]\n"
                          << "  previous expression: " << previous_after << '\n'
                          << "  current before: " << before << '\n';
                return false;
            }

            if (!check_equivalence(step.before, *expected, test.input, step.rule_id + " before") ||
                !check_equivalence(step.after, *expected, test.input, step.rule_id + " after")) {
                return false;
            }
            previous_after = after;
        }

        if (!result.steps.empty() && previous_after != compact(result.expression)) {
            std::cerr << "Last step does not reach the result for [" << test.input << "]\n"
                      << "  last after: " << previous_after << '\n'
                      << "  result:     " << result.expression << '\n';
            return false;
        }

        for (const auto& rule : rules) {
            if ((test.required & rule.flag) != 0 && (observed & rule.flag) == 0) {
                std::cerr << "Missing rule [" << rule.name << "] for [" << test.input << "]\n";
                return false;
            }
            if ((test.forbidden & rule.flag) != 0 && (observed & rule.flag) != 0) {
                std::cerr << "Unnecessary rule [" << rule.name << "] for [" << test.input << "]\n";
                return false;
            }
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
        const auto result = whales_union::expand_with_steps(input);
        if (result.ok || !result.expression.empty() || result.error.empty() || !result.steps.empty()) {
            std::cerr << "Expected rejection without partial steps for [" << input << "]\n"
                      << "  expression: " << result.expression << '\n'
                      << "  error:      " << result.error << '\n'
                      << "  steps:      " << result.steps.size() << '\n';
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped the expansion steps API for [" << input << "]: "
                  << error.what() << '\n';
        return false;
    }
}

} // namespace

int main()
{
    int passed = 0;
    int failed = 0;
    for (const auto& test : step_cases) {
        if (check_expansion_steps(test)) {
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
