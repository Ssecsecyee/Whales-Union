#include <whales_union/expand.hpp>
#include <whales_union/detail/normalize.hpp>

#include <symengine/basic.h>
#include <symengine/infinity.h>
#include <symengine/integer.h>
#include <symengine/nan.h>
#include <symengine/number.h>
#include <symengine/parser.h>
#include <symengine/rational.h>
#include <symengine/symbol.h>

#include <algorithm>
#include <cctype>
#include <map>
#include <stdexcept>
#include <utility>
#include <vector>

namespace whales_union {
namespace {

using Tokens = std::vector<std::string>;
using SymbolMap = std::map<const std::string, const SymEngine::RCP<const SymEngine::Basic>>;

bool is_digit(char ch)
{
    return ch >= '0' && ch <= '9';
}

bool is_letter(char ch)
{
    return (ch >= 'a' && ch <= 'z') || (ch >= 'A' && ch <= 'Z');
}

bool is_atom(const std::string& token)
{
    return is_digit(token.front()) || is_letter(token.front());
}

} // namespace

Tokens detail::normalize_expression_tokens(const std::string& input)
{
    return normalize_expression_tokens(input, {});
}

Tokens detail::normalize_expression_tokens(const std::string& input, const Tokens& functions)
{
    Tokens tokens;
    for (std::size_t pos = 0; pos < input.size();) {
        const char ch = input[pos];
        if (std::isspace(static_cast<unsigned char>(ch))) {
            ++pos;
            continue;
        }

        const auto start = pos++;
        if (is_digit(ch)) {
            while (pos < input.size() && is_digit(input[pos])) {
                ++pos;
            }
        } else if (is_letter(ch)) {
            while (pos < input.size() &&
                   (is_letter(input[pos]) || is_digit(input[pos]) || input[pos] == '_')) {
                ++pos;
            }
        } else if (std::string("+-*/^()").find(ch) == std::string::npos) {
            throw std::invalid_argument("Unsupported character in expression");
        }

        auto token = input.substr(start, pos - start);
        if (!tokens.empty()) {
            const auto& previous = tokens.back();
            if (previous == "*" && token == "*") {
                throw std::invalid_argument("Invalid multiplication operator");
            }
            const bool ends_operand = is_atom(previous) || previous == ")";
            const bool starts_operand = is_atom(token) || token == "(";
            const bool function_call = token == "(" &&
                std::find(functions.begin(), functions.end(), previous) != functions.end();
            if (ends_operand && starts_operand && !function_call) {
                const bool allows_implicit_multiplication =
                    ((is_digit(previous.front()) || previous == ")") &&
                     (is_letter(ch) || token == "(")) ||
                    (is_letter(previous.front()) && previous.size() == 1 && token == "(");
                if (!allows_implicit_multiplication) {
                    throw std::invalid_argument("Explicit multiplication operator required");
                }
                tokens.emplace_back("*");
            }
        }
        tokens.push_back(token);
    }

    if (tokens.empty()) {
        throw std::invalid_argument("Expression is empty");
    }
    return tokens;
}

namespace {

std::string join(const Tokens& tokens, std::size_t first, std::size_t last)
{
    std::string result;
    for (auto i = first; i < last; ++i) {
        result += tokens[i];
    }
    return result;
}

void reject_nonfinite(const SymEngine::Basic& expression)
{
    if (SymEngine::is_a<SymEngine::Infty>(expression) ||
        SymEngine::is_a<SymEngine::NaN>(expression)) {
        throw std::domain_error("Expression contains an undefined or infinite value");
    }
    for (const auto& argument : expression.get_args()) {
        reject_nonfinite(*argument);
    }
}

// Locate the right-hand operand of / or ^, including unary signs and powers.
// SymEngine still performs all parsing and arithmetic on that operand.
std::size_t power_end(const Tokens& tokens, std::size_t pos)
{
    do {
        while (pos < tokens.size() && (tokens[pos] == "+" || tokens[pos] == "-")) {
            ++pos;
        }
        if (pos == tokens.size()) {
            break;
        }
        if (tokens[pos] == "(") {
            std::size_t depth = 1;
            for (++pos; pos < tokens.size() && depth != 0; ++pos) {
                if (tokens[pos] == "(") {
                    ++depth;
                } else if (tokens[pos] == ")") {
                    --depth;
                }
            }
            if (depth != 0) {
                break;
            }
        } else if (is_atom(tokens[pos])) {
            ++pos;
        } else {
            break;
        }

        if (pos == tokens.size() || tokens[pos] != "^") {
            return pos;
        }
        ++pos;
    } while (pos < tokens.size());

    throw std::invalid_argument("Missing or invalid operand");
}

std::size_t power_base_start(const Tokens& tokens, std::size_t exponent_pos)
{
    if (exponent_pos == 0) {
        throw std::invalid_argument("Missing power base");
    }
    auto pos = exponent_pos - 1;
    if (is_atom(tokens[pos])) {
        return pos;
    }
    if (tokens[pos] == ")") {
        std::size_t depth = 1;
        while (pos > 0) {
            --pos;
            if (tokens[pos] == ")") {
                ++depth;
            } else if (tokens[pos] == "(" && --depth == 0) {
                return pos;
            }
        }
    }
    throw std::invalid_argument("Invalid power base");
}

void validate_operations(const Tokens& tokens, const SymbolMap& symbols)
{
    // Inspect restricted operands before parsing the complete expression, so
    // canonicalization cannot hide a variable denominator or invalid power.
    for (std::size_t pos = tokens.size(); pos > 0;) {
        --pos;
        const auto& op = tokens[pos];
        if (op != "/" && op != "^") {
            continue;
        }

        const auto end = power_end(tokens, pos + 1);
        for (auto i = pos + 1; i < end; ++i) {
            if (is_letter(tokens[i].front())) {
                throw std::invalid_argument(op == "/" ? "Variable denominators are unsupported"
                                                       : "Variable exponents are unsupported");
            }
        }
        const auto operand = SymEngine::parse(join(tokens, pos + 1, end), true, symbols);
        reject_nonfinite(*operand);

        if (op == "/") {
            if (SymEngine::is_number_and_zero(*operand)) {
                throw std::domain_error("Division by zero");
            }
            if (!SymEngine::is_a<SymEngine::Integer>(*operand) &&
                !SymEngine::is_a<SymEngine::Rational>(*operand)) {
                throw std::invalid_argument("Denominator must be an exact rational constant");
            }
            continue;
        }

        if (!SymEngine::is_a<SymEngine::Integer>(*operand) ||
            static_cast<const SymEngine::Integer&>(*operand).is_negative()) {
            throw std::invalid_argument("Exponent must be a nonnegative integer constant");
        }
        if (SymEngine::is_number_and_zero(*operand)) {
            const auto start = power_base_start(tokens, pos);
            const auto base = SymEngine::parse(join(tokens, start, pos), true, symbols);
            const auto expanded_base = SymEngine::expand(base);
            reject_nonfinite(*expanded_base);
            if (SymEngine::is_number_and_zero(*expanded_base)) {
                throw std::domain_error("Zero to the power of zero is unsupported");
            }
        }
    }
}

} // namespace

ExpansionResult expand_expression(const std::string& input)
{
    try {
        const auto tokens = detail::normalize_expression_tokens(input);
        SymbolMap symbols;
        for (const auto& token : tokens) {
            if (is_letter(token.front())) {
                symbols.emplace(token, SymEngine::symbol(token));
            }
        }
        validate_operations(tokens, symbols);

        const auto expression = SymEngine::parse(join(tokens, 0, tokens.size()), true, symbols);
        reject_nonfinite(*expression);
        const auto expanded = SymEngine::expand(expression);
        reject_nonfinite(*expanded);

        const auto printed = expanded->__str__();
        std::string output;
        output.reserve(printed.size());
        for (std::size_t pos = 0; pos < printed.size(); ++pos) {
            if (printed[pos] == '*' && pos + 1 < printed.size() && printed[pos + 1] == '*') {
                output += '^';
                ++pos;
            } else {
                output += printed[pos];
            }
        }
        return {true, std::move(output), {}};
    } catch (const std::exception& error) {
        return {false, {}, error.what()};
    }
}

} // namespace whales_union
