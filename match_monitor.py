# CMPUT 455 Assignment 4 - play one match and monitor time and memory
# Created by Claude to display the max memory use and max turn time in a match
#
# Usage:
#   python3 match_monitor.py position_file black_player.py white_player.py [game_number] [--show-stderr]
#
# Example:
#   python3 match_monitor.py heapgo1.txt mcts_player.py greedy_player.py
#
# Plays exactly the same game as play_match.py (it imports and uses
# play_match.py's referee, so the rules, time limits and Linux memory limit
# are identical), and additionally reports for each player:
#   - the slowest genmove (and which move of the game it was) vs TIME_LIMIT
#   - the slowest play command vs SETUP_TIME_LIMIT
#   - peak memory vs MEMORY_LIMIT
# The normal game result plus this report are written to game_result.txt.
#
# --show-stderr lets the players' print_error output through to the terminal
# (play_match.py normally discards it). Redirect it with 2> log.txt if needed.
#
# Memory notes:
#   Linux:   play_match.py enforces the limit on VIRTUAL address space
#            (RLIMIT_AS), so "peak virtual" is the number the referee checks.
#            "peak resident" is the RAM actually used.
#   Windows: play_match.py does not enforce memory at all. The report shows
#            peak working set (RAM used) and peak private bytes (memory the
#            process has committed); treat the larger as the one to watch.
#   Peaks are tracked by the operating system, so short spikes are not missed.

import os
import sys
import threading
import time
from typing import Dict, List, Optional

import play_match

MB = 1024 * 1024
WARN_FRACTION = 0.8  # warn when a measurement reaches 80% of its limit
SAMPLE_INTERVAL = 0.1  # seconds between memory readings


# ---------------------------------------------------------------------------
# Reading peak memory of a process
# ---------------------------------------------------------------------------
def read_peaks_linux(pid: int) -> Optional[Dict[str, int]]:
    peaks = {}
    try:
        with open("/proc/{}/status".format(pid)) as f:
            for line in f:
                if line.startswith("VmPeak:"):
                    peaks["peak virtual"] = int(line.split()[1]) * 1024
                elif line.startswith("VmHWM:"):
                    peaks["peak resident"] = int(line.split()[1]) * 1024
    except (OSError, ValueError):
        return None
    return peaks or None


def read_peaks_windows(pid: int) -> Optional[Dict[str, int]]:
    import ctypes
    from ctypes import wintypes

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    PROCESS_VM_READ = 0x0010
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [
        wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.K32GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

    handle = kernel32.OpenProcess(
        PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ, False, pid)
    if not handle:
        return None
    try:
        counters = PROCESS_MEMORY_COUNTERS()
        counters.cb = ctypes.sizeof(counters)
        if not kernel32.K32GetProcessMemoryInfo(
                handle, ctypes.byref(counters), counters.cb):
            return None
        return {"peak working set": counters.PeakWorkingSetSize,
                "peak private bytes": counters.PeakPagefileUsage}
    finally:
        kernel32.CloseHandle(handle)


def read_peaks_psutil(pid: int) -> Optional[Dict[str, int]]:
    try:
        import psutil
        return {"resident (sampled)": psutil.Process(pid).memory_info().rss}
    except Exception:
        return None


if sys.platform.startswith("linux"):
    read_peaks = read_peaks_linux
elif sys.platform.startswith("win"):
    read_peaks = read_peaks_windows
else:
    read_peaks = read_peaks_psutil  # e.g. macOS; needs pip install psutil


# ---------------------------------------------------------------------------
# Per-player monitor
# ---------------------------------------------------------------------------
class Monitor:
    def __init__(self, process) -> None:
        self.process = process
        self.peaks: Dict[str, int] = {}
        self.max_genmove = 0.0
        self.max_genmove_number = 0  # which genmove of this player (1, 2, ...)
        self.num_genmoves = 0
        self.total_genmove = 0.0
        self.max_play = 0.0
        self.lock = threading.Lock()
        self.stopped = False
        threading.Thread(target=self.sample_loop, daemon=True).start()

    def sample(self) -> None:
        peaks = read_peaks(self.process.pid)
        if peaks:
            with self.lock:
                for name, value in peaks.items():
                    # OS peak counters only grow; max() also covers sampled values
                    self.peaks[name] = max(self.peaks.get(name, 0), value)

    def sample_loop(self) -> None:
        while not self.stopped and self.process.poll() is None:
            self.sample()
            time.sleep(SAMPLE_INTERVAL)

    def record(self, command: str, elapsed: float) -> None:
        if command == "genmove":
            self.num_genmoves += 1
            self.total_genmove += elapsed
            if elapsed > self.max_genmove:
                self.max_genmove = elapsed
                self.max_genmove_number = self.num_genmoves
        elif command.startswith("play"):
            self.max_play = max(self.max_play, elapsed)


monitors: List[Monitor] = []  # in creation order: black first, then white
show_stderr = False


# ---------------------------------------------------------------------------
# Hooks into play_match.Player (the referee itself is unchanged)
# ---------------------------------------------------------------------------
original_init = play_match.Player.__init__
original_send = play_match.Player.send
original_close = play_match.Player.close
original_popen = play_match.subprocess.Popen


def popen_with_stderr(*args, **kwargs):
    if show_stderr:
        kwargs["stderr"] = None  # inherit our stderr instead of discarding it
    return original_popen(*args, **kwargs)


def monitored_init(self, path: str) -> None:
    play_match.subprocess.Popen = popen_with_stderr
    try:
        original_init(self, path)
    finally:
        play_match.subprocess.Popen = original_popen
    self.monitor = Monitor(self.process)
    monitors.append(self.monitor)


def monitored_send(self, command: str, time_limit: float):
    start = time.time()
    try:
        return original_send(self, command, time_limit)
    finally:
        # recorded even when the command fails or times out
        self.monitor.record(command, time.time() - start)


def monitored_close(self) -> None:
    self.monitor.sample()  # final reading while the process is still alive
    self.monitor.stopped = True
    original_close(self)


play_match.Player.__init__ = monitored_init
play_match.Player.send = monitored_send
play_match.Player.close = monitored_close


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def status(value: float, limit: float) -> str:
    fraction = value / limit
    flag = "  <-- OVER LIMIT" if fraction > 1 else (
        "  <-- WARNING" if fraction >= WARN_FRACTION else "")
    return "{:5.1f}% of limit{}".format(100 * fraction, flag)


def report(names: Dict[str, str]) -> List[str]:
    lines = ["", "=== Time and memory monitor ===",
             "Limits: genmove {}s, play {}s, memory {:.0f} MB".format(
                 play_match.TIME_LIMIT, play_match.SETUP_TIME_LIMIT,
                 play_match.MEMORY_LIMIT / MB)]
    for color, monitor in zip((play_match.BLACK, play_match.WHITE), monitors):
        lines.append("")
        lines.append("{} ({}):".format(color, names[color]))
        if monitor.num_genmoves:
            average = monitor.total_genmove / monitor.num_genmoves
            lines.append(
                "  slowest genmove: {:.2f}s (its move #{} of {})   {}".format(
                    monitor.max_genmove, monitor.max_genmove_number,
                    monitor.num_genmoves,
                    status(monitor.max_genmove, play_match.TIME_LIMIT)))
            lines.append("  average genmove: {:.2f}s".format(average))
        else:
            lines.append("  slowest genmove: no genmove completed")
        lines.append("  slowest play:    {:.2f}s   {}".format(
            monitor.max_play,
            status(monitor.max_play, play_match.SETUP_TIME_LIMIT)))
        if monitor.peaks:
            for name, value in monitor.peaks.items():
                lines.append("  {:<17}{:7.1f} MB   {}".format(
                    name + ":", value / MB,
                    status(value, play_match.MEMORY_LIMIT)))
        else:
            lines.append("  memory: unavailable on this system "
                         "(install psutil: pip install psutil)")
    if sys.platform.startswith("linux"):
        lines.append("")
        lines.append("Note: the referee's Linux memory limit applies to "
                     "peak virtual.")
    elif sys.platform.startswith("win"):
        lines.append("")
        lines.append("Note: play_match.py does not enforce memory on Windows; "
                     "the tournament machine will. Leave headroom.")
    return lines


def main() -> None:
    global show_stderr
    args = sys.argv[1:]
    if "--show-stderr" in args:
        show_stderr = True
        args.remove("--show-stderr")
    if len(args) not in (3, 4):
        sys.exit("usage: python3 match_monitor.py position_file black_player.py "
                 "white_player.py [game_number] [--show-stderr]")
    number = int(args[3]) if len(args) == 4 else 1
    command, komi, heaps = play_match.read_position(args[0], number)
    result = play_match.play_game(command, komi, heaps, args[1], args[2])
    names = {play_match.BLACK: os.path.basename(args[1]),
             play_match.WHITE: os.path.basename(args[2])}
    result += report(names)
    reason = next((line for line in result if line.startswith("Reason:")), "")
    if "crashed" in reason or "error status" in reason:
        result += ["",
                   "Note: a player crashed or returned an error. If it tried to "
                   "go over the memory limit, the OS refuses that allocation, "
                   "so it never shows up in the peaks above. Rerun with "
                   "--show-stderr to see the exception; a MemoryError shows up "
                   "as 'failed with exception:' with nothing after it."]
    with open(play_match.RESULT_FILE, "w") as f:
        f.write("\n".join(result) + "\n")
    print("\n".join(result))
    print("Result written to {}".format(play_match.RESULT_FILE))


if __name__ == "__main__":
    main()
