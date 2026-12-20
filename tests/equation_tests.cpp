#include "whales_union/equation.hpp"
#include "whales_union/expand.hpp"

#include <symengine/add.h>
#include <symengine/integer.h>
#include <symengine/number.h>
#include <symengine/parser.h>
#include <symengine/rational.h>
#include <symengine/simplify.h>
#include <symengine/symbol.h>

#include <cctype>
#include <exception>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

using Status = whales_union::EquationStatus;
using Expression = SymEngine::RCP<const SymEngine::Basic>;

struct EquationCase {
    const char* input;
    Status status;
    std::vector<std::string> roots;
    const char* required_rule;
    const char* variable = "x";
};

const EquationCase equation_cases[] = {
    {"2*x+3=7", Status::solved, {"2"}, "SOLVE_LINEAR"},
    {"x/3=1/2", Status::solved, {"3/2"}, "SOLVE_LINEAR"},
    {"2*x+1=x-3", Status::solved, {"-4"}, "SOLVE_LINEAR"},
    {"-2*x=3", Status::solved, {"-3/2"}, "SOLVE_LINEAR"},
    {"x^2-5*x+6=0", Status::solved, {"2", "3"}, "QUADRATIC_FORMULA"},
    {"x^2=4", Status::solved, {"-2", "2"}, "QUADRATIC_FORMULA"},
    {"(x-3)^2=0", Status::solved, {"3"}, "QUADRATIC_FORMULA"},
    {"2*x^2-3*x+1=0", Status::solved, {"1/2", "1"}, "QUADRATIC_FORMULA"},
    {"(x+1)*(x-1)=3", Status::solved, {"-2", "2"}, "QUADRATIC_FORMULA"},
    {"x^2=2", Status::solved, {"-sqrt(2)", "sqrt(2)"}, "QUADRATIC_FORMULA"},
    {"2*x^2+2*x-1=0", Status::solved, {"(-1-sqrt(3))/2", "(-1+sqrt(3))/2"}, "QUADRATIC_FORMULA"},
    {"-x^2+4*x-1=0", Status::solved, {"2-sqrt(3)", "2+sqrt(3)"}, "QUADRATIC_FORMULA"},
    {"x^2+1=0", Status::no_real_roots, {}, "QUADRATIC_FORMULA"},
    {"2=3", Status::no_real_roots, {}, "CLASSIFY_CONSTANT"},
    {"x+1=x+1", Status::all_real_numbers, {}, "CLASSIFY_CONSTANT"},
    {"(x+1)^2=x^2+2*x+1", Status::all_real_numbers, {}, "CLASSIFY_CONSTANT"},
    {"0=0", Status::all_real_numbers, {}, "CLASSIFY_CONSTANT"},
    {"t^2=9", Status::solved, {"-3", "3"}, "QUADRATIC_FORMULA", "t"},
    {"1/2*x^2=2", Status::solved, {"-2", "2"}, "QUADRATIC_FORMULA"},
    {"x^2=0", Status::solved, {"0"}, "QUADRATIC_FORMULA"},
    {"x^3+x=x^3+2", Status::solved, {"2"}, "SOLVE_LINEAR"},
    {"x^4+x^2=x^4+4", Status::solved, {"-2", "2"}, "QUADRATIC_FORMULA"},
};

struct ErrorCase {
    const char* input;
    const char* variable = "x";
};

const ErrorCase invalid_cases[] = {
    {"x+1"}, {"x=1=2"}, {""}, {"=1"}, {"x="},
    {"x^3=1"}, {"x+y=2"}, {"y=2"}, {"x/x=1"}, {"x=1/0"},
    {"x^-1=2"}, {"x^y=1"}, {"x^(1/2)=2"}, {"0^0=1"},
    {"(x+1=2"}, {"x<=1"}, {"x=1", "2x"}, {"x+y=x+y+1"}, {"y-y+x=2"},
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

// No floating-point literal or unresolved variable may appear in an exact root.
bool exact_tree(const SymEngine::Basic& value)
{
    if (SymEngine::is_a_Number(value)) {
        return SymEngine::is_a<SymEngine::Integer>(value) ||
               SymEngine::is_a<SymEngine::Rational>(value);
    }
    if (SymEngine::is_a<SymEngine::Symbol>(value)) {
        return false;
    }
    for (const auto& arg : value.get_args()) {
        if (!exact_tree(*arg)) {
            return false;
        }
    }
    return true;
}

bool exact_equal(const Expression& first, const Expression& second)
{
    if (SymEngine::eq(*first, *second)) {
        return true;
    }
    const auto difference = SymEngine::simplify(SymEngine::expand(SymEngine::sub(first, second)));
    return SymEngine::is_number_and_zero(*difference);
}

bool roots_match(const std::vector<std::string>& actual,
                 const std::vector<std::string>& expected)
{
    if (actual.size() != expected.size()) {
        return false;
    }
    std::vector<bool> matched(expected.size(), false);
    for (const auto& root : actual) {
        const auto parsed = SymEngine::parse(root);
        if (!exact_tree(*parsed)) {
            return false;
        }

        bool found = false;
        for (std::size_t i = 0; i < expected.size(); ++i) {
            if (!matched[i] && exact_equal(parsed, SymEngine::parse(expected[i]))) {
                matched[i] = true;
                found = true;
                break;
            }
        }
        if (!found) {
            return false;
        }
    }
    return true;
}

Expression equation_difference(const std::string& equation)
{
    const auto equal = equation.find('=');
    if (equal == std::string::npos || equation.find('=', equal + 1) != std::string::npos) {
        throw std::logic_error("Invalid equation in solution trace");
    }
    const auto left = whales_union::expand_expression(equation.substr(0, equal));
    const auto right = whales_union::expand_expression(equation.substr(equal + 1));
    if (!left.ok || !right.ok) {
        throw std::logic_error("Equation trace cannot be verified by D1");
    }
    return SymEngine::expand(SymEngine::sub(SymEngine::parse(left.expression),
                                           SymEngine::parse(right.expression)));
}

bool root_satisfies(const Expression& root, const Expression& difference, const char* variable)
{
    SymEngine::map_basic_basic substitution;
    substitution.emplace(SymEngine::symbol(variable), root);
    return exact_equal(difference->subs(substitution), SymEngine::integer(0));
}

bool formula_roots_match(const std::vector<std::string>& roots, const EquationCase& test,
                         const Expression& difference)
{
    if (roots.size() != test.roots.size()) {
        return false;
    }

    std::vector<Expression> parsed;
    for (const auto& root : roots) {
        const auto value = SymEngine::parse(root);
        if (!exact_tree(*value) || !root_satisfies(value, difference, test.variable)) {
            return false;
        }
        parsed.push_back(value);
    }

    if (parsed.size() == 2) {
        // Distinct roots of a quadratic must also have the independently
        // expected rational sum. This catches duplicates written with different
        // but equivalent radicals without relying on radical canonicalization.
        return !exact_equal(parsed[0], parsed[1]) &&
               exact_equal(SymEngine::add(parsed[0], parsed[1]),
                           SymEngine::add(SymEngine::parse(test.roots[0]),
                                          SymEngine::parse(test.roots[1])));
    }
    return true;
}

bool matches_solution_set(const std::string& expression, const EquationCase& test,
                          const Expression& difference, bool formula = false)
{
    const auto text = compact(expression);
    const std::string prefix = std::string(test.variable) + "in";
    if (test.status == Status::all_real_numbers) {
        return text == prefix + "R";
    }
    if (text.rfind(prefix + "{", 0) != 0 || text.back() != '}') {
        return false;
    }

    const auto contents = text.substr(prefix.size() + 1, text.size() - prefix.size() - 2);
    std::vector<std::string> roots;
    if (!contents.empty()) {
        std::size_t start = 0;
        for (std::size_t pos = 0; pos <= contents.size(); ++pos) {
            if (pos == contents.size() || contents[pos] == ',') {
                roots.push_back(contents.substr(start, pos - start));
                start = pos + 1;
            }
        }
    }
    if (formula && test.status == Status::solved) {
        return formula_roots_match(roots, test, difference);
    }
    return roots_match(roots, test.roots);
}

bool check_equation(const EquationCase& test)
{
    try {
        const auto result = whales_union::solve_equation(test.input, test.variable);
        if (result.status != test.status || !result.error.empty() ||
            !roots_match(result.roots, test.roots)) {
            std::cerr << "Wrong equation status or roots for [" << test.input
                      << "]: " << result.error << '\n';
            for (const auto& root : result.roots) {
                std::cerr << "  actual root: " << root << '\n';
            }
            return false;
        }

        const auto difference = equation_difference(test.input);
        for (const auto& root : result.roots) {
            if (!root_satisfies(SymEngine::parse(root), difference, test.variable)) {
                std::cerr << "Root fails substitution for [" << test.input << "]: " << root << '\n';
                return false;
            }
        }

        bool required_rule_seen = false;
        bool moved_constant = false;
        bool formula_substitution = false;
        bool previous_is_formula = false;
        std::string previous = compact(test.input);
        for (const auto& step : result.steps) {
            const auto before = compact(step.before);
            const auto after = compact(step.after);
            if (step.rule_id.empty() || before != previous || after.empty() || before == after) {
                std::cerr << "Invalid or discontinuous equation step for [" << test.input
                          << "]: " << step.before << " -> " << step.after << '\n';
                return false;
            }

            // Only the substituted quadratic formula may use an alternate
            // radical representation; the terminal roots must match exactly.
            const bool after_is_formula = step.rule_id == "QUADRATIC_FORMULA" &&
                                          after.find("sqrt(") != std::string::npos;
            const bool before_correct = step.before.find('=') != std::string::npos
                ? exact_equal(equation_difference(step.before), difference)
                : matches_solution_set(step.before, test, difference, previous_is_formula);
            const bool after_correct = step.after.find('=') != std::string::npos
                ? exact_equal(equation_difference(step.after), difference)
                : matches_solution_set(step.after, test, difference, after_is_formula);
            if (!before_correct || !after_correct) {
                std::cerr << "Incorrect equation step for [" << test.input
                          << "]: " << step.before << " -> " << step.after << '\n';
                return false;
            }

            if (step.rule_id == test.required_rule) {
                required_rule_seen = true;
            }
            if (step.rule_id == "MOVE_CONSTANT_TERM") {
                moved_constant = true;
            }
            if (after_is_formula) {
                formula_substitution = true;
            }
            previous = after;
            previous_is_formula = after_is_formula;
        }

        if (!required_rule_seen ||
            (std::string(test.required_rule) == "SOLVE_LINEAR" && !moved_constant) ||
            (std::string(test.required_rule) == "QUADRATIC_FORMULA" &&
             test.status == Status::solved && !formula_substitution) ||
            !matches_solution_set(previous, test, difference)) {
            std::cerr << "Missing required rule or terminal solution set for [" << test.input << "]\n";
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
        const auto result = whales_union::solve_equation(test.input, test.variable);
        if (result.status != Status::error || result.error.empty() ||
            !result.roots.empty() || !result.steps.empty()) {
            std::cerr << "Expected equation rejection without partial results for [" << test.input << "]\n";
            return false;
        }
        return true;
    } catch (const std::exception& error) {
        std::cerr << "Error escaped equation API: " << error.what() << '\n';
        return false;
    }
}

} // namespace

int main()
{
    int passed = 0;
    int failed = 0;
    for (const auto& test : equation_cases) {
        if (check_equation(test)) {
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
