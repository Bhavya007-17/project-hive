#include <geometry_msgs/msg/twist.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <rclcpp/rclcpp.hpp>

class BunkerBase : public rclcpp::Node {
 public:
  BunkerBase() : Node("bunker_base_node") {
    wheel_radius_ = declare_parameter("wheel_radius", 0.047);
    track_ = declare_parameter("track", 0.31);
    odometry_ = create_publisher<nav_msgs::msg::Odometry>("/odom", 10);
    command_ = create_subscription<geometry_msgs::msg::Twist>(
        "/cmd_vel", 10, [this](const geometry_msgs::msg::Twist& message) { drive(message); });
  }

 private:
  // Whatever comes in goes to the wheels, and the last command stays until the next one.
  void drive(const geometry_msgs::msg::Twist& message) {
    left_radps_ = (message.linear.x - message.angular.z * track_ / 2) / wheel_radius_;
    right_radps_ = (message.linear.x + message.angular.z * track_ / 2) / wheel_radius_;
  }

  double wheel_radius_, track_, left_radps_ = 0.0, right_radps_ = 0.0;
  rclcpp::Publisher<nav_msgs::msg::Odometry>::SharedPtr odometry_;
  rclcpp::Subscription<geometry_msgs::msg::Twist>::SharedPtr command_;
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<BunkerBase>());
  rclcpp::shutdown();
}
