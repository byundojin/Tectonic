from __future__ import annotations

import logging
import signal
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv


GRACE_SECONDS = 30
POLL_INTERVAL_SECONDS = 1.0


def discover_organts(root: Path) -> list[str]:
    organts_dir = root / "organts"
    if not organts_dir.exists():
        return []
    return sorted(
        d.name
        for d in organts_dir.iterdir()
        if d.is_dir() and not d.name.startswith(".") and (d / "config.toml").exists()
    )


def setup_logger(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("supervisor")
    logger.setLevel(logging.INFO)
    if logger.handlers:
        return logger
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] [supervisor] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    file_handler = logging.FileHandler(log_dir / "supervisor.log")
    file_handler.setFormatter(fmt)
    stdout_handler = logging.StreamHandler(sys.stdout)
    stdout_handler.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(stdout_handler)
    return logger


def spawn_child(organt: str, log_dir: Path) -> subprocess.Popen:
    log_path = log_dir / f"botrunner-{organt}.stdout.log"
    log_file = open(log_path, "ab", buffering=0)  # noqa: SIM115
    return subprocess.Popen(
        [sys.executable, "-m", "botrunner.app", "--organt", organt],
        stdout=log_file,
        stderr=subprocess.STDOUT,
    )


def shutdown_all(children: dict[str, subprocess.Popen], logger: logging.Logger) -> None:
    for organt, proc in list(children.items()):
        if proc.poll() is None:
            logger.info("sending_sigterm organt=%s pid=%d", organt, proc.pid)
            proc.terminate()

    deadline = time.time() + GRACE_SECONDS
    for organt, proc in list(children.items()):
        remaining = max(0.0, deadline - time.time())
        try:
            proc.wait(timeout=remaining)
            logger.info("child_graceful organt=%s pid=%d", organt, proc.pid)
        except subprocess.TimeoutExpired:
            logger.warning(
                "child_timeout organt=%s pid=%d sending_sigkill",
                organt,
                proc.pid,
            )
            proc.kill()
            proc.wait()


def main() -> int:
    root = Path.cwd()
    load_dotenv(root / ".env", override=False)
    log_dir = root / "logs"
    logger = setup_logger(log_dir)

    logger.info("starting")

    organts = discover_organts(root)
    logger.info("discovered organts=%s", organts)
    if not organts:
        logger.error("no_organts_found dir=%s", root / "organts")
        return 2

    children: dict[str, subprocess.Popen] = {}
    for organt in organts:
        try:
            proc = spawn_child(organt, log_dir)
            children[organt] = proc
            logger.info("spawned organt=%s pid=%d", organt, proc.pid)
        except OSError as e:
            logger.error("spawn_failed organt=%s err=%s", organt, e)

    shutdown_requested = {"v": False}

    def _request_shutdown(signum: int, _frame: object) -> None:
        logger.info("shutdown_signal signum=%d", signum)
        shutdown_requested["v"] = True

    signal.signal(signal.SIGTERM, _request_shutdown)
    signal.signal(signal.SIGINT, _request_shutdown)

    try:
        while not shutdown_requested["v"]:
            exited = []
            for organt, proc in children.items():
                if proc.poll() is not None:
                    logger.warning(
                        "child_exited organt=%s pid=%d returncode=%d",
                        organt,
                        proc.pid,
                        proc.returncode,
                    )
                    exited.append(organt)
            for organt in exited:
                del children[organt]
            if not children:
                logger.info("no_children_remaining")
                break
            time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        shutdown_all(children, logger)

    logger.info("shutdown_complete")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
