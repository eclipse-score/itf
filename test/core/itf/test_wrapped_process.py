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
import time

import pytest

from score.itf.core.process.async_process import AsyncProcess
from score.itf.core.process.wrapped_process import WrappedProcess


class StoppedProcess(AsyncProcess):
    """Stopped process whose exit code becomes available after a delay."""

    def __init__(self, exit_code, exit_code_delay_s):
        self._exit_code = exit_code
        self._exit_code_available_at = time.monotonic() + exit_code_delay_s
        self.wait_calls = 0

    def pid(self):
        return 1234

    def is_running(self):
        return False

    def get_exit_code(self):
        if time.monotonic() < self._exit_code_available_at:
            return None
        return self._exit_code

    def stop(self):
        raise AssertionError("stop() must not be called for a process that is not running")

    def wait(self, timeout_s=15):
        self.wait_calls += 1
        deadline = time.monotonic() + timeout_s
        while self.get_exit_code() is None:
            if time.monotonic() > deadline:
                raise RuntimeError(f"Waiting for process to terminate timed out after {timeout_s} seconds")
            time.sleep(0.001)
        return self._exit_code

    def get_output(self):
        return ""


class FakeSpawner:
    def __init__(self, process):
        self.process = process

    def spawn(self, binary_path, args=None, cwd="/", **kwargs):
        return self.process


def test_exit_waits_for_exit_code_of_stopped_process():
    process = StoppedProcess(exit_code=0, exit_code_delay_s=0.2)

    start = time.monotonic()
    with WrappedProcess(FakeSpawner(process), "app") as wrapped:
        pass

    assert wrapped.ret_code == 0
    assert process.wait_calls == 1
    assert time.monotonic() - start < 5


def test_exit_does_not_wait_when_exit_code_is_available():
    process = StoppedProcess(exit_code=0, exit_code_delay_s=0)

    with WrappedProcess(FakeSpawner(process), "app") as wrapped:
        pass

    assert wrapped.ret_code == 0
    assert process.wait_calls == 0


def test_exit_reports_error_exit_code_published_late():
    process = StoppedProcess(exit_code=1, exit_code_delay_s=0.2)

    with pytest.raises(RuntimeError, match=r"exit code: \[1\]"):
        with WrappedProcess(FakeSpawner(process), "app"):
            pass


def test_exit_fails_when_exit_code_never_becomes_available():
    process = StoppedProcess(exit_code=0, exit_code_delay_s=3600)

    with pytest.raises(RuntimeError, match="timed out"):
        with WrappedProcess(FakeSpawner(process), "app", wait_timeout=0.1):
            pass
