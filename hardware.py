"""
src/hardware.py — Hardware Controller for Conveyor Defect Alarm (ESP32)
========================================================================

Handles communication between the Python CV defect detection engine and the
ESP32 microcontroller over USB Serial (UART).

Features:
- Instant non-blocking alarm triggers via a persistent background worker queue
- Automatic COM port discovery for CP2102/CH340 USB-UART chips
- Configurable conveyor travel delay (camera-to-ejector distance / belt speed)
- Graceful degradation: runs safely in simulation mode if ESP32 is unplugged
"""

import queue
import time
import threading

try:
    import serial
    import serial.tools.list_ports
    SERIAL_AVAILABLE = True
except ImportError:
    SERIAL_AVAILABLE = False


class ConveyorAlarmController:
    """
    Manages USB Serial communication with the ESP32 buzzer/actuator controller.
    """

    def __init__(self, port: str = "AUTO", baudrate: int = 115200):
        self.port = port
        self.baudrate = baudrate
        self.ser = None
        self._lock = threading.Lock()
        self.is_connected = False
        self._queue: queue.Queue = queue.Queue()
        self._stop_event = threading.Event()
        self._worker_thread = threading.Thread(
            target=self._sender_loop, name="esp32-alarm-sender", daemon=True
        )
        self._worker_thread.start()

        if not SERIAL_AVAILABLE:
            print("[Hardware] WARNING: 'pyserial' library not found. Run: pip install pyserial")
            print("[Hardware] Running in SIMULATION mode (alarms logged to console only).")
            return

        self.connect()

    def _auto_find_port(self) -> str:
        """Scan available serial ports for known ESP32 USB-UART bridges."""
        if not SERIAL_AVAILABLE:
            return None

        ports = serial.tools.list_ports.comports()
        for p in ports:
            desc = p.description.lower()
            # CP2102 (on your board), CH340, FTDI, or generic USB Serial
            if any(k in desc for k in ["cp210", "ch340", "usb serial", "usb-to-uart", "uart", "esp32"]):
                return p.device
        return ports[0].device if ports else None

    def connect(self):
        """Establish serial connection to the ESP32."""
        if not SERIAL_AVAILABLE:
            return

        target_port = self.port
        if target_port == "AUTO":
            target_port = self._auto_find_port()

        if not target_port:
            print("[Hardware] Notice: No ESP32 COM port detected. Running in SIMULATION mode.")
            return

        try:
            self.ser = serial.Serial(
                target_port,
                self.baudrate,
                timeout=0.05,
                write_timeout=0.05,
            )
            time.sleep(1.5)  # Allow ESP32 bootloader to settle after DTR reset
            self.is_connected = True
            print(f"[Hardware] Connected to ESP32 on {target_port} @ {self.baudrate} baud.")
        except Exception as e:
            print(f"[Hardware] Could not open {target_port}: {e}. Running in SIMULATION mode.")
            self.ser = None
            self.is_connected = False

    def _sender_loop(self):
        """Persistent background writer so triggers never wait on thread creation."""
        while not self._stop_event.is_set():
            try:
                cmd = self._queue.get(timeout=0.25)
            except queue.Empty:
                continue
            if cmd is None:
                break
            self._write_command(cmd)

    def _write_command(self, cmd: bytes):
        with self._lock:
            if self.ser and self.ser.is_open:
                try:
                    self.ser.write(cmd)
                    self.ser.flush()
                    print("[Hardware] >> Sent DEFECT trigger ('F') to ESP32")
                except Exception as err:
                    print(f"[Hardware] Serial write error: {err}")
            else:
                print("[Hardware][SIMULATION] >>> BEEP! Defect alarm triggered <<<")

    def trigger_defect_alarm(self, delay_sec: float = 0.0):
        """
        Trigger the buzzer on the ESP32 as fast as possible.

        Args:
            delay_sec: Optional delay in seconds before sounding buzzer (useful
                       when buzzer/ejector is downstream from camera).
        """
        if delay_sec > 0:
            timer = threading.Timer(delay_sec, self._queue.put_nowait, args=(b"F",))
            timer.daemon = True
            timer.start()
        else:
            self._queue.put_nowait(b"F")

    def close(self):
        """Close serial port and stop sender thread cleanly."""
        self._stop_event.set()
        self._queue.put_nowait(None)
        if self._worker_thread.is_alive():
            self._worker_thread.join(timeout=0.5)
        with self._lock:
            if self.ser and self.ser.is_open:
                try:
                    self.ser.close()
                    print("[Hardware] ESP32 connection closed.")
                except Exception:
                    pass
                self.ser = None
                self.is_connected = False
