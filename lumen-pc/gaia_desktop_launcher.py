"""Resident GAIA supervisor: Core first, health gate, then Desktop Shell."""
from __future__ import annotations
import argparse, ctypes, os, subprocess, sys, time
from pathlib import Path
import httpx
from dotenv import load_dotenv
from core_endpoint import core_url, local_bind, port_is_listening, is_gaia_health
ROOT=Path(__file__).resolve().parents[1]; CORE=ROOT/'lumen-core'; SHELL=ROOT/'lumen-pc'/'desktop_shell.py'
load_dotenv(ROOT / '.env', override=False)
URL = core_url()
LOCK=Path(os.getenv('GAIA_LAUNCHER_LOCK',str(Path.home()/'.gaia'/'launcher.lock'))).expanduser(); RESTART_EXIT_CODE=75

class SingleInstance:
    def __enter__(self):
        if os.name=='nt':
            self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self.kernel32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
            self.kernel32.CreateMutexW.restype = ctypes.c_void_p
            self.kernel32.CloseHandle.argtypes = (ctypes.c_void_p,)
            self.mutex = self.kernel32.CreateMutexW(None, False, r"Local\GAIA_Resident_Desktop_Assistant")
            if not self.mutex: raise OSError('CreateMutexW failed')
            if ctypes.get_last_error()==183:
                self.kernel32.CloseHandle(self.mutex); raise SystemExit('GAIA launcher already running')
            return self
        LOCK.parent.mkdir(parents=True,exist_ok=True); self.handle=LOCK.open('a+'); self.handle.seek(0)
        if self.handle.read(1)=='': self.handle.seek(0); self.handle.write('0'); self.handle.flush()
        self.handle.seek(0)
        try:
            import fcntl; fcntl.flock(self.handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except (OSError,BlockingIOError): raise SystemExit('GAIA launcher already running')
        self.handle.seek(0); self.handle.truncate(); self.handle.write(str(os.getpid())); self.handle.flush(); return self
    def __exit__(self,*args):
        try:
            if os.name=='nt': self.kernel32.CloseHandle(self.mutex)
            else:
                import fcntl; fcntl.flock(self.handle.fileno(),fcntl.LOCK_UN); self.handle.close()
        except OSError: pass

def healthy()->bool:
    try:
        r=httpx.get(URL+'/api/health',timeout=1.5,trust_env=False); return r.status_code==200 and is_gaia_health(r.json())
    except Exception:return False

def start_core():
    host, port = local_bind(URL)
    if port_is_listening(URL):
        raise RuntimeError(f"El puerto {port} está ocupado por un servicio que no superó el health de GAIA. Configura LUMEN_PORT y LUMEN_CORE_URL con un puerto libre; no se detendrá el otro servicio.")
    return subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--host',host,'--port',str(port)],cwd=CORE,env={**os.environ,'LUMEN_PORT':str(port),'LUMEN_CORE_URL':URL,'PYTHONDONTWRITEBYTECODE':'1'},creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),close_fds=(os.name!='nt'))

def stop_process(proc,timeout=8):
    if not proc or proc.poll() is not None:return
    proc.terminate()
    try: proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=3)

def wait_healthy(wait):
    deadline=time.monotonic()+wait
    while time.monotonic()<deadline:
        if healthy(): return True
        time.sleep(.25)
    return healthy()

def launch(*, shell=True, wait=30, once=False) -> int:
    with SingleInstance():
        core_proc = shell_proc = None
        try:
            if not healthy():
                core_proc = start_core()
            if not wait_healthy(wait):
                raise RuntimeError(f"El Core de GAIA no responde en {URL}. Revisa LUMEN_PORT y el registro del Core.")
            if once:
                return 0
            if not shell:
                return core_proc.wait() if core_proc is not None else 0
            while True:
                shell_proc = subprocess.Popen(
                    [sys.executable, str(SHELL)], cwd=ROOT,
                    env={**os.environ, "LUMEN_CORE_URL": URL, "GAIA_LAUNCHER_ACTIVE": "1", "PYTHONDONTWRITEBYTECODE": "1"},
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), close_fds=(os.name != "nt"),
                )
                rc = shell_proc.wait()
                if rc != RESTART_EXIT_CODE:
                    return rc
                if core_proc is not None or not healthy():
                    stop_process(core_proc)
                    core_proc = start_core()
                    if not wait_healthy(wait):
                        raise RuntimeError(f"El Core de GAIA no pudo reiniciar en {URL}.")
        finally:
            stop_process(shell_proc)
            stop_process(core_proc)


def main():
    p=argparse.ArgumentParser(); p.add_argument('--once',action='store_true'); p.add_argument('--no-shell',action='store_true'); p.add_argument('--wait',type=int,default=30); a=p.parse_args(); return launch(shell=not a.no_shell,wait=a.wait,once=a.once)
if __name__=='__main__': raise SystemExit(main())
