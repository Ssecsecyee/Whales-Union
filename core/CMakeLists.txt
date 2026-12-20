add_library(wu_core src/expand.cpp src/quadratic.cpp src/calculus.cpp)
target_include_directories(wu_core PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(wu_core PRIVATE wu_symengine)

add_executable(wu_expand src/main.cpp)
target_link_libraries(wu_expand PRIVATE wu_core)
