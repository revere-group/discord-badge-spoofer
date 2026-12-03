#!/usr/bin/env python3
"""
discord science spoofer (automatic version) - inflate the playtime and games-played badges.

revere group, 2026. mit licensed (see LICENSE).
automation additions by justxaviix (all credits for the original spoofer.py
go to revere group).

posts launch_game and running_game_heartbeat events to /api/v9/science, the same
endpoint the real client uses to credit playtime. Discord has patched this endpoint in
November 2026. You only recieve 24 hours/day through using this script.

run:
    python config.py

auth bits:
    token            your account token, fetched from config.py via (config_state.json) [saved]
    cookie           cf_clearance, pasted by hand on every run in spoofer.py  [saved]
    analytics_token  fetched from GET /users/@me?with_analytics_token=true, cached
    super_props      from cordapi.dolfi.es (fallback: local)            [per run]
    heartbeat/launch random uuids, fresh every run                      [per run]

this breaks discord tos. your account, your problem.
"""

import re
import os
import json
import sys
import getpass
import webbrowser
import subprocess
import time as t
import tempfile
from datetime import datetime, timedelta
from xml.sax.saxutils import escape
from enum import Enum
from pathlib import Path
from dataclasses import dataclass, asdict, field

# Borrowed components from spoofer.py:
from spoofer import Console, _user_id_from_token

# same as spoofer.py to use UTF-8 encoding. Prevents unprintable char crashes:
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError):
        pass

# paths to files needed in this config:
ROOT = Path(__file__).resolve().parent
CONFIG_FILE = ROOT.parent / "secrets" / "config_state.json"
STATE_FILE = ROOT.parent / "secrets" / "science_state.json"
SPOOFER_FILE = ROOT / "spoofer.py"
CONFIG_RUN_FILE = ROOT / "config.py"

# OPTIONAL - debug in case of token validation/file issues:
DEBUG = False # Unused for now :)

# Moved the social links from spoofer.py here (removed from spoofer.py):
SUBSCRIBE_URL = "https://www.youtube.com/@solasity?sub_confirmation=1"
DISCORD_INVITE_URL = "https://discord.gg/QEC6QttWMh"
GITHUB_PROFILE_URL = "https://github.com/hangingserenity"

# We also moved the WAIT minimum here on setup steps to behave like old spoofer.py:
GATE_WAIT = 5 # in seconds

# Instantiating the imported Console class from spoofer.py:
console = Console()

# Normalised discord token pattern for more descriptive errors (prevents just plain 401's ahead of time):
TOKEN_PATTERN = re.compile(
    r"^(mfa\.[a-zA-Z0-9_-]{84}|[a-zA-Z0-9_-]{24,}\.[a-zA-Z0-9_-]{6}\.[a-zA-Z0-9_-]{27,})$"
)

def close_parent_cmd() -> None:
    # This function is to terminate the CMD window at the end of the script when done:
    ppid = os.getppid()
    try:
        # Check the name of the process:
        output = subprocess.check_output(
            ["tasklist", "/FI", f"PID eq {ppid}", "/FO", "CSV", "/NH"],
            text=True,
        )
        # Only kill it if it's actually CMD:
        if "cmd.exe" in output.lower():
            subprocess.run(
                ["taskkill", "/F", "/PID", str(ppid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
    except Exception:
        pass

# Important classes for config.py to understand status between this file and spoofer.py
class SetupState(str, Enum):
    TOKEN = "Token"
    WAITING_FOR_SPOOFER = "Waiting for Spoofer"
    SCHEDULER = "Scheduler"
    DONE_PENDING = "Done & Pending"

class FinalState(str, Enum):
    TOKEN_ERROR = "Token_Error"
    SPOOFER_ERROR = "Spoofer_Error"
    SCHEDULER_ERROR = "Scheduler_Error"
    SUCCESS = "Success"

@dataclass
class ConfigState:
    # Our own version of State() from spoofer.py but for config_state.json:
    token: str = field(default="", repr=False)
    current_state: SetupState = SetupState.TOKEN
    final_state: FinalState | None = None
    subscribed: bool = False
    joined_discord: bool = False
    followed_github: bool = False

    def save(self) -> None:
        CONFIG_FILE.write_text(json.dumps(asdict(self), indent=4), encoding="utf-8")

    @classmethod
    def load(cls) -> "ConfigState":
        if not CONFIG_FILE.exists():
            # The file dosen't exist yet so we run fresh:
            return cls()
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            return cls(
                token = data.get("token", ""),
                current_state = SetupState(data.get("current_state", SetupState.TOKEN)),
                final_state = FinalState(data["final_state"]) if data.get("final_state") else None,
                subscribed = bool(data.get("subscribed", False)),
                joined_discord = bool(data.get("joined_discord", False)),
                followed_github = bool(data.get("followed_github", False)),
            )
        except Exception:
            return cls()

@dataclass
class SpooferState:
    # Spoofer.py already has logic in the event of a present science_state.json ->
    # Config.py will create+pass a valid partial-setup of the JSON that spoofer reads on launch ->
    # science_state.json will contain only the fields token,subscribed,joined_dc,followed_git to avoid doubles ->
    # Rest of fields are regular to the original formatting placeholders while handing spoofer.py the rest of the work:

    token: str = field(default="", repr=False)
    cookie: str = ""
    fingerprint: str = ""
    analytics_token: str = ""
    fetched_at: int = 0
    used_games: list[str] = field(default_factory=list)
    total_games_claimed: int = 0
    total_hours_claimed: float = 0.0
    subscribed: bool = False
    joined_discord: bool = False
    followed_github: bool = False

    def save(self) -> None:
        # Keep the same JSON file formatting as spoofer.py:
        STATE_FILE.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

class App:
    def __init__(self) -> None:
        self.console = Console()
        self.state = ConfigState.load()
        if not CONFIG_FILE.exists():
            self.state.save()

    def _flush_stdin(self) -> None:
        try:
            if sys.platform == "win32":
                import msvcrt
                while msvcrt.kbhit():
                    msvcrt.getwch()
            else:
                import termios
                termios.tcflush(sys.stdin, termios.TCIFLUSH)
        except Exception:
            pass

    def _gate_step(self, step: int, total: int, action: str, label: str, url: str, done: str) -> None:
        C = self.console
        C.rule()
        C.info(f"{C.ORANGE}step {step} of {total}{C.WHITE} · {action} {C.ORANGE}{label}{C.WHITE} to continue")
        C.rule()
        C.info("opening it in your browser...")
        webbrowser.open(url)
        for left in range(GATE_WAIT, 0, -1):
            print(f"\r  {C.GREY}continue available in {left}s...{C.RESET}  ", end="", flush=True)
            t.sleep(1)
        print("\r" + " " * 40 + "\r", end="")
        self._flush_stdin()
        input(f"  {C.ORANGE}›{C.RESET} press enter once you've {done} ")
        print()

    def _gate(self) -> None:
        steps = [
            ("subscribed", "subscribe to", "youtube.com/@solasity", SUBSCRIBE_URL, "subscribed"),
            ("joined_discord", "join", "discord.gg/QEC6QttWMh", DISCORD_INVITE_URL, "joined"),
            ("followed_github", "follow", "github.com/hangingserenity", GITHUB_PROFILE_URL, "followed"),
        ]
        total = len(steps)
        for i, (flag, action, label, url, done) in enumerate(steps, 1):
            if getattr(self.state, flag):
                continue
            self._gate_step(i, total, action, label, url, done)
            setattr(self.state, flag, True)
            self.state.save()
        self.console.ok("setup", f"all {total} steps done · thanks!")
        t.sleep(0.5)

    @staticmethod
    def _clean_token(raw: str) -> str:
        cleaned = raw.strip().strip("\"'").strip()
        return re.sub(r"^Bot\s+", "", cleaned)

    @staticmethod
    def _validate_token(token: str) -> tuple[bool, str]:
        if not token:
            return False, "no token entered"
        if re.search(r"\s", token):
            return False, "contains spaces or line breaks"
        if not TOKEN_PATTERN.match(token):
            return False, "format mismatch (expected 3 dot-seperated parts)"

        if not token.startswith("mfa."):
            user_id = _user_id_from_token(token)
            if not re.fullmatch(r"\d{17,20}", user_id):
                return False, "first segment does not decode to a valid user ID"
            return True, f"verified for user ID {user_id}"

        return True, "verified MFA token format"

    def _step_token(self) -> bool:
        C = self.console
        C.info("paste your discord account token (found via web browser devtools > network > api request > authorization)")
        while True:
            raw = input(f"  {C.GREY}token:{C.RESET} ")
            cleaned = self._clean_token(raw)
            is_valid, detail = self._validate_token(cleaned)

            if is_valid:
                self.state.token = cleaned
                self.state.current_state = SetupState.WAITING_FOR_SPOOFER
                self.state.final_state = None
                self.state.save()

                # Start each run with a fresh partial science_state.json:
                STATE_FILE.unlink(missing_ok=True)
                SpooferState(
                    token = self.state.token,
                    subscribed = self.state.subscribed,
                    joined_discord = self.state.joined_discord,
                    followed_github = self.state.followed_github,
                ).save()

                C.ok("token", detail)
                t.sleep(0.5)
                return True

            self.state.final_state = FinalState.TOKEN_ERROR
            self.state.save()
            C.warn("token", f"{detail} · try again")

    def _replace_token_prompt(self, timeout: int = 10) -> bool:
        C = self.console
        C.info("replace your existing token? (y/N)")
        print(f"  {C.GREY}continuing with the existing token in {timeout}s...{C.RESET}", end="", flush=True)

        if sys.platform == "win32":
            import msvcrt
            deadline = t.monotonic() + timeout
            while t.monotonic() < deadline:
                if msvcrt.kbhit():
                    key = msvcrt.getwch().lower()
                    if key == "y":
                        print()
                        return True
                    if key in ("n", "\r", "\n", "\x1b"):
                        print()
                        return False
                remaining = max(0, int(deadline - t.monotonic() + 0.99))
                print(f"\r  {C.GREY}continuing with the existing token in {remaining}s...{C.RESET}", end="", flush=True)
                t.sleep(0.1)
        else:
            print()
            try:
                answer = input(f"  {C.GREY}replace token? [y/N]:{C.RESET} ").strip().lower()
                return answer == "y"
            except EOFError:
                return False

        print()
        C.info("no replacement selected · keeping existing token")
        t.sleep(3)
        return False

    def _prepare_run(self) -> bool:
        if self._replace_token_prompt():
            if not self._step_token():
                return False
        else:
            self.state.current_state = SetupState.WAITING_FOR_SPOOFER
            self.state.final_state = None
            self.state.save()

            # Start each run with a fresh partial science_state.json:
            STATE_FILE.unlink(missing_ok=True)
            SpooferState(
                token = self.state.token,
                subscribed = self.state.subscribed,
                joined_discord = self.state.joined_discord,
                followed_github = self.state.followed_github,
            ).save()
        return True

    def _step_spoofer(self) -> bool:
        C = self.console
        C.info("launching spoofer.py...")
        if not SPOOFER_FILE.exists():
            self.state.final_state = FinalState.SPOOFER_ERROR
            self.state.save()
            C.err("spoofer", f"missing {SPOOFER_FILE.name}")
            return False

        result = subprocess.run([sys.executable, str(SPOOFER_FILE)])
        if result.returncode == 0 and STATE_FILE.exists():
            self.state.current_state = SetupState.SCHEDULER
            self.state.final_state = None
            self.state.save()
            C.ok("spoofer", "verified")
            t.sleep(0.5)
            return True

        self.state.final_state = FinalState.SPOOFER_ERROR
        self.state.save()
        C.err("spoofer", f"exited with code {result.returncode}")
        return False

    def _step_scheduler(self, task_name: str = "AutoSpoof") -> bool:
        C = self.console
        C.info("configuring windows task scheduler...")
        if sys.platform != "win32":
            self.state.final_state = FinalState.SCHEDULER_ERROR
            self.state.save()
            C.err("scheduler", "only supported on windows")
            return False

        runner = Path(sys.executable)
        run_at = datetime.now().astimezone() + timedelta(hours=24)
        start_boundary = run_at.replace(tzinfo=None).isoformat(timespec="seconds")
        user = escape(getpass.getuser())
        command = escape(str(runner))
        arguments = escape(f'"{CONFIG_RUN_FILE}"')
        working_directory = escape(str(ROOT))

        # Create a one-time task so each successful run does the next 24-hour interval:
        task_xml = f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>Runs AutoSpoof interactively 24 hours after the previous successful run.</Description>
  </RegistrationInfo>
  <Triggers>
    <TimeTrigger>
      <StartBoundary>{start_boundary}</StartBoundary>
      <Enabled>true</Enabled>
    </TimeTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{user}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>false</StartWhenAvailable>
    <AllowHardTerminate>true</AllowHardTerminate>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{command}</Command>
      <Arguments>{arguments}</Arguments>
      <WorkingDirectory>{working_directory}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>'''

        task_file = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-16", suffix=".xml", delete=False) as file:
                file.write(task_xml)
                task_file = Path(file.name)

            cmd = [
                "schtasks", "/Create",
                "/TN", task_name,
                "/XML", str(task_file),
                "/F",
            ]
            result = subprocess.run(cmd, capture_output=True, text=True)
        except OSError as error:
            self.state.final_state = FinalState.SCHEDULER_ERROR
            self.state.save()
            C.err("scheduler", str(error))
            return False
        finally:
            if task_file:
                task_file.unlink(missing_ok=True)

        if result.returncode == 0:
            self.state.current_state = SetupState.DONE_PENDING
            self.state.final_state = FinalState.SUCCESS
            self.state.save()
            C.ok("scheduler", f"task '{task_name}' scheduled for {run_at.strftime('%Y-%m-%d %H:%M:%S')}")
            return True

        self.state.final_state = FinalState.SCHEDULER_ERROR
        self.state.save()
        C.err("scheduler", result.stderr.strip() or "failed to create task")
        return False

    def start(self) -> None:
        C = self.console
        C.banner()
        t.sleep(0.8)
        print()

        if self.state.current_state == SetupState.DONE_PENDING and self.state.token:
            if not self._prepare_run():
                return

        if not (self.state.subscribed and self.state.joined_discord and self.state.followed_github):
            self._gate()

        if self.state.current_state == SetupState.TOKEN:
            if not self._step_token():
                return

        if self.state.current_state == SetupState.WAITING_FOR_SPOOFER:
            if not self._step_spoofer():
                return

        if self.state.current_state == SetupState.SCHEDULER:
            if not self._step_scheduler():
                return

        print()
        C.ok("config", "all setup steps complete")
        C.rule()
        for left in range(10, -1, -1):
            msg = f"  {C.ORANGE}›{C.RESET} exiting config.py in {C.ORANGE}{left}{C.RESET} seconds... see you tomorrow!"
            print(f"\x1b[2K\r  {C._stamp()} {C.GREY}·{C.RESET} {C.WHITE}{msg}{C.RESET}", end="", flush=True)
            t.sleep(1)
        print()
        C.rule()


def main() -> None:
    try:
        App().start()
    except KeyboardInterrupt:
        print()
        console.warn("exit", "interrupted")
    finally:
        close_parent_cmd()


if __name__ == "__main__":
    main()