# import sys
# import logging
# import time
# import threading
# from typing import Optional

# # --- 模拟日志和异常 ---
# logging.basicConfig(level=logging.INFO, format='[Mock ROS] %(message)s')

# class ROSException(Exception):
#     pass

# class ROSInterruptException(Exception):
#     pass

# _is_shutting_down = False
# _mock_topics = {
#     '/camera/image_raw': 'sensor_msgs/Image',
#     '/xv_sdk/xv_dev/slam/visual_pose': 'geometry_msgs/PoseStamped',
# }

# # --- 模拟 rospy 核心函数 ---
# def init_node(name, anonymous=False, disable_signals=False):
#     logging.info(f"Initialized mock ROS node: {name}")

# def get_published_topics():
#     logging.info("Simulating get_published_topics().")
#     return list(_mock_topics.items())

# def spin():
#     logging.info("Mock rospy.spin() called. Backend service is running (in mock mode).")
#     try:
#         while not _is_shutting_down:
#             time.sleep(1)
#     except KeyboardInterrupt:
#         logging.info("Received KeyboardInterrupt, shutting down mock ROS.")
#         set_shutdown_flag()

# def is_shutdown():
#     return _is_shutting_down

# def set_shutdown_flag():
#     global _is_shutting_down
#     _is_shutting_down = True
#     logging.info("Mock ROS shutdown flag is set.")

# # --- 模拟 rospy 通信类 ---
# class Publisher:
#     def __init__(self, topic, message_type, queue_size=10):
#         self.topic = topic
#         self.message_type = message_type
#         logging.info(f"Initialized mock publisher for topic '{self.topic}' with type {self.message_type.__name__}")

#     def publish(self, message):
#         logging.info(f"Published mock message to topic '{self.topic}': {message}")

# class Subscriber:
#     def __init__(self, topic, message_type, callback, queue_size=1):
#         self.topic = topic
#         self.message_type = message_type
#         self.callback = callback
#         self.queue_size = queue_size
#         logging.info(f"Initialized mock subscriber for topic '{self.topic}' with type {self.message_type.__name__}")
#         # 在模拟模式下，不实际调用回调，只是记录
        
# # --- 模拟 ROS 消息类型 ---
# # 你需要确保你的代码中能找到这些消息，所以我们在模拟库中也定义它们
# class Image:
#     def __init__(self, height=480, width=640, encoding='rgb8', data=b'\x00'):
#         self.height = height
#         self.width = width
#         self.encoding = encoding
#         self.data = data
#         self.header = None # 你代码中没用到，但为了完整性可以加上

# class Pose:
#     def __init__(self, x=0, y=0, z=0, ox=0, oy=0, oz=0, ow=1):
#         self.position = Position(x, y, z)
#         self.orientation = Orientation(ox, oy, oz, ow)

# class Position:
#     def __init__(self, x, y, z):
#         self.x = x
#         self.y = y
#         self.z = z

# class Orientation:
#     def __init__(self, x, y, z, w):
#         self.x = x
#         self.y = y
#         self.z = z
#         self.w = w

# class PoseStamped:
#     def __init__(self):
#         self.pose = Pose()
#         self.header = None # 同上

# # 为 `rospy` 模块创建一个假的消息子模块
# class mock_msgs:
#     class msg:
#         class Image(Image):
#             pass
#         class PoseStamped(PoseStamped):
#             pass

# sys.modules['rospy.exceptions'] = __import__(__name__)
# sys.modules['sensor_msgs.msg'] = mock_msgs.msg
# sys.modules['geometry_msgs.msg'] = mock_msgs.msg

# # 为了更接近真实行为，将主要的类和函数添加到当前模块的命名空间中
# __all__ = ['init_node', 'Publisher', 'Subscriber', 'get_published_topics', 'is_shutdown', 'spin', 'ROSException', 'ROSInterruptException', 'set_shutdown_flag', 'Image', 'PoseStamped']