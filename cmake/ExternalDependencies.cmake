# Declare all external dependencies and make sure that they are available.

include(FetchContent)
include(CMakeDependentOption)

set(Python_FIND_VIRTUALENV FIRST
    CACHE STRING "Give precedence to virtualenvs when searching for Python")
set(Python_FIND_FRAMEWORK LAST
    CACHE STRING "Prefer Brew/Conda to Apple framework Python")
set(Python_ARTIFACTS_INTERACTIVE ON
    CACHE BOOL
          "Prevent multiple searches for Python and instead cache the results.")

find_package(
  Python
  REQUIRED
  COMPONENTS Interpreter Development.Module ${SKBUILD_SABI_COMPONENT})

# Match the extension suffix to the wheel ABI, not the build interpreter.
if(SKBUILD_SABI_VERSION AND SKBUILD_SOABI AND Python_SOSABI)
  set(Python_SOSABI "${SKBUILD_SOABI}")
endif()

if(Python_EXECUTABLE)
  message(STATUS "Python executable: ${Python_EXECUTABLE}")
else()
  message(FATAL_ERROR "Python executable not found")
endif()

# Detect the installed nanobind package and import it into CMake
execute_process(
  COMMAND "${Python_EXECUTABLE}" -m nanobind --cmake_dir
  RESULT_VARIABLE nanobind_exec_result
  ERROR_VARIABLE nanobind_exec_err OUTPUT_STRIP_TRAILING_WHITESPACE
  OUTPUT_VARIABLE nanobind_ROOT)

if(NOT nanobind_exec_result EQUAL 0)
  message(
    FATAL_ERROR
      "Failed to query nanobind CMake directory via '${Python_EXECUTABLE} -m nanobind --cmake_dir': ${nanobind_exec_err}"
  )
endif()

find_package(nanobind CONFIG REQUIRED PATHS "${nanobind_ROOT}" NO_DEFAULT_PATH)

# Fetch mockturtle from the mnt branch.
set(MOCKTURTLE_REV "46211d19684a6cdae78762d8e7b1fb7d5bf3395c"
    CACHE STRING "mockturtle identifier (tag, branch or commit hash)")
set(MOCKTURTLE_REPO_OWNER "marcelwa"
    CACHE STRING "mockturtle repository owner (change when using a fork)")

# Configure mockturtle options before fetching
set(MOCKTURTLE_BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
set(MOCKTURTLE_BUILD_EXPERIMENTS OFF CACHE BOOL "" FORCE)
set(MOCKTURTLE_BUILD_TESTS OFF CACHE BOOL "" FORCE)

message(
  STATUS
    "Fetching mockturtle from https://github.com/${MOCKTURTLE_REPO_OWNER}/mockturtle.git@${MOCKTURTLE_REV}"
)

FetchContent_Declare(
  mockturtle
  GIT_REPOSITORY https://github.com/${MOCKTURTLE_REPO_OWNER}/mockturtle.git
  GIT_TAG ${MOCKTURTLE_REV}
  GIT_SUBMODULES_RECURSE TRUE)

FetchContent_MakeAvailable(mockturtle)

# Create alias for mockturtle
add_library(aigverse::mockturtle ALIAS mockturtle)
