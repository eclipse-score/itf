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

import pytest

from score.itf.core.process import SignalledAsyncProcess


class FakeProcess(SignalledAsyncProcess):
    """Exits on the first signal in `fatal_signals`, with the shell's exit code for it."""

    def __init__(self, fatal_signals: set[signal.Signals]):
        self.fatal_signals = fatal_signals
        self.signals: list[signal.Signals] = []
        self.running = True

    def _send_signal(self, sig: signal.Signals) -> None:
        self.signals.append(sig)
        if sig in self.fatal_signals:
            self.running = False

    def pid(self) -> int:
        return 42

    def is_running(self) -> bool:
        return self.running

    def get_exit_code(self) -> int:
        return 128 + self.signals[-1]

    def wait(self, timeout_s: float = 15) -> int:
        assert not self.running, "wait() would time out"
        return self.get_exit_code()

    def get_output(self) -> str:
        return ""


@pytest.fixture(autouse=True)
def no_sleep(mocker):
    return mocker.patch("score.itf.core.process.async_process.time")


def test_a_process_that_exits_on_sigterm_gets_no_sigkill(caplog):
    process = FakeProcess({signal.SIGTERM, signal.SIGKILL})

    assert process.stop() == 128 + signal.SIGTERM
    assert process.signals == [signal.SIGTERM]
    assert not caplog.records


def test_a_process_that_ignores_sigterm_is_killed_after_five_polls(no_sleep, caplog):
    process = FakeProcess({signal.SIGKILL})

    with caplog.at_level(logging.ERROR):
        assert process.stop() == 128 + signal.SIGKILL
    assert process.signals == [signal.SIGTERM, signal.SIGKILL]
    assert no_sleep.sleep.call_count == 5
    assert "sending SIGKILL" in caplog.text
