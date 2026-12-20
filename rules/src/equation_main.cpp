#include <whales_union/equation.hpp>

#include <iostream>

int main(int argc, char* argv[])
{
    if (argc != 2 && argc != 3) {
        std::cerr << "Usage: wu_solve <equation> [variable]\n";
        return 1;
    }

    const auto result = whales_union::solve_equation(argv[1], argc == 3 ? argv[2] : "x");
    if (result.status == whales_union::EquationStatus::error) {
        std::cerr << result.error << '\n';
        return 1;
    }

    for (const auto& step : result.steps) {
        std::cout << step.rule_id << '\n' << step.before << " -> " << step.after << '\n';
    }
    switch (result.status) {
    case whales_union::EquationStatus::solved:
        std::cout << "solved\n";
        for (const auto& root : result.roots) {
            std::cout << root << '\n';
        }
        break;
    case whales_union::EquationStatus::no_real_roots:
        std::cout << "no_real_roots\n";
        break;
    case whales_union::EquationStatus::all_real_numbers:
        std::cout << "all_real_numbers\n";
        break;
    case whales_union::EquationStatus::error:
        return 1;
    }
    return 0;
}
