#include "calculus_test_helpers.hpp"

#include <exception>
#include <iostream>
#include <string>

namespace {

using calculus_test::equivalent;

struct DefiniteCase {
    const char* input;
    const char* lower;
    const char* upper;
    const char* expected;
    const char* variable = "x";
};

const DefiniteCase cases[] = {
    {"x^2", "0", "1", "1/3"},
    {"sin(x)", "0", "pi", "2"},
    {"cos(x)", "0", "pi/2", "1"},
    {"1/x", "1", "2", "log(2)"},
    {"1/x", "-2", "-1", "-log(2)"},
    {"1/(1+x^2)", "-1", "1", "pi/2"},
    {"x^2", "1", "0", "-1/3"},
    {"sin(x)", "pi/4", "pi/4", "0"},
    {"1/x", "2", "2", "0"},
    {"x^2", "-2", "2", "16/3"},
    {"exp(x)", "0", "1", "E-1"},
    {"2", "-3", "4", "14"},
    {"t^2", "1", "2", "7/3", "t"},
    {"x/x", "1", "2", "1"},
};

struct ErrorCase {
    const char* input;
    const char* lower;
    const char* upper;
    const char* variable = "x";
    bool interval_must_fail = true;
};

const ErrorCase invalid_cases[] = {
    {"1/x", "-1", "1"},
    {"x/x", "-1", "1"},
    {"1/(x-1)^2", "0", "2"},
    {"tan(x)", "0", "pi"},
    {"log(x)", "-2", "-1"},
    {"1/x", "0", "1"},
    {"1/x", "1", "0"},
    {"1/x", "0", "0"},
    {"1/sqrt(x)", "0", "1"},
    {"1/(1-x^2)", "0", "1"},
    {"log(x)", "0", "1"},
    {"x^2", "x", "1"},
    {"x^2", "0", "y"},
    {"x^2", "", "1"},
    {"x^2", "0", "1/0"},
    {"x^2", "(", "1"},
    {"x^2", "0", "sqrt(-1)"},
    {"x+y-y", "0", "1"},
    {"x^2", "0", "1", "2x"},
    {"exp(x^2)", "0", "1", "x", false},
    {"sin(x^2)", "0", "1", "x", false},
};

bool check_definite(const DefiniteCase& test)
{
    try {
        const auto interval = whales_union::validate_calculus_interval(
            test.input, test.lower, test.upper, test.variable);
        const auto result = whales_union::integrate_definite(
            test.input, test.lower, test.upper, test.variable);
        if (!interval.ok || !interval.error.empty() ||
            !result.ok || !result.error.empty() || result.expression.empty() ||
            result.primitive.empty() || result.lower_value.empty() || result.upper_value.empty()) {
            std::cerr << "Definite integral failed for [" << test.input << "] on ["
                      << test.lower << ", " << test.upper << "]\n"
                      << "  interval: " << interval.error << '\n'
                      << "  integral: " << result.error << '\n';
            return false;
        }
        if (!equivalent(interval.lower, test.lower, test.variable) ||
            !equivalent(interval.upper, test.upper, test.variable)) {
            std::cerr << "Interval bounds lost their original orientation\n";
            return false;
        }

        if (!equivalent(result.expression, test.expected, test.variable) ||
            !whales_union::verify_antiderivative(test.input, result.primitive, test.variable)) {
            std::cerr << "Wrong definite value or primitive for [" << test.input << "] on ["
                      << test.lower << ", " << test.upper << "]\n"
                      << "  expected: " << test.expected << '\n'
                      << "  actual:   " << result.expression << '\n'
                      << "  primitive: " << result.primitive << '\n';
            return false;
        }

        // Independently evaluate the returned primitive at the original
        // endpoints, then check the reported endpoint difference exactly.
        const auto lower = whales_union::evaluate_calculus_expression_at(
            result.primitive, test.lower, test.variable);
        const auto upper = whales_union::evaluate_calculus_expression_at(
            result.primitive, test.upper, test.variable);
        const auto difference = "(" + result.upper_value + ")-(" + result.lower_value + ")";
        if (!lower.ok || !upper.ok || !lower.error.empty() || !upper.error.empty() ||
            !lower.conditions.empty() || !upper.conditions.empty() ||
            !equivalent(lower.expression, result.lower_value, test.variable) ||
            !equivalent(upper.expression, result.upper_value, test.variable) ||
            !equivalent(difference, result.expression, test.variable)) {
            std::cerr << "Incorrect or reversed endpoint arithmetic for [" << test.input << "] on ["
                      << test.lower << ", " << test.upper << "]\n";
            return false;
        }

        if (result.steps.empty() || result.steps.back().rule_id != "INT_EVALUATE_BOUNDS") {
            std::cerr << "Missing endpoint evaluation step for [" << test.input << "]\n";
            return false;
        }
        bool primitive_step_seen = false;
        for (std::size_t i = 0; i < result.steps.size(); ++i) {
            const auto& step = result.steps[i];
            if (step.rule_id.empty() || step.input.empty() || step.result.empty() || step.variable.empty()) {
                std::cerr << "Incomplete definite integral step for [" << test.input << "]\n";
                return false;
            }
            if (i + 1 == result.steps.size()) {
                if (step.variable != test.variable ||
                    !equivalent(step.input, difference, test.variable) ||
                    !equivalent(step.result, result.expression, test.variable)) {
                    std::cerr << "Incorrect endpoint evaluation step for [" << test.input << "]\n";
                    return false;
                }
            } else {
                if (!whales_union::verify_antiderivative(step.input, step.result, step.variable)) {
                    std::cerr << "Incorrect primitive step [" << step.rule_id << "]\n";
                    return false;
                }
                if (step.variable == test.variable &&
                    equivalent(step.input, test.input, test.variable) &&
                    equivalent(step.result, result.primitive, test.variable)) {
                    primitive_step_seen = true;
                }
            }
        }
        if (!primitive_step_seen) {
            std::cerr << "Missing full primitive step for [" << test.input << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Definite integral exception for [" << test.input << "]: " << error.what() << '\n';
        return false;
    }
}

bool check_error(const ErrorCase& test)
{
    try {
        const auto interval = whales_union::validate_calculus_interval(
            test.input, test.lower, test.upper, test.variable);
        const auto result = whales_union::integrate_definite(
            test.input, test.lower, test.upper, test.variable);
        const bool interval_failed = !interval.ok && !interval.error.empty();
        if ((test.interval_must_fail ? !interval_failed : !interval.ok) ||
            result.ok || result.error.empty() || !result.expression.empty() ||
            !result.primitive.empty() || !result.lower_value.empty() ||
            !result.upper_value.empty() || !result.steps.empty()) {
            std::cerr << "Expected complete definite integral rejection for [" << test.input
                      << "] on [" << test.lower << ", " << test.upper << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped definite integral API: " << error.what() << '\n';
        return false;
    }
}

} // namespace

int main()
{
    int passed = 0;
    int failed = 0;
    for (const auto& test : cases) {
        if (check_definite(test)) {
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
