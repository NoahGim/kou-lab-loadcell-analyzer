import tkinter as tk
from tkinter import ttk, messagebox
from tkinter import simpledialog
import serial
import json
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import time
from threading import Thread, Lock
from queue import Queue
from scipy import stats
import sys
from serial.tools import list_ports

# 상수 정의
SERIAL_BAUDRATE = 9600
DEFAULT_PORT = 'COM3'
SAMPLE_COUNT = 10
GRAVITY = 9.81
GRAM_TO_NEWTON = GRAVITY / 1000
GRAPH_SIZE = (6, 4)
DIALOG_SIZE = "300x100"

class CalibrationProgram:
    def __init__(self):
        self.data_queue = Queue()
        self.data_lock = Lock()
        self.running = False
        self.setup_initial_values()
        self.setup_gui()
        
    def setup_initial_values(self):
        """초기 값 설정"""
        self.port = self.load_port()
        self.points = {'x': [], 'y': []}
        self.current_scale = 'scale1'
        self.load_calibration()
        self.setup_serial()
        self.measurement_in_progress = False
        self.confidence_interval = 0.95  # 95% 신뢰구간

    def setup_serial(self):
        """시리얼 통신 설정"""
        try:
            self.ser = serial.Serial(self.port, SERIAL_BAUDRATE)
        except serial.SerialException:
            # GUI가 생성된 후 포트 설정 다이얼로그 표시를 위해 예외 저장
            self.pending_port_dialog = True
            self.ser = None

    def load_port(self):
        """COMport.json에서 포트 로드. 없으면 OS에 맞춰 기본값 선택."""
        try:
            with open('COMport.json', 'r') as f:
                data = json.load(f)
                return data.get('port', DEFAULT_PORT)
        except FileNotFoundError:
            # macOS에서는 사용 가능한 첫 포트를 기본값으로 시도
            if sys.platform == 'darwin':
                ports = list(list_ports.comports())
                if ports:
                    return ports[0].device
                return '/dev/tty.usbserial-0000'
            return DEFAULT_PORT

    def save_port(self):
        """선택된 포트를 COMport.json에 저장"""
        try:
            with open('COMport.json', 'w') as f:
                json.dump({'port': self.port}, f, indent=2)
        except Exception as e:
            messagebox.showerror("Error", f"포트 저장 실패: {e}")

    def show_port_settings(self):
        """포트 설정 다이얼로그 표시 및 재연결"""
        # 사용 가능한 포트 나열
        ports = [p.device for p in list_ports.comports()]
        prompt = "Serial Port (예: COM3 또는 /dev/tty.usbserial-XXXX)"
        initial = self.port if self.port else (ports[0] if ports else '')
        value = simpledialog.askstring("Serial Port", prompt, initialvalue=initial, parent=self.root)
        if value:
            self.port = value.strip()
            self.save_port()
            # 재연결 시도
            try:
                if hasattr(self, 'ser') and self.ser and self.ser.is_open:
                    self.ser.close()
            except Exception:
                pass
            try:
                self.ser = serial.Serial(self.port, SERIAL_BAUDRATE)
                messagebox.showinfo("Serial", f"포트 연결 성공: {self.port}")
            except serial.SerialException as e:
                self.ser = None
                messagebox.showerror("Serial Error", f"포트 연결 실패: {e}")
            
    def setup_gui(self):
        """GUI 설정"""
        self.root = tk.Tk()
        self.root.title("Load Cell Calibration")
        
        self.create_port_frame()
        self.create_scale_frame()
        self.create_input_frame()
        self.create_button_frame()
        self.setup_graph()
        self.create_result_label()

        # 보류된 포트 설정 다이얼로그가 있다면 표시
        if hasattr(self, 'pending_port_dialog'):
            self.root.after(100, self.show_port_settings)
            
    def create_port_frame(self):
        """포트 설정 프레임 생성"""
        port_frame = ttk.LabelFrame(self.root, text="Serial Port")
        port_frame.pack(pady=5, padx=10, fill='x')
        ttk.Label(port_frame, text=f"Current: {self.port}").pack(side=tk.LEFT, padx=5)
        ttk.Button(port_frame, text="Change Port", 
                  command=self.show_port_settings).pack(side=tk.RIGHT, padx=5)

    def create_scale_frame(self):
        """로드셀 선택 프레임 생성"""
        scale_frame = ttk.LabelFrame(self.root, text="Load Cell Selection")
        scale_frame.pack(pady=5, padx=10, fill='x')
        self.scale_var = tk.StringVar(value=self.current_scale)
        scale_select = ttk.Combobox(scale_frame, textvariable=self.scale_var,
                                  values=[f'scale{i}' for i in range(1, 9)])
        scale_select.pack(padx=5, pady=5, fill='x')
        scale_select.bind('<<ComboboxSelected>>', self.on_scale_change)

    def create_input_frame(self):
        """무게 입력 프레임 생성"""
        input_frame = ttk.LabelFrame(self.root, text="Weight Input")
        input_frame.pack(pady=5, padx=10, fill='x')
        self.weight_var = tk.StringVar()
        ttk.Entry(input_frame, textvariable=self.weight_var).pack(side=tk.LEFT, padx=5, pady=5)
        ttk.Label(input_frame, text="grams").pack(side=tk.LEFT, padx=5, pady=5)

    def create_button_frame(self):
        """버튼 프레임 생성"""
        btn_frame = ttk.Frame(self.root)
        btn_frame.pack(pady=5)
        buttons = [
            ("Collect Data", self.collect_point),
            ("Clear Points", self.clear_points),
            ("Save Calibration", self.save_calibration)
        ]
        for text, command in buttons:
            ttk.Button(btn_frame, text=text, command=command).pack(side=tk.LEFT, padx=5)

    def collect_point(self):
        """데이터 포인트 수집"""
        if self.measurement_in_progress:
            return
            
        try:
            weight = float(self.weight_var.get())
            if weight <= 0:
                raise ValueError("Weight must be positive")
                
            if not getattr(self, 'ser', None) or not self.ser or not self.ser.is_open:
                messagebox.showerror("Serial Error", "시리얼 포트가 연결되지 않았습니다. Change Port로 설정하세요.")
                return

            self.measurement_in_progress = True
            Thread(target=self._collect_point_thread, args=(weight,), daemon=True).start()
            
        except ValueError as e:
            messagebox.showerror("Error", str(e))

    def _collect_point_thread(self, weight):
        """별도 스레드에서 데이터 수집"""
        try:
            force = weight * GRAM_TO_NEWTON
            raw_values = self.collect_raw_data()
            
            if raw_values:
                with self.data_lock:
                    raw_avg = np.mean(raw_values)
                    raw_std = np.std(raw_values)
                    
                    # 이상치 제거 (2 표준편차 벗어난 값)
                    filtered_values = [x for x in raw_values 
                                    if abs(x - raw_avg) <= 2 * raw_std]
                    
                    final_avg = np.mean(filtered_values)
                    self.points['x'].append(final_avg)
                    self.points['y'].append(force)
                    
                    self.root.after(0, self.update_graph_with_statistics)
        finally:
            self.measurement_in_progress = False

    def collect_raw_data(self):
        """raw 데이터 수집 최적화"""
        raw_values = []
        start_time = time.time()
        timeout = start_time + 5
        
        if not getattr(self, 'ser', None) or not self.ser or not self.ser.is_open:
            return []

        self.ser.reset_input_buffer()
        
        while len(raw_values) < SAMPLE_COUNT and time.time() < timeout:
            try:
                if self.ser.in_waiting:
                    line = self.ser.readline().decode('utf-8').strip()
                    if self.current_scale in line:
                        value = float(line.split(':')[1])
                        raw_values.append(value)
            except (ValueError, IndexError, serial.SerialException) as e:
                print(f"Data collection error: {e}")
                continue
                    
        return raw_values if len(raw_values) >= SAMPLE_COUNT/2 else []

    def setup_graph(self):
        self.fig, self.ax = plt.subplots(figsize=(6, 4))
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.root)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True, padx=10, pady=5)
        self.update_graph()

    def update_graph(self):
        """그래프 업데이트"""
        self.ax.clear()
        if self.points['x']:
            self.ax.scatter(self.points['x'], self.points['y'], color='blue', label='Data Points')
            
            if len(self.points['x']) > 1:
                self.plot_regression_line()

        self.ax.set_xlabel('Raw Value')
        self.ax.set_ylabel('Force (N)')
        self.ax.grid(True)
        self.ax.legend()
        self.canvas.draw()

    def plot_regression_line(self):
        """회귀선 플롯"""
        slope, intercept = np.polyfit(self.points['x'], self.points['y'], 1)
        x_range = np.array([min(self.points['x']), max(self.points['x'])])
        self.ax.plot(x_range, slope * x_range + intercept, 'r--', label='Regression Line')
        self.result_var.set(f"Slope: {slope:.6f}")

    def update_graph_with_statistics(self):
        """통계 정보가 포함된 그래프 업데이트"""
        with self.data_lock:
            self.ax.clear()
            if len(self.points['x']) > 1:
                x = np.array(self.points['x'])
                y = np.array(self.points['y'])
                
                # 선형 회귀 분석
                slope, intercept, r_value, p_value, std_err = stats.linregress(x, y)
                
                # 신뢰구간 계산
                y_pred = slope * x + intercept
                n = len(x)
                mean_x = np.mean(x)
                se = std_err * np.sqrt(1/n + (x - mean_x)**2 / np.sum((x - mean_x)**2))
                ci = stats.t.ppf((1 + self.confidence_interval)/2, n-2) * se
                
                # 데이터 플롯
                self.ax.scatter(x, y, color='blue', label='Data Points')
                self.ax.plot(x, y_pred, 'r-', label=f'Fit (R² = {r_value**2:.4f})')
                self.ax.fill_between(x, y_pred - ci, y_pred + ci, color='gray', 
                                   alpha=0.2, label='95% Confidence')
                
                self.result_var.set(
                    f"Slope: {slope:.6f} ± {std_err:.6f}\n"
                    f"R²: {r_value**2:.4f}\n"
                    f"Standard Error: {std_err:.6f}"
                )
            
            self.ax.set_xlabel('Raw Value')
            self.ax.set_ylabel('Force (N)')
            self.ax.grid(True)
            self.ax.legend()
            self.canvas.draw()

    def create_result_label(self):
        """결과 표시 레이블 생성"""
        self.result_var = tk.StringVar()
        result_frame = ttk.LabelFrame(self.root, text="Calibration Results")
        result_frame.pack(pady=5, padx=10, fill='x')
        ttk.Label(result_frame, textvariable=self.result_var).pack(padx=5, pady=5)

    def clear_points(self):
        self.points = {'x': [], 'y': []}
        self.update_graph()

    def load_calibration(self):
        try:
            with open('calibration.json', 'r') as f:
                self.calibration = json.load(f)
        except FileNotFoundError:
            self.calibration = {f'scale{i}': 0 for i in range(1, 9)}
            self.save_calibration()

    def save_calibration(self):
        if len(self.points['x']) > 1:
            slope, _ = np.polyfit(self.points['x'], self.points['y'], 1)
            self.calibration[self.current_scale] = slope
            
            with open('calibration.json', 'w') as f:
                json.dump(self.calibration, f, indent=4)
            print(f"Calibration saved for {self.current_scale}")

    def on_scale_change(self, event=None):
        self.current_scale = self.scale_var.get()
        self.clear_points()

    def run(self):
        """프로그램 실행"""
        try:
            self.root.mainloop()
        finally:
            if hasattr(self, 'ser') and self.ser.is_open:
                self.ser.close()

if __name__ == "__main__":
    program = CalibrationProgram()
    program.run()