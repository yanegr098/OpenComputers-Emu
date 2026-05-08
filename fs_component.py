import os
import uuid

class FilesystemComponent:
    def __init__(self, root_dir, readonly=False):
        self.root_dir = os.path.abspath(root_dir)
        self.readonly = readonly
        self.open_files = {}
        self.next_fd = 1
        
        if not os.path.exists(self.root_dir):
            os.makedirs(self.root_dir)

    def _get_real_path(self, path):
        # OpenComputers paths are absolute-ish and start with / or no slash.
        # Ensure we don't escape the root_dir
        if path.startswith("/"):
            path = path[1:]
        real_path = os.path.abspath(os.path.join(self.root_dir, path))
        if not real_path.startswith(self.root_dir):
            raise Exception("Access denied")
        return real_path

    def spaceUsed(self):
        # Dummy value
        return 1024

    def open(self, path, mode="r"):
        real_path = self._get_real_path(path)
        
        # Mode mapping OpenComputers modes to Python modes
        py_mode = ""
        if mode == "r": py_mode = "rb"
        elif mode == "w": py_mode = "wb"
        elif mode == "a": py_mode = "ab"
        else: py_mode = "rb" # default to read

        if ("w" in mode or "a" in mode) and self.readonly:
            raise Exception("Read-only file system")

        try:
            f = open(real_path, py_mode)
            fd = self.next_fd
            self.next_fd += 1
            self.open_files[fd] = {"file": f, "mode": mode}
            return fd
        except FileNotFoundError:
            return None, "file not found"
        except Exception as e:
            return None, str(e)

    def read(self, handle, count):
        if handle not in self.open_files:
            return None, "bad file descriptor"
        
        f = self.open_files[handle]["file"]
        data = f.read(count)
        if not data:
            return None # EOF
        return data

    def write(self, handle, value):
        if handle not in self.open_files:
            return None, "bad file descriptor"
        if self.open_files[handle]["mode"] == "r":
            return None, "bad file descriptor"
        
        f = self.open_files[handle]["file"]
        # value could be bytes or string from Lua. If it's a string, encode it.
        if isinstance(value, str):
            value = value.encode('utf-8')
            
        f.write(value)
        return True

    def close(self, handle):
        if handle in self.open_files:
            self.open_files[handle]["file"].close()
            del self.open_files[handle]
        return None

    def seek(self, handle, whence, offset):
        if handle not in self.open_files:
            return None, "bad file descriptor"
        
        f = self.open_files[handle]["file"]
        
        py_whence = 0
        if whence == "set": py_whence = 0
        elif whence == "cur": py_whence = 1
        elif whence == "end": py_whence = 2
        
        new_pos = f.seek(offset, py_whence)
        return new_pos

    def makeDirectory(self, path):
        if self.readonly:
            return False, "Read-only file system"
        real_path = self._get_real_path(path)
        try:
            os.makedirs(real_path, exist_ok=True)
            return True
        except Exception as e:
            return False, str(e)

    def exists(self, path):
        real_path = self._get_real_path(path)
        return os.path.exists(real_path)

    def isDirectory(self, path):
        real_path = self._get_real_path(path)
        return os.path.isdir(real_path)

    def list(self, path):
        real_path = self._get_real_path(path)
        if not os.path.isdir(real_path):
            return None, "no such file or directory"
        
        entries = os.listdir(real_path)
        # In OC, directories in list end with a trailing slash
        result = []
        for e in entries:
            full_p = os.path.join(real_path, e)
            if os.path.isdir(full_p):
                result.append(e + "/")
            else:
                result.append(e)
        return result

    def get_methods(self):
        return {
            "spaceUsed": self.spaceUsed,
            "open": self.open,
            "read": self.read,
            "write": self.write,
            "close": self.close,
            "seek": self.seek,
            "makeDirectory": self.makeDirectory,
            "exists": self.exists,
            "isDirectory": self.isDirectory,
            "list": self.list
        }
