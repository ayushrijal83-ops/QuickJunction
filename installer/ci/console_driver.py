"""Types the answers a person would into the installer's console window.

    python console_driver.py FLOW TIMEOUT_SECONDS     (CI only)

install.ps1 is deliberately interactive (its passwords are hidden prompts and
are never parameters), so the acceptance run answers it from outside: attach
to its console, read the screen, and write key presses. That tests exactly
what a restaurant runs, with no test-only switch in the product.

FLOW is "new" (MySQL is not installed: choose a root password) or "existing"
(give the root password). Answers come from the TAVORA_CI_* variables. Exits 0
when the installer reached its end, 1 when it stopped with an error, a prompt
was not expected, or time ran out. Everything read from the screen is printed;
hidden prompts show asterisks or nothing there.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import re
import subprocess
import sys
import time

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
INVALID = ctypes.c_void_p(-1).value


class KEY(ctypes.Structure):
    _fields_ = [("down", wt.BOOL), ("repeat", wt.WORD), ("vk", wt.WORD), ("scan", wt.WORD),
                ("char", wt.WCHAR), ("state", wt.DWORD)]


class RECORD(ctypes.Structure):
    _fields_ = [("type", wt.WORD), ("key", KEY)]


class INFO(ctypes.Structure):
    _fields_ = [("size", wt._COORD), ("cursor", wt._COORD), ("attributes", wt.WORD),
                ("window", wt.SMALL_RECT), ("max", wt._COORD)]


k32.CreateFileW.restype = wt.HANDLE
k32.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
k32.GetConsoleScreenBufferInfo.argtypes = [wt.HANDLE, ctypes.POINTER(INFO)]
k32.ReadConsoleOutputCharacterW.argtypes = [wt.HANDLE, wt.LPWSTR, wt.DWORD, wt._COORD, ctypes.POINTER(wt.DWORD)]
k32.WriteConsoleInputW.argtypes = [wt.HANDLE, ctypes.POINTER(RECORD), wt.DWORD, ctypes.POINTER(wt.DWORD)]
k32.CloseHandle.argtypes = [wt.HANDLE]


def installer_pid() -> int | None:
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-CimInstance Win32_Process -Filter \"Name='powershell.exe'\" | Where-Object { $_.CommandLine -match "
         "'installer\\\\install\\.ps1' -and $_.CommandLine -notmatch 'Get-CimInstance' } | "
         "Select-Object -First 1).ProcessId"],
        capture_output=True, text=True).stdout.strip()
    return int(out) if out.isdigit() else None


def _console(name: str):
    handle = k32.CreateFileW(name, 0xC0000000, 3, None, 3, 0, None)     # read + write, shared, existing
    return None if handle in (None, INVALID) else handle


def screen() -> list[str]:
    """The last 60 lines down to the cursor; the last one is the prompt."""
    handle = _console("CONOUT$")
    if handle is None:
        return []
    try:
        info = INFO()
        if not k32.GetConsoleScreenBufferInfo(handle, ctypes.byref(info)):
            return []
        lines, width, read = [], info.size.X, wt.DWORD()
        for y in range(max(0, info.cursor.Y - 60), info.cursor.Y + 1):
            buffer = ctypes.create_unicode_buffer(width + 1)
            k32.ReadConsoleOutputCharacterW(handle, buffer, width, wt._COORD(0, y), ctypes.byref(read))
            lines.append(buffer.value.rstrip())
        return lines
    finally:
        k32.CloseHandle(handle)


def type_line(text: str) -> None:
    handle = _console("CONIN$")
    try:
        for char in text + "\r":
            for down in (True, False):
                record = RECORD(1, KEY(down, 1, 13 if char == "\r" else 0, 0, char, 0))
                if not k32.WriteConsoleInputW(handle, ctypes.byref(record), 1, ctypes.byref(wt.DWORD())):
                    raise ctypes.WinError(ctypes.get_last_error())
    finally:
        k32.CloseHandle(handle)


def answers(flow: str) -> list[tuple[str, str]]:
    env = os.environ
    root, owner = env["TAVORA_CI_ROOT_PASSWORD"], env["TAVORA_CI_OWNER_PASSWORD"]
    root_prompts = [(r"New MySQL root password .*:", root), (r"Type it again:", root)] if flow == "new" else [
        (r"MySQL administrator \(root\) password:", root)]
    return root_prompts + [
        (r"Mark it Private\?.*:", "n"),
        (r"Restaurant name:", env["TAVORA_CI_RESTAURANT"]),
        (r"Phone \(optional\):", ""),
        (r"Address \(optional\):", ""),
        (r"Receipt paper width .*:", ""),
        (r"Username:", env["TAVORA_CI_OWNER"]),
        (r"Email:", "owner@example.com"),
        (r"(Password|Confirm password):", owner),
        (r"Folder for the second copy .*:", ""),
        (r"HQ address .*:", ""),
    ]


def main(flow: str, timeout: float) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    log, deadline, table = os.dup(1), time.time() + timeout, answers(flow)

    def say(text: str) -> None:                     # stdout survives switching consoles
        os.write(log, (text + "\n").encode("utf-8", "replace"))

    pid = None
    while pid is None:
        if time.time() > deadline:
            say("driver: the installer never opened its console")
            return 1
        time.sleep(1)
        pid = installer_pid()
    k32.FreeConsole()
    if not k32.AttachConsole(pid):
        say(f"driver: cannot attach to the installer's console: {ctypes.WinError(ctypes.get_last_error())}")
        return 1

    seen, answered, unknown_since, shown = None, None, None, set()
    while time.time() < deadline:
        time.sleep(0.7)
        lines = screen()
        if not lines:
            say("driver: the console closed before the installer finished")
            return 1
        for line in lines:
            if line.strip() and line not in shown:
                shown.add(line)
                say("  | " + line)
        # A prompt can wrap over two lines; it is one only when the screen has stopped changing.
        prompt = " ".join(lines[-2:]).strip()
        state = (len([line for line in lines if line]), tuple(lines[-3:]))
        if state != seen:
            seen, unknown_since = state, time.time()
            continue
        if state == answered or not lines[-1].strip():
            continue
        if re.search(r"Press Enter to close:?$", prompt):
            text = "\n".join(lines)
            ok = "TAVORA is installed and running." in text and "ERROR:" not in text
            type_line("")
            say(f"driver: installer finished, ok={ok}")
            return 0 if ok else 1
        match = next((reply for pattern, reply in table if re.search(pattern + "$", prompt)), None)
        if match is not None:
            type_line(match)
            answered = state
        elif re.search(r"[:?>\]]$", prompt) and time.time() - unknown_since > 90:
            say(f"driver: unexpected prompt: {prompt!r}")
            return 1
    say("driver: timed out; screen was:\n" + "\n".join(screen()))
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], float(sys.argv[2])))
