import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image


class DownCamera(Node):
    def __init__(self):
        super().__init__("down_camera")
        self.image_pub = self.create_publisher(Image, "/down_camera/image_raw", 5)
        self.camera = cv2.VideoCapture(0)
        self.create_timer(1 / 20, self.send)

    def send(self):
        good, picture = self.camera.read()
        if not good:
            return
        gray = cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY)
        message = Image()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = "down_camera_link"
        message.height, message.width = gray.shape
        message.encoding = "mono8"
        message.step = message.width
        message.data = gray.tobytes()
        self.image_pub.publish(message)


def main():
    rclpy.init()
    rclpy.spin(DownCamera())
