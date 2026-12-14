#!/system/bin/sh
set -eu
unset PREFIX LD_PRELOAD LD_LIBRARY_PATH
export PATH=/pkg/bin:/system/bin:/data/data/com.termux/files/usr/bin
cd "$HOME"
mkdir src build
for tool in cmake ctest cpack; do
  output=$("/pkg/bin/$tool" --version)
  echo "$output"
  test "$(echo "$output" | head -1)" = "$tool version $1"
done
ninja_version=$(/pkg/bin/ninja --version)
echo "Ninja $ninja_version"
test "$ninja_version" = "$2"
cat >src/CMakeLists.txt <<'CMAKE'
cmake_minimum_required(VERSION 3.5)
project(AideSmoke NONE)
message(STATUS "HOST=${CMAKE_HOST_SYSTEM_NAME}")
if(NOT "${CMAKE_HOST_SYSTEM_NAME}" STREQUAL "${EXPECTED_HOST}")
  message(FATAL_ERROR "Incompatible host name")
endif()
add_custom_command(OUTPUT result.txt
  COMMAND "${CMAKE_COMMAND}" -E copy "${CMAKE_CURRENT_SOURCE_DIR}/input.txt" result.txt
  DEPENDS input.txt VERBATIM)
add_custom_target(generate ALL DEPENDS result.txt)
CMAKE
echo android-arm64 >src/input.txt
cd build
/pkg/bin/cmake -G Ninja -DCMAKE_MAKE_PROGRAM=/pkg/bin/ninja -DEXPECTED_HOST="$3" ../src
/pkg/bin/cmake --build .
test "$(cat result.txt)" = android-arm64
echo 'PASS CMake -> Ninja -> /system/bin/sh -> cmake -E copy'
