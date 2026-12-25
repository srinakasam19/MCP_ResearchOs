import os
import sys
import subprocess
import threading
import time
import socket
import select

# Enable Windows virtual terminal processing for colors if on Windows
if sys.platform == 'win32':
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleMode(kernel32.GetStdHandle(-11), 7)
    except Exception:
        pass

# Force stdout/stderr to utf-8 to prevent charmap encoding crashes with unicode logs (e.g. Vite arrow)
try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass


SERVICES = {
    "Web MCP": {
        "cmd": [sys.executable, "-m", "mcp_servers.web.server"],
        "port": 8001,
        "color": "\033[94m",  # Blue
    },
    "GitHub MCP": {
        "cmd": [sys.executable, "-m", "mcp_servers.github.server"],
        "port": 8002,
        "color": "\033[92m",  # Green
    },
    "Knowledge MCP": {
        "cmd": [sys.executable, "-m", "mcp_servers.knowledge.server"],
        "port": 8003,
        "color": "\033[95m",  # Magenta
    },
    "Workspace MCP": {
        "cmd": [sys.executable, "-m", "mcp_servers.workspace.server"],
        "port": 8004,
        "color": "\033[96m",  # Cyan
    },
    "Backend": {
        "cmd": [
            sys.executable, "-m", "uvicorn", "backend.main:app",
            "--host", "0.0.0.0" if os.getenv("PORT") else "127.0.0.1",
            "--port", os.getenv("PORT", "8015"),
        ],
        "port": int(os.getenv("PORT", "8015")),
        "color": "\033[93m",  # Yellow
    },
    "Frontend": {
        "cmd": ["npm", "run", "dev", "--", "--host", "127.0.0.1"],
        "cwd": "frontend",
        "color": "\033[91m",  # Red
        "shell": True,       # Needed on Windows for npm execution
        "port": 5173,
    }
}

if os.getenv("PORT") or os.getenv("RENDER"):
    SERVICES.pop("Frontend", None)

running_processes = {}

def is_port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        # A stale WSL/Hyper-V forwarded port can otherwise block connect_ex()
        # indefinitely and prevent the stack from starting at all. A
        # non-blocking connect plus select has a bounded wait on Windows.
        sock.setblocking(False)
        try:
            result = sock.connect_ex(("127.0.0.1", port))
            if result == 0:
                return True
            _, writable, _ = select.select([], [sock], [], 0.2)
            return bool(writable) and sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == 0
        except OSError:
            return False

def wait_for_port(name, port, timeout=60):
    """Wait until a launched service is actually accepting connections."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_port_in_use(port):
            print(f"\033[92m[Runner] {name} is ready on port {port}.\033[0m")
            return True
        proc = running_processes.get(name)
        if proc and proc.poll() is not None:
            print(f"\033[91m[Runner] {name} exited before becoming ready.\033[0m")
            return False
        time.sleep(0.2)
    print(f"\033[91m[Runner] Timed out waiting for {name} on port {port}.\033[0m")
    return False

def log_reader(name, process, color):
    try:
        for line in iter(process.stdout.readline, b''):
            decoded = line.decode('utf-8', errors='replace').rstrip()
            print(f"{color}[{name}]\033[0m {decoded}")
    except Exception as e:
        print(f"\033[91m[{name} Logger Error] {e}\033[0m")
    finally:
        try:
            process.stdout.close()
        except Exception:
            pass

def main():
    print("\033[95m[Runner] Starting MCP ResearchOS Stack...\033[0m")
    
    backend_port = SERVICES["Backend"]["port"]
    backend_in_use = is_port_in_use(backend_port)
    if backend_in_use:
        print("\033[93m[Runner] Backend is already running on port 8010. Reusing it!\033[0m")
        if "Backend" in SERVICES:
            del SERVICES["Backend"]
            
    occupied = [f"{name} ({config['port']})" for name, config in SERVICES.items() if is_port_in_use(config["port"])]
    if occupied:
        print("\033[91m[Runner] Ports already in use: " + ", ".join(occupied) + "\033[0m")
        print("\033[93m[Runner] Stop the existing stack before running this script again.\033[0m")
        sys.exit(1)
    
    # Start MCP servers first.  The backend must not accept research requests
    # until these processes are listening, otherwise the first report can be a
    # zero-evidence failure caused only by startup timing.
    ordered_services = [
        "Web MCP", "GitHub MCP", "Knowledge MCP", "Workspace MCP", "Backend", "Frontend"
    ]
    for name in ordered_services:
        if name not in SERVICES:
            continue
        config = SERVICES[name]
        cmd = config["cmd"]
        cwd = config.get("cwd")
        color = config["color"]
        shell = config.get("shell", False)
        
        print(f"\033[90m[Runner] Launching {name}...\033[0m")
        try:
            # Redirect stderr to stdout so we read both in a single stream
            proc = subprocess.Popen(
                cmd,
                cwd=cwd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                shell=shell,
                bufsize=1,
            )
            running_processes[name] = proc
            
            # Start reader thread
            t = threading.Thread(target=log_reader, args=(name, proc, color), daemon=True)
            t.start()
            if "port" in config and not wait_for_port(name, config["port"]):
                shutdown()
                sys.exit(1)
        except Exception as e:
            print(f"\033[91m[Runner] Failed to start {name}: {e}\033[0m")
            shutdown()
            sys.exit(1)
            
    print("\033[92m[Runner] All services started. Press Ctrl+C to terminate.\033[0m")
    
    # Wait for termination
    try:
        while True:
            # Check if any process has exited unexpectedly
            for name, proc in list(running_processes.items()):
                poll = proc.poll()
                if poll is not None:
                    print(f"\033[91m[Runner] Service '{name}' exited with code {poll}\033[0m")
                    shutdown()
                    sys.exit(poll)
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n\033[93m[Runner] Received Ctrl+C. Shutting down all services...\033[0m")
        shutdown()
        print("\033[92m[Runner] All services stopped. Goodbye!\033[0m")

def shutdown():
    for name, proc in list(running_processes.items()):
        if proc.poll() is None:
            print(f"\033[90m[Runner] Terminating {name}...\033[0m")
            try:
                if sys.platform == 'win32':
                    # If run with shell=True, Vite starts cmd.exe which starts node.exe.
                    # We need to kill the entire process tree.
                    if SERVICES[name].get("shell") or name == "Frontend":
                        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    else:
                        proc.terminate()
                else:
                    proc.terminate()
            except Exception as e:
                print(f"\033[91m[Runner] Error terminating {name}: {e}\033[0m")
                
    # Wait for all processes to finish
    for name, proc in list(running_processes.items()):
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            print(f"\033[91m[Runner] Force killing {name}...\033[0m")
            try:
                proc.kill()
            except Exception:
                pass

if __name__ == "__main__":
    main()
