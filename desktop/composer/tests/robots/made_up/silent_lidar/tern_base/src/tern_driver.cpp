#include <algorithm>

#include <geometry_msgs/msg/twist.hpp>
#include <nav_msgs/msg/odometry.hpp>
#include <rclcpp/rclcpp.hpp>

class TernDriver : public rclcpp::Node {
 public:
  TernDriver() : Node("tern_driver") {
    max_speed_ = declare_parameter("max_speed", 0.4);
    max_turn_rate_ = declare_parameter("max_turn_rate", 1.2);
    command_timeout_ = declare_parameter("command_timeout", 0.5);
    odometry_ = create_publisher<nav_msgs::msg::Odometry>("/odom", 10);
    command_ = create_subscription<geometry_msgs::msg::Twist>(
        "/cmd_vel", 10, [this](const geometry_msgs::msg::Twist& message) { on_command(message); });
    watchdog_ = create_wall_timer(std::chrono::milliseconds(50), [this]() { stop_when_silent(); });
  }

 private:
  void on_command(const geometry_msgs::msg::Twist& message) {
    last_command_ = now();
    speed_ = std::clamp(message.linear.x, -max_speed_, max_speed_);
    turn_rate_ = std::clamp(message.angular.z, -max_turn_rate_, max_turn_rate_);
  }

  void stop_when_silent() {
    if ((now() - last_command_).seconds() > command_timeout_) {
      speed_ = 0.0;
      turn_rate_ = 0.0;
    }
  }

  double max_speed_, max_turn_rate_, command_timeout_, speed_ = 0.0, turn_rate_ = 0.0;
  rclcpp::Time last_command_{0, 0, RCL_ROS_TIME};
  rclcpp::Publisher<nav_msgs::msg::Odometry>::SharedPtr odometry_;
  rclcpp::Subscription<geometry_msgs::msg::Twist>::SharedPtr command_;
  rclcpp::TimerBase::SharedPtr watchdog_;
};

int main(int argc, char** argv) {
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<TernDriver>());
  rclcpp::shutdown();
}
