find_package(Threads REQUIRED)

add_library(wu_api SHARED src/api.cpp)
target_include_directories(wu_api PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_compile_definitions(wu_api PRIVATE WU_API_BUILD)
target_link_libraries(wu_api PRIVATE wu_core wu_rules Threads::Threads)
set_target_properties(wu_api PROPERTIES
    OUTPUT_NAME whales_union_api
    CXX_VISIBILITY_PRESET hidden
    VISIBILITY_INLINES_HIDDEN YES
)

if(CMAKE_SYSTEM_NAME STREQUAL "Linux" AND CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
    # Keep symbols from the static core, rules and SymEngine archives private.
    target_link_options(wu_api PRIVATE "LINKER:--exclude-libs,ALL")
endif()
