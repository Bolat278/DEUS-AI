"""
DEUS Optimized Main Application
- Intro screen with logo
- Error handling and logging
- Threading for performance
- Clean architecture
- Fallback for server connection issues
- Automatic port cleanup
- Fix for .exe server startup issues
- Error handling improvements
"""
import asyncio
import sys
import threading
import webview
import os
import logging
from datetime import datetime
import traceback
import urllib.request
import subprocess
import tempfile

# Setup logging
def setup_logging():
    """Setup logging to file with permission handling"""
    # Use AppData if running from Program Files, otherwise use script directory
    script_dir = os.path.dirname(os.path.abspath(__file__))
    
    if 'Program Files' in script_dir:
        # Running from Program Files - use AppData
        log_dir = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'DEUS', 'logs')
    else:
        # Running from source or user directory
        log_dir = os.path.join(script_dir, 'logs')
    
    try:
        os.makedirs(log_dir, exist_ok=True)
    except Exception as e:
        # Fallback to temp directory if AppData fails
        log_dir = os.path.join(tempfile.gettempdir(), 'DEUS', 'logs')
        try:
            os.makedirs(log_dir, exist_ok=True)
        except:
            pass
    
    log_file = os.path.join(log_dir, f'deus_{datetime.now().strftime("%Y%m%d")}.log')
    
    try:
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file)
            ]
        )
    except Exception as e:
        # Fallback to console logging if file logging fails
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            handlers=[
                logging.StreamHandler()
            ]
        )
    
    return logging.getLogger(__name__)

logger = setup_logging()
server = None

# Change to script directory
if hasattr(sys, '_MEIPASS'):
    # Running from .exe - extract to temp directory
    base_path = sys._MEIPASS
    os.chdir(base_path)
else:
    # Running from source
    base_path = os.path.dirname(os.path.abspath(__file__))
    os.chdir(base_path)

def cleanup_port():
    """Kill processes using port 8000"""
    try:
        # Find processes using port 8000
        result = subprocess.run(['netstat', '-ano'], capture_output=True, text=True)
        lines = result.stdout.split('\n')
        
        pids_to_kill = set()
        for line in lines:
            if ':8000' in line and 'LISTENING' in line:
                parts = line.split()
                if len(parts) >= 5:
                    pid = parts[-1]
                    pids_to_kill.add(pid)
        
        # Kill the processes
        for pid in pids_to_kill:
            try:
                subprocess.run(['taskkill', '/F', '/PID', pid], capture_output=True)
                logger.info(f"Killed process {pid} using port 8000")
            except:
                pass
                
    except Exception as e:
        logger.warning(f"Could not cleanup port 8000: {e}")

def run_server():
    """Run the FastAPI server in a daemon thread."""
    try:
        asyncio.run(asyncio_main())
    except Exception as e:
        logger.error(f"Server error: {e}")
        logger.error(traceback.format_exc())

async def asyncio_main():
    """Run the Uvicorn server."""
    global server
    try:
        import uvicorn
        from backend.main import app
        
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=8000,
            log_level="warning",
            log_config=None
        )
        server = uvicorn.Server(config)
        # Use Uvicorn's reusable socket so a quick Windows restart also works
        # while closed HTTP connections are still in TIME_WAIT.
        import socket
        try:
            existing = socket.create_connection(("127.0.0.1", 8000), timeout=0.5)
        except OSError:
            existing = None
        if existing is not None:
            existing.close()
            raise RuntimeError("Port 8000 is already in use. Close the existing DEUS window and retry.")
        with config.bind_socket() as listener:
            await server.serve(sockets=[listener])
    except Exception as e:
        logger.error(f"Uvicorn error: {e}")
        logger.error(traceback.format_exc())
        # Don't raise - let the application continue even if server fails

def start_main_application():
    """Start the main application after intro"""
    server_thread = None
    try:
        logger.info("Starting DEUS Application")
        
        # Cleanup port 8000 before starting
        # Do not terminate unrelated applications using port 8000.
        
        # Start the FastAPI server in a background thread
        logger.info("Starting server thread...")
        server_thread = threading.Thread(target=run_server, daemon=True)
        server_thread.start()
        
        # Wait for server to start - optimized for faster startup
        import time
        logger.info("Waiting for server to start...")
        
        # Optimized wait time - increased back to 15 seconds for slower systems
        max_wait = 120
        server_ready = False
        
        for i in range(max_wait * 2):
            time.sleep(0.5)  # Check every 0.5 seconds instead of 1
            try:
                if server is None or not server.started:
                    if not server_thread.is_alive():
                        break
                    continue
                with urllib.request.urlopen("http://127.0.0.1:8000", timeout=0.5):
                    pass
                logger.info(f"Server is responding correctly after {(i+1)*0.5} seconds")
                server_ready = True
                break
            except Exception:
                if not server_thread.is_alive():
                    logger.error("Server thread stopped before becoming ready; see errors above")
                    break
        
        if not server_ready:
            logger.error("Server did not become ready within the startup window")
            logger.error("Cannot open application without running server")
            # Show error dialog
            try:
                import tkinter as tk
                from tkinter import messagebox
                root = tk.Tk()
                root.withdraw()
                messagebox.showerror("DEUS Error", "Server failed to start. Please check logs/deus_YYYYMMDD.log for details.")
                root.destroy()
            except:
                pass
            return
        
        # Create and run the PyWebView window
        window = webview.create_window(
            "DEUS Intelligent Monitoring System",
            "http://127.0.0.1:8000",
            width=1280,
            height=720,
            resizable=True,
            fullscreen=False,
            background_color='#000000',
            text_select=False
        )
        
        logger.info("Desktop window launched")
        webview.start()
        
        logger.info("DEUS has shut down cleanly.")
        
    except Exception as e:
        logger.error(f"Application error: {e}")
        logger.error(traceback.format_exc())
        # Show error dialog
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("DEUS Error", f"Application error: {str(e)}\n\nCheck logs for details.")
            root.destroy()
        except:
            pass

    finally:
        if server is not None:
            server.should_exit = True
        if server_thread is not None:
            server_thread.join(timeout=10)


def main():
    """Main entry point with intro screen"""
    try:
        # Check if intro should be shown
        if '--no-intro' in sys.argv:
            start_main_application()
        else:
            # Show intro screen
            from intro import show_intro
            show_intro(lambda: None)
            start_main_application()
            
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        logger.error(traceback.format_exc())
        # Show error dialog
        try:
            import tkinter as tk
            from tkinter import messagebox
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror("DEUS Error", f"Fatal error occurred:\n\n{str(e)}\n\nCheck logs for details.")
            root.destroy()
        except:
            print(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
