import curses
import uuid
import threading
import time
import sys

class TerminalUI:
    def __init__(self, emulator):
        self.emulator = emulator
        self.width = 80
        self.height = 25
        self.buffer = [[' ' for _ in range(self.width)] for _ in range(self.height)]
        self.stdscr = None
        self.running = False
        
        self.screen_address = str(uuid.uuid4())
        self.gpu_address = str(uuid.uuid4())
        
        self.emulator.register_component("screen", self.screen_address, self.get_screen_methods())
        self.emulator.register_component("gpu", self.gpu_address, self.get_gpu_methods())

    def start(self):
        self.running = True
        try:
            # Check if we have a real terminal
            if sys.stdout.isatty():
                curses.wrapper(self._run_curses)
            else:
                self.emulator.logger.info("No TTY available, running UI in headless mode")
                while self.running:
                    time.sleep(0.1)
        except Exception as e:
            self.emulator.logger.error(f"Failed to start UI: {e}")
            # Fallback for headless environments (like tests)
            while self.running:
                time.sleep(0.1)

    def stop(self):
        self.running = False

    def _run_curses(self, stdscr):
        self.stdscr = stdscr
        curses.curs_set(0) # Hide cursor
        stdscr.nodelay(True)
        curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)
        
        while self.running:
            self.draw()
            self._handle_input()
            time.sleep(0.05)

    def draw(self):
        if not self.stdscr: return
        try:
            for y in range(self.height):
                row_str = "".join(self.buffer[y])
                # Ensure we don't write outside the screen if terminal is too small
                max_y, max_x = self.stdscr.getmaxyx()
                if y < max_y:
                    self.stdscr.addstr(y, 0, row_str[:max_x-1])
            self.stdscr.refresh()
        except Exception as e:
            pass # Ignore curses drawing errors on resize

    def _handle_input(self):
        if not self.stdscr: return
        key = self.stdscr.getch()
        if key == -1:
            return
            
        if key == curses.KEY_MOUSE:
            try:
                _, x, y, _, bstate = curses.getmouse()
                # OpenComputers mouse coordinates are 1-indexed
                if bstate & curses.BUTTON1_CLICKED or bstate & curses.BUTTON1_PRESSED:
                    self.emulator.push_signal("touch", self.screen_address, x + 1, y + 1, 0, "player")
                elif bstate & curses.BUTTON1_RELEASED:
                    self.emulator.push_signal("drop", self.screen_address, x + 1, y + 1, 0, "player")
            except Exception:
                pass
        else:
            # Simple keyboard mapping (very basic)
            # OpenComputers key_down signal: name, address, char, code, player
            char = chr(key) if 32 <= key <= 126 else ""
            self.emulator.push_signal("key_down", self.screen_address, char, key, "player")
            self.emulator.push_signal("key_up", self.screen_address, char, key, "player")

    # ---- GPU Methods ----
    def gpu_bind(self, address):
        if address == self.screen_address:
            return True
        return False, "invalid address"

    def gpu_set(self, x, y, value):
        # OpenComputers coordinates are 1-based
        x = int(x) - 1
        y = int(y) - 1
        
        if not isinstance(value, str):
            value = str(value)
            
        if y >= 0 and y < self.height:
            for i, char in enumerate(value):
                if x + i >= 0 and x + i < self.width:
                    self.buffer[y][x + i] = char
        return True

    def gpu_get(self, x, y):
        x = int(x) - 1
        y = int(y) - 1
        if 0 <= y < self.height and 0 <= x < self.width:
            return self.buffer[y][x]
        return " "

    def gpu_getResolution(self):
        return self.width, self.height

    def gpu_maxResolution(self):
        return 160, 50

    def gpu_setResolution(self, width, height):
        self.width = min(int(width), 160)
        self.height = min(int(height), 50)
        self.buffer = [[' ' for _ in range(self.width)] for _ in range(self.height)]
        return True

    def gpu_fill(self, x, y, width, height, char):
        x = int(x) - 1
        y = int(y) - 1
        width = int(width)
        height = int(height)
        
        if not char:
            char = " "
        else:
            char = str(char)[0]
            
        for i in range(height):
            for j in range(width):
                cy = y + i
                cx = x + j
                if 0 <= cy < self.height and 0 <= cx < self.width:
                    self.buffer[cy][cx] = char
        return True

    # Stubs for colors
    def gpu_setBackground(self, color):
        return color

    def gpu_setForeground(self, color):
        return color

    def get_gpu_methods(self):
        return {
            "bind": self.gpu_bind,
            "set": self.gpu_set,
            "get": self.gpu_get,
            "getResolution": self.gpu_getResolution,
            "maxResolution": self.gpu_maxResolution,
            "setResolution": self.gpu_setResolution,
            "fill": self.gpu_fill,
            "setBackground": self.gpu_setBackground,
            "setForeground": self.gpu_setForeground
        }

    # ---- Screen Methods ----
    def screen_isOn(self):
        return True

    def screen_turnOn(self):
        return True

    def screen_turnOff(self):
        return True

    def get_screen_methods(self):
        return {
            "isOn": self.screen_isOn,
            "turnOn": self.screen_turnOn,
            "turnOff": self.screen_turnOff
        }
