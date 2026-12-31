import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import CameraInfo, Image


class CameraNode(Node):
    def __init__(self):
        super().__init__("camera")
        self.image_pub = self.create_publisher(Image, "/wrist_camera/image_raw", 10)
        self.info_pub = self.create_publisher(CameraInfo, "/wrist_camera/camera_info", 10)
        self.camera = cv2.VideoCapture(0)
        self.create_timer(1 / 15, self.send)

    def send(self):
        good, picture = self.camera.read()
        if not good:
            return
        message = Image()
        message.header.stamp = self.get_clock().now().to_msg()
        message.header.frame_id = "camera_color_frame"
        message.height, message.width = picture.shape[:2]
        message.encoding = "bgr8"
        message.step = 3 * message.width
        message.data = picture.tobytes()
        self.image_pub.publish(message)
        self.info_pub.publish(CameraInfo(header=message.header, height=message.height, width=message.width))


def main():
    rclpy.init()
    rclpy.spin(CameraNode())
