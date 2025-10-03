import serial
import json
import pandas as pd
import time
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
from queue import Queue
from threading import Thread, Lock
from collections import deque
from tkinter import simpledialog
from serial.tools import list_ports

# 상수 정의
SERIAL_BAUDRATE = 9600
DEFAULT_PORT = 'COM3'
SAMPLE_COUNT = 10
MAX_DATA_COUNT = 20
GRAPH_SIZES = {
    'individual': (4, 3),
    'summary': (6, 3)
}
DIRECTIONS = ['x', 'y', '-x', '-y']
COLORS = {
    'default': 'white',
    'selected': 'lightblue'
}

class LoadCellDataLogger:
    def __init__(self):
        self.setup_initial_values()
        self.setup_gui()
        # GUI 준비 후, 필요 시 포트 설정 다이얼로그 표시
        if hasattr(self, 'pending_port_dialog') and self.pending_port_dialog:
            self.root.after(100, self.show_port_settings)
        
    def setup_initial_values(self):
        """초기 값 설정"""
        self.port = self.load_port()
        self.setup_serial()
        self.load_calibration()
        # 데이터 큐 및 잠금 객체 초기화
        self.data_queue = Queue()
        self.data_lock = Lock()
        self.running = False
        # 데이터 버퍼 크기 제한
        self.max_buffer_size = 1000
        self.data = {f'scale{i}': deque(maxlen=self.max_buffer_size) for i in range(1, 9)}
        self.timestamps = deque(maxlen=self.max_buffer_size)
        self.tare_values = {f'scale{i}': 0.0 for i in range(1, 9)}
        self.direction_mapping = {f'scale{i}': None for i in range(1, 9)}
        self.direction_buttons = {}
        self.data_count = 0

    def setup_serial(self):
        """시리얼 통신 설정"""
        try:
            self.ser = serial.Serial(self.port, SERIAL_BAUDRATE)
        except serial.SerialException as e:
            # GUI 생성 후에 다이얼로그 표시
            self.pending_port_dialog = True
            self.ser = None

    def create_main_frames(self):
        """메인 프레임 생성"""
        # 상단 프레임 (포트, 파일명, 컨트롤)
        self.top_frame = ttk.Frame(self.root)
        self.top_frame.pack(fill='x', padx=10, pady=5)
        
        # 중앙 프레임 (그래프)
        self.middle_frame = ttk.Frame(self.root)
        self.middle_frame.pack(fill='both', expand=True)
        
        # 하단 프레임 (방향 버튼)
        self.bottom_frame = ttk.Frame(self.root)
        self.bottom_frame.pack(fill='x', pady=5)

    def create_control_panel(self):
        """컨트롤 패널 생성"""
        controls = ttk.Frame(self.top_frame)
        controls.pack(fill='x', pady=5)
        
        # PORT 표시 및 설정
        port_frame = ttk.LabelFrame(controls, text="Serial Port")
        port_frame.pack(side='left', padx=5)
        ttk.Label(port_frame, text=f"Current: {self.port}").pack(side='left', padx=5)
        ttk.Button(port_frame, text="Change", 
                  command=self.show_port_settings).pack(side='left', padx=5)

        # 파일명 입력
        file_frame = ttk.LabelFrame(controls, text="File Name")
        file_frame.pack(side='left', padx=5)
        self.filename_var = tk.StringVar(value="data")
        ttk.Entry(file_frame, textvariable=self.filename_var).pack(side='left', padx=5)

        # 컨트롤 버튼
        btn_frame = ttk.Frame(controls)
        btn_frame.pack(side='right', padx=5)
        ttk.Button(btn_frame, text="Tare All", 
                  command=self.tare_all).pack(side='left', padx=2)
        ttk.Button(btn_frame, text="Export Data", 
                  command=self.export_data).pack(side='left', padx=2)
        ttk.Button(btn_frame, text="Start", 
                  command=self.start_collection).pack(side='left', padx=2)

    def update_graphs(self):
        """그래프 업데이트 최적화"""
        try:
            self._update_individual_graphs()
            self._update_summary_graphs()
            
            # 모든 그래프 한번에 업데이트
            for fig in self.figs + [self.x_fig, self.y_fig]:
                fig.canvas.draw_idle()
                
        except Exception as e:
            messagebox.showerror("Graph Error", f"그래프 업데이트 오류: {e}")

    def collect_data(self):
        """데이터 수집 최적화"""
        if not getattr(self, 'ser', None) or not self.ser or not self.ser.is_open:
            messagebox.showerror("Serial Error", "시리얼 포트가 닫혀있습니다.")
            return

        if self.ser.in_waiting:
            try:
                line = self.ser.readline().decode('utf-8').strip()
                self.data_queue.put(line)
            except Exception as e:
                print(f"Collection error: {e}")

    def start_collection(self):
        """데이터 수집 시작"""
        self.running = True
        self.collection_thread = Thread(target=self._collection_loop)
        self.processing_thread = Thread(target=self._processing_loop)
        self.collection_thread.daemon = True
        self.processing_thread.daemon = True
        self.collection_thread.start()
        self.processing_thread.start()

    def _collection_loop(self):
        """데이터 수집 루프"""
        while self.running:
            if getattr(self, 'ser', None) and self.ser and self.ser.is_open and self.ser.in_waiting:
                try:
                    line = self.ser.readline().decode('utf-8').strip()
                    self.data_queue.put(line)
                except Exception as e:
                    print(f"Collection error: {e}")
            time.sleep(0.001)  # CPU 부하 감소

    def _processing_loop(self):
        """데이터 처리 루프"""
        while self.running:
            try:
                if not self.data_queue.empty():
                    line = self.data_queue.get()
                    self._process_data(line)
                    self.data_queue.task_done()
            except Exception as e:
                print(f"Processing error: {e}")
            time.sleep(0.001)

    def _process_data(self, line):
        """데이터 처리"""
        scale_name, raw_value = self.parse_line(line)
        if scale_name and raw_value is not None:
            with self.data_lock:
                final_value = self.process_raw_data(scale_name, raw_value)
                self.data[scale_name].append(final_value)
                if scale_name == 'scale1':
                    self.timestamps.append(datetime.now())
                    self._check_data_limit()

    def process_raw_data(self, scale_name, raw_value):
        """데이터 처리 로직 분리"""
        calibrated = raw_value * self.calibration[scale_name]
        return calibrated - self.tare_values[scale_name]

    def handle_scale1_data(self):
        """scale1 데이터 처리 로직 분리"""
        self.timestamps.append(datetime.now())
        self.data_count += 1
        
        if self.data_count >= MAX_DATA_COUNT:
            self.save_to_excel()
            self.close()

    def export_data(self):
        """수집된 데이터를 엑셀 파일로 내보내기"""
        try:
            filename = filedialog.asksaveasfilename(
                title="Export Data",
                defaultextension=".xlsx",
                filetypes=[("Excel files", "*.xlsx"), ("All files", "*")]
            )
            
            if filename:
                # 데이터 프레임 생성
                df_data = pd.DataFrame(self.data)
                df_data['timestamp'] = self.timestamps
                
                # 방향 정보 추가
                direction_info = pd.DataFrame([self.direction_mapping])
                
                # 캘리브레이션 정보 추가
                calibration_info = pd.DataFrame([self.calibration])
                
                # Tare 값 정보 추가
                tare_info = pd.DataFrame([self.tare_values])
                
                # Excel 파일로 저장
                with pd.ExcelWriter(filename, engine='openpyxl') as writer:
                    df_data.to_excel(writer, sheet_name='Data', index=False)
                    direction_info.to_excel(writer, sheet_name='Direction Mapping', index=False)
                    calibration_info.to_excel(writer, sheet_name='Calibration', index=False)
                    tare_info.to_excel(writer, sheet_name='Tare Values', index=False)
                
                messagebox.showinfo("Export Successful", 
                                  f"Data exported to:\n{filename}")
                
        except Exception as e:
            messagebox.showerror("Export Error", 
                                f"Failed to export data: {e}")

    def load_port(self):
        """포트 설정 로드"""
        try:
            with open('COMport.json', 'r') as f:
                settings = json.load(f)
                return settings.get('port', DEFAULT_PORT)
        except FileNotFoundError:
            # 사용 가능한 첫 포트 탐색
            ports = list(list_ports.comports())
            return ports[0].device if ports else DEFAULT_PORT

    def save_port(self):
        try:
            with open('COMport.json', 'w') as f:
                json.dump({'port': self.port}, f, indent=2)
        except Exception as e:
            messagebox.showerror("Error", f"포트 저장 실패: {e}")

    def setup_gui(self):
        """GUI 설정"""
        self.root = tk.Tk()
        self.root.title("Load Cell Data Logger")
        self.root.geometry("1200x800")
        
        self.create_main_frames()
        self.create_control_panel()
        self.setup_graphs()

    def show_port_settings(self):
        ports = [p.device for p in list_ports.comports()]
        prompt = "Serial Port (예: COM3 또는 /dev/tty.usbserial-XXXX)"
        initial = self.port if self.port else (ports[0] if ports else '')
        value = simpledialog.askstring("Serial Port", prompt, initialvalue=initial, parent=self.root)
        if value:
            self.port = value.strip()
            self.save_port()
            try:
                if getattr(self, 'ser', None) and self.ser and self.ser.is_open:
                    self.ser.close()
            except Exception:
                pass
            try:
                self.ser = serial.Serial(self.port, SERIAL_BAUDRATE)
                messagebox.showinfo("Serial", f"포트 연결 성공: {self.port}")
            except serial.SerialException as e:
                self.ser = None
                messagebox.showerror("Serial Error", f"포트 연결 실패: {e}")

    def setup_graphs(self):
        """그래프 초기화"""
        self.figs = []
        
        # 개별 로드셀 그래프
        for i in range(1, 9):
            fig, ax = plt.subplots(figsize=GRAPH_SIZES['individual'])
            ax.set_title(f'Scale {i}')
            ax.set_xlabel('Time')
            ax.set_ylabel('Force (N)')
            canvas = FigureCanvasTkAgg(fig, master=self.middle_frame)
            canvas.draw()
            canvas.get_tk_widget().grid(row=(i-1)//4, column=(i-1)%4, padx=5, pady=5)
            self.figs.append(fig)

        # 요약 그래프
        self.x_fig, self.x_ax = plt.subplots(figsize=GRAPH_SIZES['summary'])
        self.x_ax.set_title('X Direction Forces')
        self.y_fig, self.y_ax = plt.subplots(figsize=GRAPH_SIZES['summary'])
        self.y_ax.set_title('Y Direction Forces')

        x_canvas = FigureCanvasTkAgg(self.x_fig, master=self.middle_frame)
        y_canvas = FigureCanvasTkAgg(self.y_fig, master=self.middle_frame)
        x_canvas.draw()
        y_canvas.draw()
        x_canvas.get_tk_widget().grid(row=2, column=0, columnspan=2, padx=5, pady=5)
        y_canvas.get_tk_widget().grid(row=2, column=2, columnspan=2, padx=5, pady=5)

    def _update_individual_graphs(self):
        # 간단한 최신값 라인 플롯 스텁
        for i, fig in enumerate(self.figs, start=1):
            ax = fig.axes[0]
            ax.clear()
            series = np.array(self.data[f'scale{i}'])
            if series.size > 0:
                ax.plot(series[-200:], color='blue')
            ax.set_title(f'Scale {i}')
            ax.set_xlabel('Sample')
            ax.set_ylabel('Force (N)')

    def _update_summary_graphs(self):
        # 스텁: x/y 방향 합산 예시(매핑이 설정된 경우)
        x_total = []
        y_total = []
        for i in range(1, 9):
            dirn = self.direction_mapping.get(f'scale{i}')
            values = np.array(self.data[f'scale{i}'])
            if values.size == 0 or dirn is None:
                continue
            sign = -1 if dirn.startswith('-') else 1
            if 'x' in dirn:
                x_total.append(sign * values)
            if 'y' in dirn:
                y_total.append(sign * values)
        self.x_ax.clear(); self.y_ax.clear()
        if x_total:
            x_sum = np.sum([v[-200:] for v in x_total if v.size > 0], axis=0)
            self.x_ax.plot(x_sum, color='red')
        if y_total:
            y_sum = np.sum([v[-200:] for v in y_total if v.size > 0], axis=0)
            self.y_ax.plot(y_sum, color='green')
        self.x_ax.set_title('X Direction Forces')
        self.y_ax.set_title('Y Direction Forces')

    def tare_all(self):
        with self.data_lock:
            for i in range(1, 9):
                series = self.data[f'scale{i}']
                self.tare_values[f'scale{i}'] = float(series[-1]) if len(series) > 0 else 0.0
        messagebox.showinfo("Tare", "모든 스케일 Tare 적용 완료")

    def parse_line(self, line: str):
        try:
            if ':' not in line:
                return None, None
            name, val = line.split(':', 1)
            name = name.strip()
            if name not in self.data:
                return None, None
            return name, float(val.strip())
        except Exception:
            return None, None

    def _check_data_limit(self):
        # 스텁: 일정 샘플마다 그래프 갱신
        self.update_graphs()

    def load_calibration(self):
        """캘리브레이션 값 로드"""
        try:
            with open('calibration.json', 'r') as f:
                self.calibration = json.load(f)
        except FileNotFoundError:
            self.calibration = {f'scale{i}': 1.0 for i in range(1, 9)}

    def setup_gui(self):
        """GUI 설정"""
        self.root = tk.Tk()
        self.root.title("Load Cell Data Logger")
        self.root.geometry("1200x800")
        
        self.create_main_frames()
        self.create_control_panel()
        self.setup_graphs()

    def run(self):
        """프로그램 실행"""
        try:
            self.root.mainloop()
        finally:
            self.close()

    def close(self):
        """프로그램 종료"""
        self.running = False
        if hasattr(self, 'collection_thread'):
            self.collection_thread.join()
        if hasattr(self, 'processing_thread'):
            self.processing_thread.join()
        if hasattr(self, 'ser') and self.ser and self.ser.is_open:
            self.ser.close()
        self.root.quit()

if __name__ == "__main__":
    try:
        app = LoadCellDataLogger()
        app.run()
    except Exception as e:
        # 치명적 예외는 팝업과 콘솔 모두에 노출
        try:
            messagebox.showerror("Fatal Error", str(e))
        except Exception:
            pass
        raise