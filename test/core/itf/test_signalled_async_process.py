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
    """Exits `sigterm_takes_s` after SIGTERM (never, if None) and at once on SIGKILL, on a fake clock."""

    def __init__(self, clock: list[float], sigterm_takes_s: float | None):
        self.clock = clock
        self.sigterm_takes_s = sigterm_takes_s
        self.signals: list[signal.Signals] = []
        self.exits_at: float | None = None

    def _send_signal(self, sig: signal.Signals) -> None:
        self.signals.append(sig)
        if sig == signal.SIGKILL:
            self.exits_at = self.clock[0]
        elif self.sigterm_takes_s is not None:
            self.exits_at = self.clock[0] + self.sigterm_takes_s

    def pid(self) -> int:
        return 42

    def is_running(self) -> bool:
        return self.exits_at is None or self.clock[0] < self.exits_at

    def get_exit_code(self) -> int:
        return 128 + self.signals[-1]

    def wait(self, timeout_s: float = 15) -> int:
        assert not self.is_running(), "wait() would time out"
        return self.get_exit_code()

    def get_output(self) -> str:
        return ""


@pytest.fixture(autouse=True)
def clock(mocker) -> list[float]:
    now = [0.0]
    fake_time = mocker.patch("score.itf.core.process.async_process.time")
    fake_time.monotonic.side_effect = lambda: now[0]
    fake_time.sleep.side_effect = lambda seconds: now.__setitem__(0, now[0] + seconds)
    return now


def test_a_process_that_exits_at_once_on_sigterm_costs_no_sleep(clock, caplog):
    process = FakeProcess(clock, sigterm_takes_s=0)

    assert process.stop() == 128 + signal.SIGTERM
    assert process.signals == [signal.SIGTERM]
    assert clock[0] == 0
    assert not caplog.records


def test_stop_returns_soon_after_the_process_exits_on_sigterm(clock, caplog):
    process = FakeProcess(clock, sigterm_takes_s=0.3)

    assert process.stop() == 128 + signal.SIGTERM
    assert process.signals == [signal.SIGTERM]
    assert clock[0] == pytest.approx(0.3, abs=0.1)
    assert not caplog.records


def test_a_process_that_ignores_sigterm_is_killed_after_five_seconds(clock, caplog):
    process = FakeProcess(clock, sigterm_takes_s=None)

    with caplog.at_level(logging.ERROR):
        assert process.stop() == 128 + signal.SIGKILL
    assert process.signals == [signal.SIGTERM, signal.SIGKILL]
    assert clock[0] == pytest.approx(5, abs=0.1)
    assert "sending SIGKILL" in caplog.text
