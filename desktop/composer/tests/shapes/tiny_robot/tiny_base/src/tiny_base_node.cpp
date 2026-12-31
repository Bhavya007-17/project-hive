#include <geometry_msgs/msg/twist.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <rclcpp/rclcpp.hpp>

class TinyBase : public rclcpp::Node {
 public:
  TinyBase() : Node("tiny_base") {
    declare_parameter("max_speed", 0.3);
    declare_parameter("command_timeout", 0.5);
    odom_topic_ = declare_parameter<std::string>("odom_topic");
    command_ = create_subscription<geometry_msgs::msg::Twist>(
        "/cmd_vel", 10, [this](const geometry_msgs::msg::Twist& message) { drive(message); });
    odometry_ = create_publisher<nav_msgs::msg::Odometry>(odom_topic_, 10);
  }
};
