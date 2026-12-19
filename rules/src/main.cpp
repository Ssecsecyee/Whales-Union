#include <whales_union/collect.hpp>

#include <iostream>

int main(int argc, char* argv[])
{
    if (argc != 2) {
        std::cerr << "Usage: wu_collect <expression>\n";
        return 1;
    }

    const auto result = whales_union::collect_like_terms(argv[1]);
    if (!result.ok) {
        std::cerr << result.error << '\n';
        return 1;
    }

    for (const auto& step : result.steps) {
        std::cout << step.rule_id << '\n' << step.before << " -> " << step.after << '\n';
    }
    std::cout << result.expression << '\n';
    return 0;
}
