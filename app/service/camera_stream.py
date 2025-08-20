import rospy
from sensor_msgs.msg import Image

class CameraStream:
    """订阅一个 ROS Image 话题，缓存最新帧（BGR）"""
    def __init__(self, idx: int, topic: str):
        self.idx   = idx
        self.topic = topic
        self._frm  = None
        self._lock = threading.Lock()
        self.sub   = rospy.Subscriber(topic, Image, self.on_img, queue_size=1)

    def on_img(self, msg: Image):
        try:
            data = np.frombuffer(msg.data, np.uint8)
            if msg.encoding in ('bgr8', 'rgb8'):
                img = data.reshape(msg.height, msg.width, 3)
                if msg.encoding == 'rgb8':
                    img = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
            else:
                gray = data.reshape(msg.height, msg.width)
                img  = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
            with self._lock:
                self._frm = img
        except Exception as e:
            # 打印一次错误即可，避免刷屏
            print(f"[Camera{self.idx}] 解码失败: {e}")

    def frame(self) -> Optional[np.ndarray]:
        with self._lock:
            return None if self._frm is None else self._frm.copy()
