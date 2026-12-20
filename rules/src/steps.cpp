#include <whales_union/steps.hpp>
#include <whales_union/detail/normalize.hpp>
#include <whales_union/expand.hpp>

#include <cctype>
#include <stdexcept>
#include <utility>

namespace whales_union {
namespace {

constexpr std::size_t max_tokens = 1024;
constexpr std::size_t max_terms = 4096;
constexpr std::size_t max_factors = 64;
constexpr std::size_t max_nodes = 50000;
constexpr std::size_t max_steps = 256;

struct Expr {
    std::string token;
    std::vector<Expr> args;
};

[[noreturn]] void limit_exceeded()
{
    throw std::length_error("Step expansion resource limit exceeded");
}

int binary_precedence(const std::string& token)
{
    if (token == "+" || token == "-") return 1;
    if (token == "*" || token == "/") return 2;
    if (token == "^") return 4;
    return 0;
}

Expr binary(const std::string& op, Expr left, Expr right)
{
    Expr result{op, {}};
    result.args.reserve(2);
    result.args.push_back(std::move(left));
    result.args.push_back(std::move(right));
    return result;
}

// Parse the shared, already validated D1 tokens into an unevaluated tree.
// Unary operators bind below power and power is right-associative.
class TreeParser {
public:
    explicit TreeParser(const std::vector<std::string>& tokens) : tokens_(tokens) {}

    Expr parse()
    {
        Expr result = expression(1);
        if (pos_ != tokens_.size()) throw std::logic_error("Unexpected expression token");
        return result;
    }

private:
    Expr expression(int minimum)
    {
        if (pos_ == tokens_.size()) throw std::logic_error("Missing expression operand");
        const auto token = tokens_[pos_++];
        Expr left;
        if (token == "+" || token == "-") {
            left = {token, {expression(3)}};
        } else if (token == "(") {
            left = expression(1);
            if (pos_ == tokens_.size() || tokens_[pos_++] != ")") {
                throw std::logic_error("Missing closing parenthesis");
            }
        } else {
            left = {token, {}};
        }

        while (pos_ < tokens_.size()) {
            const auto op = tokens_[pos_];
            const auto precedence = binary_precedence(op);
            if (precedence < minimum) break;
            ++pos_;
            auto right = expression(precedence + (op == "^" ? 0 : 1));
            left = binary(op, std::move(left), std::move(right));
        }
        return left;
    }

    const std::vector<std::string>& tokens_;
    std::size_t pos_ = 0;
};

bool is_sum(const Expr& expr)
{
    return expr.args.size() >= 2 && (expr.token == "+" || expr.token == "-");
}

bool is_negative(const Expr& expr)
{
    return expr.args.size() == 1 && expr.token == "-";
}

int precedence(const Expr& expr)
{
    if (expr.args.empty()) return 5;
    if (expr.args.size() == 1) return 3;
    return binary_precedence(expr.token);
}

std::string render(const Expr& expr, int minimum = 0)
{
    if (expr.args.empty()) return expr.token;
    const auto rank = precedence(expr);
    std::string result;
    if (expr.args.size() == 1) {
        result = expr.token + render(expr.args.front(), rank);
    } else {
        result = render(expr.args.front(), rank + (expr.token == "^" ? 1 : 0));
        for (std::size_t i = 1; i < expr.args.size(); ++i) {
            const auto& arg = expr.args[i];
            if (expr.token == "+" && is_negative(arg)) {
                result += "-" + render(arg.args.front(), rank + 1);
            } else {
                const bool strict = expr.token == "-" || expr.token == "/";
                result += expr.token + render(arg, rank + (strict ? 1 : 0));
            }
        }
    }
    return rank < minimum ? "(" + result + ")" : result;
}

Expr negate(const Expr& expr)
{
    if (is_negative(expr)) return expr.args.front();
    return {"-", {expr}};
}

void append_terms(const Expr& expr, bool negative, std::vector<Expr>& terms)
{
    if (is_sum(expr)) {
        for (std::size_t i = 0; i < expr.args.size(); ++i) {
            append_terms(expr.args[i], negative != (i != 0 && expr.token == "-"), terms);
        }
    } else {
        if (terms.size() >= max_terms) limit_exceeded();
        terms.push_back(negative ? negate(expr) : expr);
    }
}

Expr sum_of(std::vector<Expr> terms)
{
    if (terms.size() == 1) return std::move(terms.front());
    return {"+", std::move(terms)};
}

Expr signed_product(const Expr& left, const Expr& right)
{
    const bool left_negative = is_negative(left);
    const bool right_negative = is_negative(right);
    auto product = binary("*", left_negative ? left.args.front() : left,
                          right_negative ? right.args.front() : right);
    return left_negative != right_negative ? negate(product) : std::move(product);
}

std::size_t node_count(const Expr& expr)
{
    std::size_t count = 1;
    for (const auto& arg : expr.args) {
        count += node_count(arg);
        if (count > max_nodes) limit_exceeded();
    }
    return count;
}

std::size_t exponent_value(const Expr& exponent)
{
    const auto result = expand_expression(render(exponent));
    if (!result.ok) throw std::logic_error(result.error);
    std::size_t value = 0;
    for (const char ch : result.expression) {
        if (ch < '0' || ch > '9') throw std::logic_error("Invalid power exponent");
        value = value * 10 + static_cast<std::size_t>(ch - '0');
        if (value > max_factors) limit_exceeded();
    }
    return value;
}

// Rewrite one innermost distributable operation per pass, so every recorded
// step can show the entire expression before and after the local rule.
const char* rewrite(Expr& expr)
{
    for (std::size_t i = 0; i < expr.args.size(); ++i) {
        // D1 has validated these constant operands; keep them grouped.
        if (i == 1 && (expr.token == "/" || expr.token == "^")) continue;
        if (const auto* rule = rewrite(expr.args[i])) return rule;
    }

    if (expr.token == "^" && is_sum(expr.args[0])) {
        const auto count = exponent_value(expr.args[1]);
        if (count * node_count(expr.args[0]) > max_nodes) limit_exceeded();
        Expr base = std::move(expr.args[0]);
        Expr product = count == 0 ? Expr{"1", {}} : base;
        for (std::size_t i = 1; i < count; ++i) {
            product = binary("*", std::move(product), base);
        }
        expr = std::move(product);
        return "EXPAND_EXPONENT";
    }

    if (expr.args.size() == 1 && is_sum(expr.args[0])) {
        std::vector<Expr> terms;
        append_terms(expr.args[0], expr.token == "-", terms);
        const bool negative = expr.token == "-";
        expr = sum_of(std::move(terms));
        return negative ? "DISTRIBUTE" : "NORMALIZE_MONOMIALS";
    }

    if (expr.token == "-" && expr.args.size() == 2 && is_sum(expr.args[1])) {
        std::vector<Expr> terms;
        append_terms(expr.args[0], false, terms);
        append_terms(expr.args[1], true, terms);
        expr = sum_of(std::move(terms));
        return "DISTRIBUTE";
    }

    if (expr.token == "/" && is_sum(expr.args[0])) {
        std::vector<Expr> terms;
        append_terms(expr.args[0], false, terms);
        if (terms.size() * node_count(expr.args[1]) > max_nodes) limit_exceeded();
        for (auto& term : terms) {
            term = binary("/", std::move(term), expr.args[1]);
        }
        expr = sum_of(std::move(terms));
        return "DISTRIBUTE";
    }

    if (expr.token == "*" && (is_sum(expr.args[0]) || is_sum(expr.args[1]))) {
        std::vector<Expr> left;
        std::vector<Expr> right;
        append_terms(expr.args[0], false, left);
        append_terms(expr.args[1], false, right);
        if (left.size() * right.size() > max_terms) limit_exceeded();
        if (node_count(expr.args[0]) * right.size() + node_count(expr.args[1]) * left.size() > max_nodes) {
            limit_exceeded();
        }
        std::vector<Expr> products;
        products.reserve(left.size() * right.size());
        for (const auto& a : left) {
            for (const auto& b : right) {
                products.push_back(signed_product(a, b));
            }
        }
        expr = sum_of(std::move(products));
        return "DISTRIBUTE";
    }

    return nullptr;
}

std::string compact(const std::string& expression)
{
    std::string result;
    for (const char ch : expression) {
        if (!std::isspace(static_cast<unsigned char>(ch))) result += ch;
    }
    return result;
}

void record(std::vector<SolutionStep>& steps, std::string& current,
            const std::string& rule, const std::string& next, const std::string& expected)
{
    if (compact(current) == compact(next)) return;
    if (steps.size() >= max_steps) limit_exceeded();
    const auto before = expand_expression(current);
    const auto after = expand_expression(next);
    if (!before.ok || !after.ok || before.expression != expected || after.expression != expected) {
        throw std::logic_error("Expansion step failed equivalence verification");
    }
    steps.push_back({rule, current, next});
    current = next;
}

} // namespace

CollectResult expand_with_steps(const std::string& input)
{
    const auto expected = expand_expression(input);
    if (!expected.ok) return {false, {}, expected.error, {}};

    try {
        const auto tokens = detail::normalize_expression_tokens(input);
        if (tokens.size() > max_tokens) limit_exceeded();
        auto tree = TreeParser(tokens).parse();
        std::vector<SolutionStep> steps;
        std::string current = input;

        while (const auto* rule = rewrite(tree)) {
            node_count(tree);
            record(steps, current, rule, render(tree), expected.expression);
        }

        // Removing redundant grouping exposes the flat sum to the existing
        // collector. Preserve the original input when no such change is needed.
        const auto rendered = render(tree);
        auto collected = collect_like_terms(current);
        if (!collected.ok) {
            record(steps, current, "NORMALIZE_MONOMIALS", rendered, expected.expression);
            collected = collect_like_terms(current);
        }
        if (!collected.ok) return {false, {}, collected.error, {}};
        if (collected.expression != expected.expression) {
            throw std::logic_error("Like-term result differs from D1 expansion");
        }
        for (const auto& step : collected.steps) {
            record(steps, current, step.rule_id, step.after, expected.expression);
        }

        // End on the exact canonical D1 expression, avoiding a separate
        // whitespace-only step or two successive normalization steps.
        if (!steps.empty() && (compact(current) == compact(expected.expression) ||
                               steps.back().rule_id == "NORMALIZE_MONOMIALS")) {
            steps.back().after = expected.expression;
        } else {
            record(steps, current, "NORMALIZE_MONOMIALS", expected.expression, expected.expression);
        }
        return {true, expected.expression, {}, std::move(steps)};
    } catch (const std::exception& error) {
        return {false, {}, error.what(), {}};
    }
}

} // namespace whales_union
