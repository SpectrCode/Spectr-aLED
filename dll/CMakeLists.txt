cmake_minimum_required(VERSION 3.15)
project(spectr_dlls LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "MSVC toolchain is required to build these DLLs.")
endif()

# Link the CRT statically (/MT), like the direct cl builds in build_*_dll.bat
# do by default in this toolset. Keeps the DLLs free of VC++ redist imports.
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

# CMake defaults add /DEBUG /OPT:REF /OPT:ICF; the *.bat builds link with plain
# cl defaults (/OPT:NOREF /OPT:NOICF, no PDB). Strip them for identical results.
string(REPLACE "/debug" "" CMAKE_SHARED_LINKER_FLAGS "${CMAKE_SHARED_LINKER_FLAGS}")
string(REPLACE "/DEBUG" "" CMAKE_SHARED_LINKER_FLAGS "${CMAKE_SHARED_LINKER_FLAGS}")
string(REPLACE "/OPT:REF" "/OPT:NOREF" CMAKE_SHARED_LINKER_FLAGS "${CMAKE_SHARED_LINKER_FLAGS}")
string(REPLACE "/OPT:ICF" "/OPT:NOICF" CMAKE_SHARED_LINKER_FLAGS "${CMAKE_SHARED_LINKER_FLAGS}")

# Flags mirror build_capture_dll.bat / build_proc_dll.bat exactly:
# /O2 /EHsc /GL + /LTCG for both targets, /fp:strict is mandatory for
# spectr_proc (bit-exact IEEE float32 parity with the numpy pipeline).

add_library(capture_bridge SHARED capture_bridge.cpp)
target_compile_options(capture_bridge PRIVATE /EHsc /GL)
target_link_options(capture_bridge PRIVATE /LTCG /MACHINE:X64 /MANIFEST:NO)
target_link_libraries(capture_bridge PRIVATE d3d11 dxgi d3dcompiler shcore user32)

add_library(spectr_proc SHARED spectr_proc.cpp spectr_proc_gpu.cpp)
target_compile_options(spectr_proc PRIVATE /EHsc /fp:strict /W3 /GL)
target_link_options(spectr_proc PRIVATE /LTCG /MACHINE:X64 /MANIFEST:NO)
target_link_libraries(spectr_proc PRIVATE d3d11 d3dcompiler dxgi)

# DLLs land in dll\ (where the app loads them from), import libs stay in build tree.
foreach(target capture_bridge spectr_proc)
    set_target_properties(${target} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_CURRENT_SOURCE_DIR}"
        RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_CURRENT_SOURCE_DIR}"
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}/lib"
        LIBRARY_OUTPUT_DIRECTORY_RELEASE "${CMAKE_CURRENT_BINARY_DIR}/lib"
        LIBRARY_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_CURRENT_BINARY_DIR}/lib")
endforeach()
