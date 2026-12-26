# Builds the ROS 2 messages and services of the shared pages. The files themselves lie next to their pages,
# in contracts/<part>/msg and contracts/<part>/srv, so there is only one copy of each.
cmake_minimum_required(VERSION 3.22)
project(hive_interfaces)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(builtin_interfaces REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(nav_msgs REQUIRED)

get_filename_component(contracts "${CMAKE_CURRENT_SOURCE_DIR}/../.." REALPATH)
file(GLOB found CONFIGURE_DEPENDS "${contracts}/*/msg/*.msg" "${contracts}/*/srv/*.srv")
if(NOT found)
  message(FATAL_ERROR "no .msg or .srv files under ${contracts}; build this package inside the Hive repository")
endif()
foreach(file ${found})
  get_filename_component(name "${file}" NAME)
  get_filename_component(kind "${file}" DIRECTORY)
  get_filename_component(part "${kind}" DIRECTORY)
  get_filename_component(kind "${kind}" NAME)
  list(APPEND interfaces "${part}:${kind}/${name}")
endforeach()

rosidl_generate_interfaces(${PROJECT_NAME} ${interfaces}
  DEPENDENCIES builtin_interfaces geometry_msgs nav_msgs)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
