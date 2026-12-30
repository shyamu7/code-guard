"""Exercise real DSH Web session storage on loopback without a model or user profile."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent


def verify_output(process, stream):
    # DSH prints a temporary access URL. Never forward or retain the raw host output.
    for _ in range(100):
        time.sleep(0.2)
        data = os.pread(stream.fileno(), 2**20, 0)
        if b"GUARD_PROBE_FAILED" in data or process.poll() is not None:
            raise RuntimeError("DSH stopped or its session probe failed")
        if b"GUARD_PROBE_OK" in data and data.count(b"param-count") == 1:
            return
    raise TimeoutError("Did not observe one finding and session disposal")


def run(host, binary, base):
    cwd = base / "repo"
    cwd.mkdir()
    home = base / "home"
    home.mkdir()
    env = dict(HOME=str(home), PATH=os.environ["PATH"], LANG="en_US.UTF-8",
               DSH_HOME=str(base / "dsh"), CODE_GUARD_DATA=str(base / "state"),
               CODE_GUARD_BIN=binary, CODE_GUARD_TEST_DIR=str(cwd))
    subprocess.run(["git", "init", "-q"], cwd=cwd, env=env, check=True)
    subprocess.run(["git", "config", "--local", "codeguard.stop", "warn"], cwd=cwd, env=env, check=True)
    args = [host, "web", "--patch", ROOT / "code-guard.patch.yml",
            "--patch", ROOT / "tests/test.patch.yml", "--no-open", "--host", "127.0.0.1", "--port", "0"]
    with tempfile.TemporaryFile() as stream:
        child = subprocess.Popen(args, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                 start_new_session=True)
        try:
            verify_output(child, stream)
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()


if __name__ == "__main__":
    host = shutil.which("dsh")
    binary = os.getenv("CODE_GUARD_BIN", "")
    if os.name != "posix" or not host or not os.path.isabs(binary):
        raise SystemExit("Requires POSIX, dsh and an absolute CODE_GUARD_BIN")
    with tempfile.TemporaryDirectory() as directory:
        run(host, binary, Path(directory).resolve())
    print("DSH Web emitted one finding and cancelled its unfinished turn on disposal")
