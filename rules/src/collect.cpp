#include <whales_union/collect.hpp>
#include <whales_union/expand.hpp>

#include <symengine/add.h>
#include <symengine/number.h>
#include <symengine/parser.h>
#include <symengine/symbol.h>

#include <cctype>
#include <map>
#include <regex>
#include <stdexcept>
#include <utility>

namespace whales_union {
namespace {

using SymbolMap = std::map<const std::string, const SymEngine::RCP<const SymEngine::Basic>>;

struct TermGroup {
    std::string monomial;
    std::vector<std::string> coefficients;
    std::string original;
};

std::string compact(const std::string& expression)
{
    std::string result;
    for (const char ch : expression) {
        if (!std::isspace(static_cast<unsigned char>(ch))) {
            result += ch;
        }
    }
    return result;
}

// The entire input has already passed D1 validation. Only locate the top-level
// binary + and - here; leave all term parsing and arithmetic to the core.
std::vector<std::string> split_terms(const std::string& input)
{
    std::vector<std::string> terms;
    std::size_t start = 0;
    std::size_t depth = 0;
    char previous = '\0';
    for (std::size_t pos = 0; pos < input.size(); ++pos) {
        const char ch = input[pos];
        if (std::isspace(static_cast<unsigned char>(ch))) {
            continue;
        }
        if (ch == '(') {
            ++depth;
        } else if (ch == ')') {
            --depth;
        } else if (depth == 0 && (ch == '+' || ch == '-') &&
                   (previous == ')' || previous == '_' ||
                    std::isalnum(static_cast<unsigned char>(previous)))) {
            terms.push_back(input.substr(start, pos - start));
            start = pos;
        }
        previous = ch;
    }
    terms.push_back(input.substr(start));
    return terms;
}

SymbolMap symbols_in(const std::string& input)
{
    // D1 treats every identifier as a variable, including CAS constant names.
    static const std::regex identifier("[A-Za-z][A-Za-z0-9_]*");
    SymbolMap symbols;
    for (std::sregex_iterator it(input.begin(), input.end(), identifier), end; it != end; ++it) {
        const auto name = it->str();
        symbols.emplace(name, SymEngine::symbol(name));
    }
    return symbols;
}

std::string print_d1(const SymEngine::Basic& expression)
{
    auto result = compact(expression.__str__());
    for (auto pos = result.find("**"); pos != std::string::npos; pos = result.find("**", pos + 1)) {
        result.replace(pos, 2, "^");
    }
    return result;
}

void append_term(std::string& sum, const std::string& term)
{
    if (!sum.empty() && term.front() != '-') {
        sum += '+';
    }
    sum += term;
}

void emit_step(std::vector<SolutionStep>& steps, std::string& current,
               const char* rule_id, const std::string& next, const std::string& expected)
{
    if (compact(current) == compact(next)) {
        return;
    }

    const auto before = expand_expression(current);
    const auto after = expand_expression(next);
    if (!before.ok || !after.ok || before.expression != expected || after.expression != expected) {
        throw std::logic_error("Like-term step failed equivalence verification");
    }
    steps.push_back({rule_id, current, next});
    current = next;
}

} // namespace

CollectResult collect_like_terms(const std::string& input)
{
    const auto expected = expand_expression(input);
    if (!expected.ok) {
        return {false, {}, expected.error, {}};
    }

    try {
        const auto symbols = symbols_in(input);
        std::vector<TermGroup> groups;
        std::map<std::string, std::size_t> group_index;
        std::string normalized;

        for (const auto& source_term : split_terms(input)) {
            // A leading binary + becomes a unary + when evaluating this term.
            const auto expanded = expand_expression(source_term);
            if (!expanded.ok) {
                return {false, {}, expanded.error, {}};
            }

            const auto term = SymEngine::parse(expanded.expression, true, symbols);
            if (SymEngine::is_a<SymEngine::Add>(*term)) {
                return {false, {}, "Like-term collection requires each top-level term to expand to a monomial", {}};
            }

            SymEngine::RCP<const SymEngine::Number> coefficient;
            SymEngine::RCP<const SymEngine::Basic> monomial;
            SymEngine::Add::as_coef_term(term, SymEngine::outArg(coefficient), SymEngine::outArg(monomial));
            if (coefficient->is_zero()) {
                continue;
            }

            const auto key = print_d1(*monomial);
            const auto printed = compact(expanded.expression);
            append_term(normalized, printed);
            const auto index = group_index.emplace(key, groups.size());
            if (index.second) {
                groups.push_back({key, {}, printed});
            }
            groups[index.first->second].coefficients.push_back(print_d1(*coefficient));
        }

        if (normalized.empty()) {
            normalized = "0";
        }

        std::string grouped;
        bool has_like_terms = false;
        for (const auto& group : groups) {
            if (group.coefficients.size() == 1) {
                append_term(grouped, group.original);
                continue;
            }

            has_like_terms = true;
            std::string sum;
            for (const auto& coefficient : group.coefficients) {
                append_term(sum, coefficient);
            }
            auto collected = "(" + sum + ")";
            if (group.monomial != "1") {
                collected += "*" + group.monomial;
            }
            append_term(grouped, collected);
        }

        std::vector<SolutionStep> steps;
        std::string current = input;
        emit_step(steps, current, "NORMALIZE_MONOMIALS", normalized, expected.expression);
        if (has_like_terms) {
            emit_step(steps, current, "COLLECT_LIKE_TERMS", grouped, expected.expression);
            emit_step(steps, current, "ADD_POLYNOMIAL_TERMS", expected.expression, expected.expression);
        }

        const auto verified = expand_expression(current);
        if (!verified.ok || verified.expression != expected.expression) {
            throw std::logic_error("Like-term result failed equivalence verification");
        }
        return {true, expected.expression, {}, std::move(steps)};
    } catch (const std::exception& error) {
        return {false, {}, error.what(), {}};
    }
}

} // namespace whales_union
