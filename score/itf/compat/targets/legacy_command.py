# *******************************************************************************
# Copyright (c) 2026 Contributors to the Eclipse Foundation
#
# See the NOTICE file(s) distributed with this work for additional
# information regarding copyright ownership.
#
# This program and the accompanying materials are made available under the
# terms of the Apache License Version 2.0 which is available at
# https://www.apache.org/licenses/LICENSE-2.0
#
# SPDX-License-Identifier: Apache-2.0
# *******************************************************************************
"""The original QEMU target's `execute`, as the `legacy_command` role. `command` stays a plain `exec.command` for
every other part; only `Target.execute` uses this role.

The original targets' `execute` diverged. Docker's (`container.exec_run`: stdout and stderr, no deadline) is what
`docker.exec` does with `timeout=None`, so `DockerTarget` uses its `command` role. QEMU's is not an `exec.command`:

| | `exec.command` | original QEMU `execute` (`legacy.qemu.command`) |
|---|---|---|
| output | stdout and stderr | stdout only |
| limit | the caller's `timeout` | 30 s to start over SSH, 180 s to run |
| too long | raises TimeoutError | exit code -1, no exception |
"""

from typing import Protocol

from score.itf.core import capability


class Shell(Protocol):
    __contract__ = "exec.shell"

    def execute_command_output(
        self, cmd: str, timeout: float = 30, max_exec_time: float | None = 180
    ) -> tuple[int, list[str], list[str]]: ...


class ShellCommand:
    """The original QEMU target (`Ssh.execute_command_output`): stdout only, 30 s to start, 180 s to run, -1 when
    it runs longer."""

    def __init__(self, shell: Shell):
        self.shell = shell

    def exec(self, command: str) -> tuple[int, bytes]:
        code, stdout, _ = self.shell.execute_command_output(command, timeout=30, max_exec_time=180)
        return code, "".join(stdout).encode()


@capability("legacy.qemu.command", label="qemu_command")
def qemu_command(shell: Shell) -> ShellCommand:
    return ShellCommand(shell)
