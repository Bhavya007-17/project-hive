cmake_minimum_required(VERSION 3.20)
project(mule_bringup NONE)

find_package(ament_cmake REQUIRED)

install(DIRECTORY config launch DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  ament_add_pytest_test(bringup test/test_bringup.py)
  ament_add_pytest_test(zones test/test_zones.py)
  ament_add_pytest_test(command_way test/test_command_way.py TIMEOUT 120)
endif()

ament_package()
