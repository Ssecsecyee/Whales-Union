#include <whales_union/factor.hpp>

#include <iostream>

int main(int argc, char* argv[])
{
    if (argc != 2 && argc != 3) {
        std::cerr << "Usage: wu_factor <expression> [variable]\n";
        return 1;
    }

    const auto result = whales_union::factor_polynomial(argv[1], argc == 3 ? argv[2] : "x");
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
