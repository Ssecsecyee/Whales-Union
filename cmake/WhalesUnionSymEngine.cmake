include(FetchContent)

# Exact, header-only Boost dependency for the native multiprecision backend.
set(WU_BOOST_INCLUDE_DIR "" CACHE PATH "Optional root containing the Boost 1.83.0 headers")
if(WU_BOOST_INCLUDE_DIR)
    if(NOT EXISTS "${WU_BOOST_INCLUDE_DIR}/boost/version.hpp"
       OR NOT EXISTS "${WU_BOOST_INCLUDE_DIR}/boost/multiprecision/cpp_int.hpp"
       OR NOT EXISTS "${WU_BOOST_INCLUDE_DIR}/boost/random/mersenne_twister.hpp")
        message(FATAL_ERROR "WU_BOOST_INCLUDE_DIR must contain the complete Boost 1.83.0 headers.")
    endif()
    file(STRINGS "${WU_BOOST_INCLUDE_DIR}/boost/version.hpp" boost_version_line
        REGEX "^#define[ \t]+BOOST_VERSION[ \t]+108300[ \t]*$")
    if(NOT boost_version_line)
        message(FATAL_ERROR "WU_BOOST_INCLUDE_DIR must contain exactly Boost 1.83.0.")
    endif()

    # SymEngine also calls find_package(Boost). Expose the verified headers as a
    # local CMake package without compiling or fetching the rest of Boost.
    file(WRITE "${CMAKE_FIND_PACKAGE_REDIRECTS_DIR}/boost-config.cmake" [=[
if(Boost_FIND_COMPONENTS)
    set(Boost_FOUND FALSE)
    set(Boost_NOT_FOUND_MESSAGE "The local Boost package provides headers only.")
    return()
endif()
if(NOT TARGET Boost::headers)
    add_library(Boost::headers INTERFACE IMPORTED GLOBAL)
    set_target_properties(Boost::headers PROPERTIES
        INTERFACE_INCLUDE_DIRECTORIES "${WU_BOOST_INCLUDE_DIR}")
endif()
set(Boost_INCLUDE_DIRS "${WU_BOOST_INCLUDE_DIR}")
set(Boost_LIBRARIES Boost::headers)
set(Boost_FOUND TRUE)
]=])
    include(CMakePackageConfigHelpers)
    write_basic_package_version_file(
        "${CMAKE_FIND_PACKAGE_REDIRECTS_DIR}/boost-config-version.cmake"
        VERSION 1.83.0 COMPATIBILITY ExactVersion ARCH_INDEPENDENT)
endif()
find_package(Boost 1.83.0 EXACT CONFIG REQUIRED)

set(INTEGER_CLASS boostmp CACHE STRING "SymEngine integer backend" FORCE)
set(BUILD_SHARED_LIBS OFF CACHE BOOL "Build static libraries" FORCE)
set(BUILD_TESTS OFF CACHE BOOL "Build upstream SymEngine tests" FORCE)
set(BUILD_BENCHMARKS OFF CACHE BOOL "Build upstream SymEngine benchmarks" FORCE)
set(BUILD_BENCHMARKS_GOOGLE OFF CACHE BOOL "Build upstream Google benchmarks" FORCE)
set(WITH_SYMENGINE_RCP ON CACHE BOOL "Use SymEngine's native RCP" FORCE)
set(MSVC_USE_MT OFF CACHE BOOL "Use the same MSVC runtime as Whales Union" FORCE)

FetchContent_Declare(symengine
    GIT_REPOSITORY https://github.com/symengine/symengine.git
    GIT_TAG 04d77d48ece96dda1a31ced7e6f24206bdb8f6e9 # v0.15.0
)
FetchContent_MakeAvailable(symengine)

# Upstream's in-tree target does not publish its source/generated include paths.
add_library(wu_symengine INTERFACE)
target_link_libraries(wu_symengine INTERFACE symengine Boost::headers)
target_include_directories(wu_symengine SYSTEM INTERFACE
    "${symengine_SOURCE_DIR}"
    "${symengine_BINARY_DIR}"
    "${symengine_SOURCE_DIR}/symengine/utilities/cereal/include"
)
