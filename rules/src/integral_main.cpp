#include <whales_union/calculus_steps.hpp>

#include <iostream>

int main(int argc, char* argv[])
{
    if (argc != 2 && argc != 3) {
        std::cerr << "Usage: wu_integrate <expression> [variable]\n";
        return 1;
    }
    const auto result = whales_union::integrate_with_steps(argv[1], argc == 3 ? argv[2] : "x");
    if (!result.ok) {
        std::cerr << result.error << '\n';
        return 1;
    }
    for (const auto& step : result.steps) {
        std::cout << step.rule_id << '\n' << step.input << " -> " << step.result << '\n';
    }
    std::cout << result.expression << " + C\n";
    for (const auto& condition : result.conditions) {
        std::cout << "Condition: " << condition << '\n';
    }
    return 0;
}
