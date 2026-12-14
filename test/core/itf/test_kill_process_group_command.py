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
import os
import signal
import subprocess
import time

import pytest

from score.itf.core.process import kill_process_group_command


def _run(command: str) -> None:
    subprocess.run(["/bin/sh", "-c", command], check=True)


def _is_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_group_leader_takes_its_children_down():
    leader = subprocess.Popen(
        ["/bin/sh", "-c", "sleep 300 & echo $!; wait"], stdout=subprocess.PIPE, text=True, start_new_session=True
    )
    child = int(leader.stdout.readline())

    _run(kill_process_group_command(leader.pid, signal.SIGTERM))

    assert leader.wait(timeout=5) == -signal.SIGTERM
    deadline = time.monotonic() + 5
    while _is_alive(child) and time.monotonic() < deadline:
        time.sleep(0.05)  # the orphaned child is reaped by whoever adopted it
    assert not _is_alive(child)


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGKILL])
def test_process_outside_its_own_group_gets_the_signal_by_pid(sig):
    process = subprocess.Popen(["sleep", "300"])  # stays in the test runner's process group

    _run(kill_process_group_command(process.pid, sig))

    assert process.wait(timeout=5) == -sig
