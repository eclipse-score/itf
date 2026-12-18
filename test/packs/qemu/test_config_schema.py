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
from pathlib import Path

import pytest
from pydantic import ValidationError
from python.runfiles import runfiles

from score.itf.packs.qemu.config import QemuConfigModel, load_configuration


_VALID_BRIDGE_CONFIG = {
    "networks": [{"name": "tap0", "ip_address": "169.254.158.190", "gateway": "169.254.21.88"}],
    "ssh_port": 22,
    "qemu_num_cores": 2,
    "qemu_ram_size": "1G",
}

_VALID_PORT_FORWARDING_CONFIG = {
    "networks": [{"name": "lo", "ip_address": "127.0.0.1", "gateway": "127.0.0.1"}],
    "ssh_port": 2222,
    "qemu_num_cores": 2,
    "qemu_ram_size": "1G",
    "port_forwarding": [{"host_port": 2222, "guest_port": 22}],
}


def _resource_path(filename: str) -> str:
    return runfiles.Create().Rlocation(f"score_itf/test/resources/{filename}")


def test_sample_qemu_configs_validate() -> None:
    for filename in ("qemu_bridge_config.json", "qemu_port_forwarding_config.json"):
        load_configuration(_resource_path(filename))


def test_dlt_addresses_match_the_qemu_bridge() -> None:
    dlt = json.loads(Path(_resource_path("dlt_config.json")).read_text(encoding="utf-8"))
    bridge = json.loads(Path(_resource_path("qemu_bridge_config.json")).read_text(encoding="utf-8"))["networks"][0]
    assert dlt["host_ip"] == bridge["gateway"]
    assert dlt["target_ip"] == bridge["ip_address"]


def test_invalid_qemu_config_file_is_rejected(tmp_path) -> None:
    invalid = {"ssh_port": 22, "qemu_num_cores": 2, "qemu_ram_size": "1G"}
    invalid_config_file = tmp_path / "qemu_invalid.json"
    invalid_config_file.write_text(json.dumps(invalid), encoding="utf-8")
    with pytest.raises(ValueError):
        load_configuration(invalid_config_file)


def test_valid_bridge_config():
    model = QemuConfigModel.model_validate(_VALID_BRIDGE_CONFIG)
    assert model.ssh_port == _VALID_BRIDGE_CONFIG["ssh_port"]
    assert [n.name for n in model.networks] == [n["name"] for n in _VALID_BRIDGE_CONFIG["networks"]]


def test_valid_port_forwarding_config():
    model = QemuConfigModel.model_validate(_VALID_PORT_FORWARDING_CONFIG)
    assert len(model.port_forwarding) == len(_VALID_PORT_FORWARDING_CONFIG["port_forwarding"]) > 0


@pytest.mark.parametrize("machine", ["pc-x86_64", "virt-aarch64"])
def test_valid_qemu_machine_values(machine):
    config = {**_VALID_BRIDGE_CONFIG, "qemu_machine": machine}
    model = QemuConfigModel.model_validate(config)
    assert model.qemu_machine == machine


def test_default_qemu_machine_value_is_applied():
    model = QemuConfigModel.model_validate(_VALID_BRIDGE_CONFIG)
    assert model.qemu_machine == "pc-x86_64"


def test_invalid_qemu_machine_value_is_rejected():
    config = {**_VALID_BRIDGE_CONFIG, "qemu_machine": "virt-riscv64"}
    with pytest.raises(Exception):
        QemuConfigModel.model_validate(config)


def test_qemu_kernel_cmdline_is_accepted():
    cmdline = "root=/dev/vda1 rw console=ttyS0"
    config = {**_VALID_BRIDGE_CONFIG, "qemu_kernel_cmdline": cmdline}
    model = QemuConfigModel.model_validate(config)
    assert model.qemu_kernel_cmdline == cmdline


def test_missing_networks_is_rejected():
    config = {**_VALID_BRIDGE_CONFIG}
    del config["networks"]
    with pytest.raises(Exception):
        QemuConfigModel.model_validate(config)


def test_empty_networks_is_rejected():
    config = {**_VALID_BRIDGE_CONFIG, "networks": []}
    with pytest.raises(Exception):
        QemuConfigModel.model_validate(config)


def test_invalid_ip_address_is_rejected():
    config = {
        **_VALID_BRIDGE_CONFIG,
        "networks": [{"name": "tap0", "ip_address": "not-an-ip", "gateway": "169.254.21.88"}],
    }
    with pytest.raises(Exception):
        QemuConfigModel.model_validate(config)


def test_invalid_ssh_port_is_rejected():
    config = {**_VALID_BRIDGE_CONFIG, "ssh_port": 0}
    with pytest.raises(Exception):
        QemuConfigModel.model_validate(config)


def test_invalid_ram_size_is_rejected():
    config = {**_VALID_BRIDGE_CONFIG, "qemu_ram_size": "1GB"}
    with pytest.raises(Exception):
        QemuConfigModel.model_validate(config)


def test_unknown_keys_are_rejected():
    config = {**_VALID_BRIDGE_CONFIG, "unknown_key": "value"}
    with pytest.raises(Exception):
        QemuConfigModel.model_validate(config)


def test_default_ssh_auth_is_empty_root_password():
    model = QemuConfigModel.model_validate(_VALID_BRIDGE_CONFIG)
    assert model.ssh_auth.username == "root", "failed to validate model's ssh user"
    assert model.ssh_auth.password is None, "failed to validate the model's ssh password as empty"
    assert model.ssh_auth.pkey_path is None, "failed to validate the model's ssh pkey_path as empty"


def test_ssh_auth_user_and_password_is_accepted():
    config = {**_VALID_BRIDGE_CONFIG, "ssh_auth": {"username": "qnxuser", "password": "qnxuser"}}
    model = QemuConfigModel.model_validate(config)
    assert model.ssh_auth.username == "qnxuser", "failed to validate the model's ssh username"
    assert model.ssh_auth.password == "qnxuser", "failed to validate the model's ssh password"


def test_ssh_auth_key_is_accepted():
    config = {
        **_VALID_BRIDGE_CONFIG,
        "ssh_auth": {"username": "root", "pkey_path": "/home/user/.ssh/id_ed25519"},
    }
    model = QemuConfigModel.model_validate(config)
    assert model.ssh_auth.pkey_path == "/home/user/.ssh/id_ed25519", "failed to validate the model's ssh pkey_path"


def test_ssh_auth_unknown_keys_are_rejected():
    config = {**_VALID_BRIDGE_CONFIG, "ssh_auth": {"ldap": "ldap://localhost"}}
    with pytest.raises(ValueError):
        QemuConfigModel.model_validate(config)


def test_uefi_is_disabled_by_default():
    model = QemuConfigModel.model_validate(_VALID_BRIDGE_CONFIG)
    assert model.uefi is None


def test_uefi_code_and_vars_are_accepted():
    config = {**_VALID_BRIDGE_CONFIG, "uefi": {"code": "/fw/OVMF_CODE.fd", "vars": "/fw/OVMF_VARS.fd"}}
    model = QemuConfigModel.model_validate(config)
    assert model.uefi.code == "/fw/OVMF_CODE.fd"
    assert model.uefi.vars == "/fw/OVMF_VARS.fd"


@pytest.mark.parametrize("uefi", [{"code": "/fw/OVMF_CODE.fd"}, {"vars": "/fw/OVMF_VARS.fd"}])
def test_uefi_requires_code_and_vars(uefi):
    config = {**_VALID_BRIDGE_CONFIG, "uefi": uefi}
    with pytest.raises(Exception):
        QemuConfigModel.model_validate(config)


def test_user_network_is_accepted_with_port_forwarding() -> None:
    config = QemuConfigModel.model_validate(
        {
            **_VALID_PORT_FORWARDING_CONFIG,
            "user_network": {"subnet": "192.168.120.0/24", "guest_address": "192.168.120.20"},
        }
    )
    assert str(config.user_network.guest_address) == "192.168.120.20"


@pytest.mark.parametrize(
    "user_network",
    [
        {"subnet": "192.168.120.0/24", "guest_address": "10.0.2.15"},
        {"subnet": "192.168.120.20/24", "guest_address": "192.168.120.20"},
        {"subnet": "192.168.120.0/24"},
    ],
)
def test_invalid_user_network_is_rejected(user_network) -> None:
    with pytest.raises(ValidationError):
        QemuConfigModel.model_validate({**_VALID_PORT_FORWARDING_CONFIG, "user_network": user_network})


def test_user_network_requires_port_forwarding() -> None:
    user_network = {"subnet": "192.168.120.0/24", "guest_address": "192.168.120.20"}
    with pytest.raises(ValidationError, match="requires port_forwarding"):
        QemuConfigModel.model_validate({**_VALID_BRIDGE_CONFIG, "user_network": user_network})
