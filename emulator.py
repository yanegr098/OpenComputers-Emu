import lupa
from lupa import LuaRuntime
import time
import logging
from fs_component import FilesystemComponent
from screen_gpu import TerminalUI
import threading
import uuid


class OpenComputersEmulator:
    def __init__(self, verbose=False):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.components = {}
        self.events = []
        
        # Setup logging
        self.logger = logging.getLogger("OCEmulator")
        self.logger.setLevel(logging.DEBUG if verbose else logging.INFO)
        fh = logging.FileHandler('emulator.log')
        fh.setLevel(logging.DEBUG)
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        fh.setFormatter(formatter)
        self.logger.addHandler(fh)
        

        self.setup_environment()
        
        # Register default filesystem
        self.fs = FilesystemComponent("./drive")
        fs_addr = str(uuid.uuid4())
        self.register_component("filesystem", fs_addr, self.fs.get_methods())
        self.lua.globals().computer.tmpAddress = fs_addr

        # Register Terminal UI (GPU & Screen)
        self.ui = TerminalUI(self)

    def register_component(self, name, address, methods):
        """Register a mock component"""
        self.components[address] = {
            "type": name,
            "methods": methods
        }
        self.logger.debug(f"Registered component {name} at {address}")

    def push_signal(self, name, *args):
        """Push a signal onto the event queue"""
        self.events.append((name, *args))
        self.logger.debug(f"Pushed signal: {name} {args}")

    def pull_signal(self, timeout=None):
        """Pull a signal from the event queue. Blocking operation up to timeout."""
        start_time = time.time()
        while True:
            if self.events:
                event = self.events.pop(0)
                self.logger.debug(f"Pulled signal: {event}")
                return event
            if timeout is not None and (time.time() - start_time) >= timeout:
                return None
            time.sleep(0.01)

    def _lua_computer_pullSignal(self, timeout=None):
        """Lua-facing computer.pullSignal"""
        res = self.pull_signal(timeout)
        if res:
            return res
        return None

    def _lua_computer_pushSignal(self, name, *args):
        """Lua-facing computer.pushSignal"""
        self.push_signal(name, *args)
        return True

    def _lua_computer_uptime(self):
        """Lua-facing computer.uptime"""
        return time.time() - self.start_time

    def _lua_component_list(self, filter_str=None, exact=False):
        """Lua-facing component.list"""
        matches = []
        for addr, comp in self.components.items():
            if not filter_str or (exact and comp["type"] == filter_str) or (not exact and filter_str in comp["type"]):
                matches.append((addr, comp["type"]))

        def iterator(*args):
            if matches:
                return matches.pop(0)
            return None

        return iterator

    def _lua_component_invoke(self, address, method, *args):
        """Lua-facing component.invoke"""
        if address in self.components:
            comp = self.components[address]
            if method in comp["methods"]:
                try:
                    result = comp["methods"][method](*args)
                    if result is None:
                        return True
                    if isinstance(result, tuple):
                        return (True, *result)
                    return True, result
                except Exception as e:
                    self.logger.error(f"Error invoking {address}.{method}: {e}")
                    return False, str(e)
            else:
                return False, "no such method"
        return False, "no such component"

    def _lua_component_methods(self, address):
        """Lua-facing component.methods"""
        if address in self.components:
            res = self.lua.table()
            for method in self.components[address]["methods"]:
                res[method] = True # simplified, usually returns details
            return res
        return None

    def _lua_component_type(self, address):
        """Lua-facing component.type"""
        if address in self.components:
            return self.components[address]["type"]
        return None

    def _lua_component_proxy(self, address):
        """Lua-facing component.proxy"""
        if address not in self.components:
            return None

        comp_type = self.components[address]["type"]
        methods = self.components[address]["methods"]

        proxy = self.lua.table()
        proxy.address = address
        proxy.type = comp_type

        def make_method(m_name):
            def wrapper(*args):
                res = self._lua_component_invoke(address, m_name, *args)
                # res is always a tuple from _lua_component_invoke? No!
                # Wait, _lua_component_invoke returns:
                # `return True` -> res is True
                # `return (True, *result)` -> res is tuple
                # `return True, result` -> res is tuple
                # `return False, str(e)` -> res is tuple

                # So if res is True:
                if res is True:
                    return None
                if res is False:
                    return (None, "unknown error")

                if isinstance(res, tuple):
                    if res[0] is True:
                        if len(res) == 1:
                            return None
                        elif len(res) == 2:
                            return res[1]
                        else:
                            return res[1:]
                    else:
                        # res[0] is False, return nil, error
                        return (None, res[1]) if len(res) > 1 else None
                return res
            return wrapper

        for m in methods:
            proxy[m] = make_method(m)

        return proxy

    def setup_environment(self):
        self.start_time = time.time()
        
        # We need to expose 'computer' and 'component' APIs globally 
        # or inject them via a boot script.
        # A common OpenComputers boot process involves a basic EEPROM that loads the OS.
        # Let's provide the basic 'computer' and 'component' objects as globals first.
        
        computer_table = self.lua.table()
        computer_table.pullSignal = self._lua_computer_pullSignal
        computer_table.pushSignal = self._lua_computer_pushSignal
        computer_table.uptime = self._lua_computer_uptime
        # address, tmpAddress, freeMemory, totalMemory, energy, maxEnergy etc. could be added
        
        component_table = self.lua.table()
        component_table.list = self._lua_component_list
        component_table.invoke = self._lua_component_invoke
        component_table.methods = self._lua_component_methods
        component_table.type = self._lua_component_type
        component_table.proxy = self._lua_component_proxy
        
        self.lua.globals().computer = computer_table
        self.lua.globals().component = component_table

    def execute_file(self, filepath):
        try:
            with open(filepath, 'r') as f:
                code = f.read()
            self.logger.info(f"Executing {filepath}")
            return self.lua.execute(code)
        except Exception as e:
            self.logger.error(f"Failed to execute file {filepath}: {e}")
            raise e

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="OpenComputers Emulator")
    parser.add_argument('script', nargs='?', default='init.lua', help='Script to run')
    parser.add_argument('--verbose', action='store_true', help='Enable verbose logging')
    args = parser.parse_args()

    emulator = OpenComputersEmulator(verbose=args.verbose)
    # create a dummy init.lua if it doesn't exist just for testing
    import os
    if not os.path.exists(args.script) and args.script == 'init.lua':
        with open('init.lua', 'w') as f:
            f.write("print('Hello from OpenComputers Emulator!')\n")
            f.write("for k,v in component.list() do print(k,v) end\n")
    

    # Run Lua execution in a separate thread so curses can run in main thread
    def run_lua():
        try:
            emulator.execute_file(args.script)
        except Exception as e:
            emulator.logger.error(f"Execution stopped: {e}")
            import traceback
            traceback.print_exc()
        finally:
            emulator.ui.stop()

    t = threading.Thread(target=run_lua)
    t.daemon = True
    t.start()
    
    # Start UI in main thread (blocking until ui.stop() is called)
    try:
        emulator.ui.start()
    except KeyboardInterrupt:
        emulator.ui.stop()

