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

import json
from types import SimpleNamespace

import pytest

from score.itf.core import Session
from score.itf.core.engine.close import undetachable
from score.itf.packs.qemu.config import UserNetwork
from score.itf.packs.qemu.qemu import Qemu


def test_qemu_is_not_detachable(tmp_path):
    target = json.dumps(
        {"capabilities": {"platform": {"factory": "qemu.platform", "with": {"config_file": "qemu.json"}}}}
    )
    session = Session(target=target, run_dir=tmp_path, artifacts="none").resolve()
    try:
        assert "qemu.platform" in undetachable(session)
    finally:
        session.close()


def _build_qemu(
    mocker,
    *,
    machine="pc-x86_64",
    path_to_kernel_image=None,
    kernel_cmdline=None,
    rootfs=None,
    disk=None,
    network_adapters=None,
    port_forwarding=None,
    uefi_code=None,
    uefi_vars=None,
    user_network=None,
):
    if network_adapters is None:
        network_adapters = []
    if port_forwarding is None:
        port_forwarding = []

    mocker.patch("score.itf.packs.qemu.qemu.os.path.isfile", return_value=True)

    return Qemu(
        path_to_kernel_image=path_to_kernel_image,
        ram="1G",
        cores=2,
        machine=machine,
        network_adapters=network_adapters,
        port_forwarding=port_forwarding,
        rootfs=rootfs,
        kernel_cmdline=kernel_cmdline,
        disk=disk,
        uefi_code=uefi_code,
        uefi_vars=uefi_vars,
        user_network=user_network,
    )


def test_invalid_machine_is_rejected(mocker):
    mocker.patch("score.itf.packs.qemu.qemu.os.path.isfile", return_value=True)
    with pytest.raises(ValueError):
        Qemu(
            path_to_kernel_image=None,
            ram="1G",
            cores=2,
            machine="invalid-machine",
            network_adapters=[],
            port_forwarding=[],
            rootfs=None,
            kernel_cmdline=None,
            disk=None,
        )


@pytest.mark.parametrize(
    "machine,expected_machine_arg,expected_cpu",
    [
        ("pc-x86_64", "pc", "Cascadelake-Server-v5"),
        ("virt-aarch64", "virt,virtualization=true,gic-version=3", "cortex-a53"),
    ],
)
def test_machine_mapping_is_reflected_in_command(mocker, machine, expected_machine_arg, expected_cpu):
    qemu = _build_qemu(mocker, machine=machine)
    command = qemu._Qemu__build_qemu_command()

    machine_idx = command.index("-machine")
    cpu_idx = command.index("-cpu")

    assert command[machine_idx + 1] == expected_machine_arg
    assert command[cpu_idx + 1] == expected_cpu


def test_kernel_args_include_kernel_and_append(mocker):
    qemu = _build_qemu(
        mocker,
        path_to_kernel_image="/tmp/bzImage",
        kernel_cmdline="root=/dev/vda1 rw",
    )

    assert qemu._Qemu__kernel_args() == ["-kernel", "/tmp/bzImage", "-append", "root=/dev/vda1 rw"]


def test_kernel_args_are_empty_without_kernel_image(mocker):
    qemu = _build_qemu(mocker, kernel_cmdline="root=/dev/vda1 rw")

    assert qemu._Qemu__kernel_args() == []


def test_rootfs_args_include_arch_specific_block_device(mocker):
    qemu = _build_qemu(mocker, machine="virt-aarch64", rootfs="/tmp/rootfs.qcow2")

    assert qemu._Qemu__disk_args("/tmp/rootfs.qcow2", 0) == [
        "-device",
        "virtio-blk-device,drive=vd0",
        "-drive",
        "if=none,format=qcow2,file=/tmp/rootfs.qcow2,id=vd0",
    ]


def test_rootfs_args_are_empty_without_rootfs(mocker):
    qemu = _build_qemu(mocker)

    assert qemu._Qemu__disk_args(None, 0) == []


def test_disk_args_include_arch_specific_block_device(mocker):
    qemu = _build_qemu(mocker, machine="virt-aarch64", disk="/tmp/disk.qcow2")

    assert qemu._Qemu__disk_args("/tmp/disk.qcow2", 1) == [
        "-device",
        "virtio-blk-device,drive=vd1",
        "-drive",
        "if=none,format=qcow2,file=/tmp/disk.qcow2,id=vd1",
    ]


def test_disk_args_are_empty_without_disk(mocker):
    qemu = _build_qemu(mocker)

    assert qemu._Qemu__disk_args(None, 0) == []


def test_rootfs_and_disk_can_be_combined(mocker):
    qemu = _build_qemu(mocker, rootfs="/tmp/rootfs.qcow2", disk="/tmp/disk.qcow2")

    assert qemu._Qemu__disk_args("/tmp/rootfs.qcow2", 0) == [
        "-device",
        "virtio-blk-pci,drive=vd0",
        "-drive",
        "if=none,format=qcow2,file=/tmp/rootfs.qcow2,id=vd0",
    ]
    assert qemu._Qemu__disk_args("/tmp/disk.qcow2", 1) == [
        "-device",
        "virtio-blk-pci,drive=vd1",
        "-drive",
        "if=none,format=qcow2,file=/tmp/disk.qcow2,id=vd1",
    ]


def test_network_args_skip_loopback_and_use_machine_specific_device(mocker):
    qemu = _build_qemu(mocker, machine="virt-aarch64", network_adapters=["lo", "tap0"])

    assert qemu._Qemu__network_devices_args() == [
        "-netdev",
        "tap,id=t2,ifname=tap0,script=no,downscript=no",
        "-device",
        "virtio-net-device,netdev=t2,id=nic2,guest_csum=off",
    ]


def test_port_forwarding_args_are_built_from_forwarding_entries(mocker):
    qemu = _build_qemu(
        mocker,
        port_forwarding=[SimpleNamespace(host_port=2222, guest_port=22)],
    )

    assert qemu._Qemu__port_forwarding_args() == [
        "-netdev",
        "user,id=net1,hostfwd=tcp:127.0.0.1:2222-:22",
        "-device",
        "virtio-net-pci,netdev=net1",
    ]


def test_all_port_forwards_share_one_nic(mocker):
    qemu = _build_qemu(
        mocker,
        port_forwarding=[
            SimpleNamespace(host_port=2222, guest_port=22),
            SimpleNamespace(host_port=8000, guest_port=80),
        ],
    )

    assert qemu._Qemu__port_forwarding_args() == [
        "-netdev",
        "user,id=net1,hostfwd=tcp:127.0.0.1:2222-:22,hostfwd=tcp:127.0.0.1:8000-:80",
        "-device",
        "virtio-net-pci,netdev=net1",
    ]


def test_user_network_sets_subnet_and_guest_address(mocker):
    qemu = _build_qemu(
        mocker,
        port_forwarding=[
            SimpleNamespace(host_port=2210, guest_port=22),
            SimpleNamespace(host_port=8000, guest_port=8000),
        ],
        user_network=UserNetwork(subnet="192.168.120.0/24", guest_address="192.168.120.20"),
    )

    assert qemu._Qemu__port_forwarding_args() == [
        "-netdev",
        "user,id=net1,net=192.168.120.0/24"
        ",hostfwd=tcp:127.0.0.1:2210-192.168.120.20:22"
        ",hostfwd=tcp:127.0.0.1:8000-192.168.120.20:8000",
        "-device",
        "virtio-net-pci,netdev=net1",
    ]


def test_port_forwarding_args_are_empty_without_forwards(mocker):
    qemu = _build_qemu(mocker)

    assert qemu._Qemu__port_forwarding_args() == []


def test_a_qemu_that_was_not_started_is_not_running_and_stops_quietly(mocker):
    qemu = _build_qemu(mocker, path_to_kernel_image="ifs.img")
    assert qemu.is_running() is False
    qemu.stop()


def test_serial_backend_is_explicit_and_stdio_remains_the_default():
    settings = dict(
        path_to_kernel_image="ifs.img",
        ram="1G",
        cores=2,
        machine="pc-x86_64",
        network_adapters=[],
        port_forwarding=[],
        rootfs=None,
        kernel_cmdline=None,
        disk=None,
    )
    default = Qemu(**settings)._Qemu__build_qemu_command()
    assert default[default.index("-serial") + 1] == "mon:stdio"
    backend = "tcp:127.0.0.1:4444,server=on,wait=off"
    command = Qemu(**settings, serial_backend=backend)._Qemu__build_qemu_command()
    assert command[command.index("-serial") + 1] == backend


def test_uefi_args_are_empty_without_firmware(mocker):
    qemu = _build_qemu(mocker)

    assert qemu._Qemu__uefi_args() == []


def test_uefi_args_add_readonly_code_and_writable_vars_pflash(mocker):
    mocker.patch("score.itf.packs.qemu.qemu.get_image_format", side_effect=["raw", "qcow2"])
    qemu = _build_qemu(mocker, uefi_code="/fw/OVMF_CODE.fd", uefi_vars="/tmp/OVMF_VARS.qcow2")

    assert qemu._Qemu__uefi_args() == [
        "-drive",
        "if=pflash,unit=0,readonly=on,format=raw,file=/fw/OVMF_CODE.fd",
        "-drive",
        "if=pflash,unit=1,format=qcow2,file=/tmp/OVMF_VARS.qcow2",
    ]


@pytest.mark.parametrize(
    "uefi_code,uefi_vars",
    [("/fw/OVMF_CODE.fd", None), (None, "/tmp/OVMF_VARS.fd")],
)
def test_uefi_code_and_vars_must_be_set_together(mocker, uefi_code, uefi_vars):
    with pytest.raises(ValueError):
        _build_qemu(mocker, uefi_code=uefi_code, uefi_vars=uefi_vars)
