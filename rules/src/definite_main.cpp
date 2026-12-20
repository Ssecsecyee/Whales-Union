#include <whales_union/calculus_steps.hpp>

#include <iostream>

int main(int argc, char* argv[])
{
    if (argc != 4 && argc != 5) {
        std::cerr << "Usage: wu_definite <expression> <lower> <upper> [variable]\n";
        return 1;
    }
    const auto result = whales_union::integrate_definite(argv[1], argv[2], argv[3], argc == 5 ? argv[4] : "x");
    if (!result.ok) {
        std::cerr << result.error << '\n';
        return 1;
    }
    for (const auto& step : result.steps) {
        std::cout << step.rule_id << '\n' << step.input << " -> " << step.result << '\n';
    }
    std::cout << "Primitive: " << result.primitive << '\n';
    std::cout << "F(" << argv[2] << ") = " << result.lower_value << '\n';
    std::cout << "F(" << argv[3] << ") = " << result.upper_value << '\n';
    std::cout << result.expression << '\n';
    return 0;
}
