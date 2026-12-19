#include <whales_union/expand.hpp>

#include <iostream>

int main(int argc, char* argv[])
{
    if (argc != 2) {
        std::cerr << "Usage: wu_expand <expression>\n";
        return 1;
    }

    const auto result = whales_union::expand_expression(argv[1]);
    if (!result.ok) {
        std::cerr << result.error << '\n';
        return 1;
    }

    std::cout << result.expression << '\n';
    return 0;
}
