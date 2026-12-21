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
import logging
import signal
import time
from abc import ABC, abstractmethod


def kill_process_group_command(pid: int, sig: signal.Signals) -> str:
    """POSIX shell command that sends `sig` to the process group led by `pid`, or to `pid` alone if it leads none."""
    name = sig.name.removeprefix("SIG")
    return f"kill -{name} -{pid} 2>/dev/null || kill -{name} {pid}"


class AsyncProcess(ABC):
    """Common interface for a non-blocking process execution handle.

    Every ``itf.capabilities.exec.process`` provider returns one from ``spawn``, so that
    :class:`WrappedProcess` manages process lifecycles regardless of the execution backend.
    """

    @abstractmethod
    def pid(self) -> int:
        """Return the PID of the running process."""

    @abstractmethod
    def is_running(self) -> bool:
        """Return ``True`` if the process is still executing."""

    @abstractmethod
    def get_exit_code(self) -> int:
        """Return the exit code of the finished process.

        The result is only meaningful after the process has stopped.
        """

    @abstractmethod
    def stop(self) -> int:
        """Terminate the running process, escalating to ``SIGKILL`` if needed.

        :return: exit code of the stopped process.
        """

    @abstractmethod
    def wait(self, timeout_s: float = 15) -> int:
        """Block until the process finishes or *timeout_s* elapses.

        :param timeout_s: maximum seconds to wait.
        :return: exit code of the process.
        :raises RuntimeError: on timeout.
        """

    @abstractmethod
    def get_output(self) -> str:
        """Return the captured stdout of the process.

        Output is accumulated as the process runs.  It is safe to call
        while the process is still executing (returns what has been
        captured so far) or after it has finished.
        """


class SignalledAsyncProcess(AsyncProcess):
    """An `AsyncProcess` stopped by signals: SIGTERM, then SIGKILL if it still runs five seconds later."""

    @abstractmethod
    def _send_signal(self, sig: signal.Signals) -> None:
        """Send `sig` to the process, and to its process group where it leads one."""

    def stop(self) -> int:
        self._send_signal(signal.SIGTERM)
        deadline = time.monotonic() + 5
        while self.is_running() and time.monotonic() < deadline:
            time.sleep(0.1)
        if self.is_running():
            logging.getLogger(f"async_exec.{self.pid()}").error(
                "Process with PID [%s] did not terminate properly, sending SIGKILL.", self.pid()
            )
            self._send_signal(signal.SIGKILL)
        return self.wait()
