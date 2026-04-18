import cv2
import time
import os
import threading
os.environ["KMP_DUPLICATE_LIB_OK"] = "TRUE"
from ultralytics import YOLO


# 缓存配置...
project_root = os.path.abspath(os.path.dirname(__file__) if '__file__' in locals() else os.getcwd())


class Monitor:
    def __init__(self, show_preview=True, on_alert_callback=None):
        # 加载模型
        model_path = os.path.join(project_root, 'yolov8n.pt')
        if not os.path.exists(model_path):
             pass
        self.model = YOLO(model_path).to('cuda')
        
        # 加载 Pose 模型用于更强的人体与人脸特征检测
        # yolov8n-pose.pt 包含 'person' 类和 17 个关键点 (鼻子, 眼睛, 耳朵等)
        pose_model_path = os.path.join(project_root, 'yolov8n-pose.pt')
        self.pose_model = YOLO(pose_model_path).to('cuda')
        
        self.cap = None
        self.show_preview = show_preview
        self.running = False
        self.on_alert_callback = on_alert_callback # 回调函数：用于向 Main 主动发送信号
        
        # 状态变量
        self.sitting_duration = 0  # 累计久坐分钟数
        self.sitting_start_time = time.time() # 久坐开始时间
        self.last_present_time = time.time()  # 最后一次检测到人的时间
        self.last_drink_time = time.time() # 初始化为当前时间
        self.is_present = False
        self.is_drinking = False
        
        # 性能与鲁棒性优化参数
        self.process_interval = 0.2  # 提升到 5 FPS，防漏掉喝水动作
        
        # 弹窗报警状态
        self.needs_drink_alert = False
        self.needs_sit_alert = False
        self.drink_alert_interval = 30  # 分钟，多久没喝水提醒一次
        self.sit_alert_interval = 40    # 分钟，坐多久提醒一次
        self.last_sit_alert_duration = 0 # 记录上次提醒时的久坐时长，避免重复提醒
        
        # COCO 数据集类别索引：39是瓶子，41是杯子，45是碗(不锈钢杯子经常被认成碗)
        # 人体(0) 现在由 pose_model 处理
        self.target_classes = [39, 41, 45]
        
        # 线程控制
        self.monitor_thread = None

    def start(self):
        if self.running:
            return
        self.running = True
        self.cap = cv2.VideoCapture(0)
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()
        print("增强监控启动：支持久坐提醒与喝水检测 (后台运行)...")

    def stop(self):
        self.running = False
        if self.monitor_thread and self.monitor_thread.is_alive():
            self.monitor_thread.join(timeout=1.0)
        if self.cap:
            self.cap.release()
        cv2.destroyAllWindows()

    def _monitor_loop(self):
        last_process_time = 0
        
        # 缓存上一帧的显示信息，用于在跳过处理的帧上保持显示
        last_status_color = (128, 128, 128)
        last_status_text = ""
        last_debug_text_1 = ""
        last_debug_text_2 = ""
        last_drinking_detected = False
        last_bboxes = [] # 缓存检测框 (type, x1, y1, x2, y2, conf)
        
        while self.running:
            ret, frame = self.cap.read()
            if not ret: 
                break

            current_time = time.time()
            
            # 控制帧率，降低性能占用 (保持 5 FPS 推理)
            if current_time - last_process_time < self.process_interval:
                if self.show_preview:
                    # 在跳过推理的帧上，直接绘制上一帧缓存的信息，防止闪烁
                    cv2.circle(frame, (30, 30), 10, last_status_color, -1)
                    cv2.putText(frame, last_status_text, (60, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, last_status_color, 2)
                    cv2.putText(frame, last_debug_text_1, (30, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
                    cv2.putText(frame, last_debug_text_2, (30, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
                    
                    if last_drinking_detected:
                        cv2.putText(frame, "DRINKING DETECTED", (50, 150), cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
                        
                    for bbox in last_bboxes:
                        b_type, x1, y1, x2, y2, conf = bbox
                        if b_type == 'FACE':
                            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
                            cv2.putText(frame, "FACE", (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                        elif b_type == 'PERSON':
                            cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 255, 0), 2)
                            cv2.putText(frame, f"PERSON {conf:.2f}", (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 2)
                        elif b_type == 'CUP':
                            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 255), 2)
                            cv2.putText(frame, f"CUP/BOWL {conf:.2f}", (x1, y1-10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 2)

                    cv2.imshow("H.E.N.D. Advanced Monitor", frame)
                    if cv2.waitKey(1) & 0xFF == ord('q'):
                        self.running = False
                        break
                continue
                
            last_process_time = current_time

            # 每次正式推理前，清空缓存的框
            current_bboxes = []

            found_face = False
            found_body = False
            found_container = False

            # 1. Pose 推理 (检测人体 + 面部关键点)
            # 使用 yolov8n-pose.pt，conf=0.5 过滤低质量姿态
            # 这比 Haar Cascade 更鲁棒，能检测侧脸 (只要有鼻子/眼睛/耳朵可见)
            pose_results = self.pose_model.predict(source=frame, device='cuda', classes=[0], conf=0.5, verbose=False)
            
            if pose_results and len(pose_results) > 0:
                res = pose_results[0]
                if res.boxes:
                    for i, box in enumerate(res.boxes):
                        # 人体检测
                        conf = float(box.conf[0])
                        if conf > 0.7: 
                            found_body = True
                            bx1, by1, bx2, by2 = map(int, box.xyxy[0].cpu().numpy())
                            current_bboxes.append(('PERSON', bx1, by1, bx2, by2, conf))
                            
                            # 面部关键点检测
                            # keypoints 索引: 0:鼻子, 1:左眼, 2:右眼, 3:左耳, 4:右耳
                            if res.keypoints is not None and res.keypoints.conf is not None:
                                kpts_conf = res.keypoints.conf[i].cpu().numpy()
                                kpts_xy = res.keypoints.xy[i].cpu().numpy()
                                
                                # 检查 0-4 (五官) 是否有可见的
                                # 只要有一个五官点置信度 > 0.5，就认为检测到了脸（哪怕是侧脸）
                                face_indices = [0, 1, 2, 3, 4]
                                visible_indices = [idx for idx in face_indices if kpts_conf[idx] > 0.5]
                                
                                if len(visible_indices) > 0:
                                    found_face = True
                                    
                                    # 计算 Face BBox 用于显示 (基于可见关键点的范围 + padding)
                                    visible_pts = kpts_xy[visible_indices]
                                    if len(visible_pts) > 0:
                                        min_x, min_y = visible_pts.min(axis=0)
                                        max_x, max_y = visible_pts.max(axis=0)
                                        pad = 30
                                        fx1 = max(0, int(min_x) - pad)
                                        fy1 = max(0, int(min_y) - pad)
                                        fx2 = min(frame.shape[1], int(max_x) + pad)
                                        fy2 = min(frame.shape[0], int(max_y) + pad)
                                        
                                        face_conf = float(kpts_conf[visible_indices].max())
                                        current_bboxes.append(('FACE', fx1, fy1, fx2, fy2, face_conf))

            # 2. Object 推理 (杯子/碗)
            obj_results = self.model.predict(source=frame, device='cuda', classes=self.target_classes, conf=0.25, verbose=False)
            
            if obj_results and len(obj_results) > 0:
                for box in obj_results[0].boxes:
                    cls = int(box.cls[0])
                    conf = float(box.conf[0])
                    if cls in [39, 41, 45]:
                        found_container = True
                        bx1, by1, bx2, by2 = map(int, box.xyxy[0].cpu().numpy())
                        current_bboxes.append(('CUP', bx1, by1, bx2, by2, conf))

            # 更新缓存的框
            last_bboxes = current_bboxes

            # 逻辑判断：必须同时检测到【人脸】和【人体】，才算在座位上 (双重保险防误判)
            found_person_strict = found_face and found_body

            # 逻辑判断：喝水检测 (只要识别到杯子就算喝水，因为杯子放在视野外，拿过来就是喝水)
            if found_container:
                if not self.is_drinking:
                    print(f"[Monitor] 检测到喝水动作 -> 触发【喝水状态】信号")
                self.is_drinking = True
                self.last_drink_time = current_time
                self.needs_drink_alert = False # 喝水后清除报警
                last_drinking_detected = True
                if self.show_preview:
                    cv2.putText(frame, "DRINKING DETECTED", (50, 150),
                                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 255), 2)
            else:
                self.is_drinking = False
                last_drinking_detected = False

            # 逻辑判断：基于真实时间的久坐检测 (替代之前的帧数统计)
            if found_person_strict:
                self.last_present_time = current_time
                self.is_present = True
            else:
                self.is_present = False

            absence_duration = current_time - self.last_present_time

            # 如果离开超过 15 秒，重置久坐
            if absence_duration >= 15.0:
                if self.sitting_duration > 0:
                    print(f"[Monitor] 连续离座15秒 -> 触发【久坐重置】信号")
                self.sitting_start_time = current_time # 重置开始时间
                self.sitting_duration = 0
                self.last_sit_alert_duration = 0
                self.needs_sit_alert = False
            else:
                # 更新连续久坐分钟数
                self.sitting_duration = int((current_time - self.sitting_start_time) / 60)

            # 判断是否需要报警
            drink_interval = (current_time - self.last_drink_time) / 60
            if drink_interval >= self.drink_alert_interval:
                if not self.needs_drink_alert:
                    self.needs_drink_alert = True
                    # 主动推送喝水报警信号
                    if self.on_alert_callback:
                        self.on_alert_callback("drink", drink_interval)
                
            if self.sitting_duration >= self.sit_alert_interval and (self.sitting_duration - self.last_sit_alert_duration >= 5):
                # 超过45分钟，并且距离上次提醒又过了5分钟（如果一直没起身）
                if not self.needs_sit_alert:
                    self.needs_sit_alert = True
                    self.last_sit_alert_duration = self.sitting_duration
                    # 主动推送久坐报警信号
                    if self.on_alert_callback:
                        self.on_alert_callback("sit", self.sitting_duration)

            # UI 显示逻辑
            status_color = (0, 255, 0) if self.is_present else (128, 128, 128)
            status_text = f"SIT: {self.sitting_duration}m | DRINK: {drink_interval:.1f}m ago"
            
            # 调试信息显示
            debug_text_1 = f"Present: {self.is_present} | Absence: {absence_duration:.1f}s / 15s"
            debug_text_2 = f"Sitting Time: {(current_time - self.sitting_start_time):.1f}s"

            if self.needs_sit_alert or self.needs_drink_alert:
                status_color = (0, 0, 255)

            # 更新缓存，供非推理帧使用
            last_status_color = status_color
            last_status_text = status_text
            last_debug_text_1 = debug_text_1
            last_debug_text_2 = debug_text_2

            if self.show_preview:
                cv2.circle(frame, (30, 30), 10, status_color, -1)
                cv2.putText(frame, status_text, (60, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, status_color, 2)
                
                # 显示额外的调试信息
                cv2.putText(frame, debug_text_1, (30, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
                cv2.putText(frame, debug_text_2, (30, 110), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)

                cv2.imshow("H.E.N.D. Advanced Monitor", frame)
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    self.running = False
                    break
        
        self.stop()

    def clear_alerts(self):
        """清除前端弹窗的报警状态"""
        if self.needs_drink_alert:
            self.last_drink_time = time.time() # 假装喝了水，重置计时
            self.needs_drink_alert = False
        if self.needs_sit_alert:
            self.needs_sit_alert = False

    def get_status(self):
        """
        API 接口：获取当前监控状态
        返回：
        - sitting_duration: 久坐时长（分钟）
        - last_drink_interval: 距离上次喝水的时间（分钟）
        - is_drinking: 是否正在喝水
        - is_present: 是否在座位上
        - needs_drink_alert: 是否需要喝水弹窗
        - needs_sit_alert: 是否需要久坐弹窗
        """
        current_time = time.time()
        drink_interval = (current_time - self.last_drink_time) / 60
        
        return {
            "sitting_duration": self.sitting_duration,
            "last_drink_interval": round(drink_interval, 1),
            "is_drinking": self.is_drinking,
            "is_present": self.is_present,
            "needs_drink_alert": self.needs_drink_alert,
            "needs_sit_alert": self.needs_sit_alert
        }

if __name__ == "__main__":
    print(">>> 正在启动独立调试模式...")
    print(">>> 将模拟 Main 程序的轮询机制，并显示信号传输。")
    monitor = Monitor(show_preview=True)
    monitor.start()
    
    # 模拟主程序运行，并偶尔查询状态
    last_status = None
    try:
        while monitor.running:
            time.sleep(1) # 提高轮询频率到 1秒，更实时
            status = monitor.get_status()
            
            # 格式化输出，仅当状态有重要变化或每隔几秒输出一次
            current_time_str = time.strftime("%H:%M:%S", time.localtime())
            
            # 模拟 Main 的判断逻辑
            alert_msg = ""
            if status['needs_drink_alert']:
                alert_msg += " [ALERT: DRINK]"
            if status['needs_sit_alert']:
                alert_msg += " [ALERT: SIT]"
                
            # 构建简报
            report = (f"[{current_time_str}] "
                      f"Sit: {status['sitting_duration']}m | "
                      f"Drink: {status['last_drink_interval']}m | "
                      f"Present: {status['is_present']} | "
                      f"Drinking: {status['is_drinking']}")
            
            if alert_msg:
                report += f" >>> 发送信号给 Main: {alert_msg}"
                print(f"\033[91m{report}\033[0m") # 红色高亮报警
            elif status['is_drinking']:
                print(f"\033[92m{report} >>> 正在喝水...\033[0m") # 绿色高亮
            else:
                print(report)
                
    except KeyboardInterrupt:
        monitor.stop()
        print(">>> 监控已停止。")
