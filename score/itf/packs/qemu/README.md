<!--
*******************************************************************************
Copyright (c) 2025 Contributors to the Eclipse Foundation
See the NOTICE file(s) distributed with this work for additional
information regarding copyright ownership.
This program and the accompanying materials are made available under the
terms of the Apache License Version 2.0 which is available at
https://www.apache.org/licenses/LICENSE-2.0
SPDX-License-Identifier: Apache-2.0
*******************************************************************************
-->

# QEMU pack

A QEMU machine as the platform, with its console, endpoint and login.

**Bazel:** `//score/itf/packs/qemu`. Packs load from the labels of a target file (`qemu.<name>`); never import one pack from another.

| Label | Kind | Contract | What |
|---|---|---|---|
| `qemu.platform` | capability factory | `platform.instance` | the machine |
| `qemu.endpoint` | capability factory | `descriptor.endpoint` | where the machine is reached |
| `qemu.credentials` | capability factory | `descriptor.credentials` | the machine's login |
| `qemu.console` | capability factory | `exec.console` | the serial console |
| `qemu.start` | action | `platform.up` | boot the machine |
| `qemu.open_console` | action | `console.open` | open the console |

**Host prerequisites**

The platform setting `serial_backend` defaults to `mon:stdio`. A target may select a QEMU TCP UART,
for example `tcp:127.0.0.1:4444,server=on,wait=on`, and connect `serial.console` to
`socket://127.0.0.1:4444`. Use a project action and target relationships to open that connection after
QEMU starts; `wait=on` holds the guest until the recorder attaches. In that composition the serial pack,
not `qemu.console`, owns UART recording and commands. The QEMU process's stdio panic watcher does not
observe a UART redirected to another backend. The native integration example is
`test/integration/targets/observability/qnx.itf.yaml` with its serial override.

Configured `port_forwarding` binds host ports to `127.0.0.1`, not every host interface.
All forwards share one user-mode NIC. By default QEMU gives that network 10.0.2.0/24 and forwards to
the guest at 10.0.2.15. A guest image with a fixed address sets `user_network`, for example
`{"subnet": "192.168.120.0/24", "guest_address": "192.168.120.20"}`.

A `uefi` entry in the QEMU configuration file (`code` and `vars` firmware paths) boots the guest through UEFI.
The platform boots a copy of `vars`, kept across restarts like the overlays and deleted when the platform
closes, so the original variable store is never modified.

`--itf-keep` and `itf up --detach` are refused for QEMU. The process is owned and reaped by the session,
its console uses parent-owned streams, and a fresh session cannot recover its process and overlays. Supporting
detachment requires independent console/process handling and persistent identity and cleanup for the overlays.

- qemu-system-* and qemu-img
- /dev/kvm for acceleration
- tap networking runs under //scripts:run_under_qemu

**Target file excerpt**

```yaml
capabilities:
  platform:
    factory: qemu.platform
    with:
      config_file: qemu.json
  console: qemu.console
goals:
  - console.open
  - platform.up
relations:
  - state: platform.up
    after:
      - console.open
```

The console records from before boot, so the target file says that it opens first: the pack does not know a console role exists.
