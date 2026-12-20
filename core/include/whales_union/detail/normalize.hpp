#pragma once

#include <string>
#include <vector>

namespace whales_union::detail {

// Tokenizes D1 expressions and inserts explicit * tokens for allowed implicit
// multiplication. Throws std::invalid_argument for invalid tokenization.
// Complete syntax and operation validation is handled by expand_expression().
std::vector<std::string> normalize_expression_tokens(const std::string& input);

// The calculus grammar shares D1 tokenization, reserving the supplied names
// when immediately followed by an opening function-call parenthesis.
std::vector<std::string> normalize_expression_tokens(const std::string& input,
                                                     const std::vector<std::string>& functions);

} // namespace whales_union::detail
