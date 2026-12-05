#!/usr/bin/python
"""Reconcile a Samba member keytab using public net/testparm metadata commands."""

from __future__ import annotations

import configparser
import re
import shlex
from dataclasses import dataclass
from pathlib import Path

from ansible.module_utils.basic import AnsibleModule


def samba_list(value: str) -> list[str]:
    """Split Samba lists while retaining commas and spaces inside quotes."""
    lexer = shlex.shlex(value, posix=True)
    lexer.whitespace += ","
    lexer.whitespace_split = True
    lexer.commenters = ""
    return list(lexer)


def account_attributes(output: str) -> dict[str, list[str]]:
    """Read the selected LDAP attributes printed by net ads status."""
    attributes: dict[str, list[str]] = {}
    wanted = {
        "samaccountname", "msds-keyversionnumber", "serviceprincipalname", "userprincipalname"
    }
    for line in output.splitlines():
        name, separator, value = line.partition(": ")
        if separator and name.lower() in wanted:
            attributes.setdefault(name.lower(), []).append(value.strip())
    for name in ("samaccountname", "msds-keyversionnumber"):
        if len(attributes.get(name, [])) != 1:
            raise ValueError(f"AD must return exactly one {name} for the joined computer")
    return attributes


def keytab_versions(output: str) -> dict[str, int]:
    """Extract each principal's newest KVNO; historical keys remain allowed."""
    versions: dict[str, int] = {}
    for line in output.splitlines():
        if not line.strip() or line.startswith("Vno"):
            continue
        # net prints the enctype description in a 43-character padded column.
        match = re.fullmatch(r"\s*(-?\d+)  .{43} (.+)", line)
        if match is None:
            raise ValueError("Unexpected net ads keytab list output")
        principal = match[2].strip()
        version = int(match[1]) & 0xFFFFFFFF
        versions[principal] = max(version, versions.get(principal, 0))
    return versions


def sync_specification(sync: str, path: str) -> list[str]:
    """Select the synchronization entry for the role's managed keytab."""
    entries = [entry.split(":") for entry in samba_list(sync)]
    selected = [entry[1:] for entry in entries if entry[0] == path]
    if len(selected) != 1:
        raise ValueError(f"Configure exactly one sync machine password to keytab entry for {path}")
    if "machine_password" not in selected[0]:
        raise ValueError(f"The synchronization entry for {path} requires machine_password")
    return selected[0]


def prefix_hosts(settings: configparser.SectionProxy, spec: list[str]) -> list[str]:
    """Use Samba's documented host expansion for spn_prefixes."""
    domain = settings["realm"].lower()
    netbios = settings["netbios name"]
    hosts = [netbios, settings["dns hostname"] or f"{netbios.lower()}.{domain}"]
    if "netbios_aliases" in spec:
        for alias in samba_list(settings["netbios aliases"]):
            hosts.extend([alias, f"{alias.lower()}.{domain}"])
    if "additional_dns_hostnames" in spec:
        hosts.extend(samba_list(settings["additional dns hostnames"]))
    return hosts


def expected_versions(
    settings: configparser.SectionProxy, attributes: dict[str, list[str]], spec: list[str]
) -> dict[str, int]:
    """Compute principal/KVNO metadata without reading or deriving any keys."""
    principals: list[str] = []
    attribute_specs = {
        "sync_account_name": "samaccountname",
        "sync_upn": "userprincipalname",
        "sync_spns": "serviceprincipalname",
    }
    flags = {
        "sync_kvno", "sync_etypes", "machine_password",
        "netbios_aliases", "additional_dns_hostnames",
    }
    for option in spec:
        if option == "account_name":
            principals.append(f"{settings['netbios name']}$")
        elif option in attribute_specs:
            attribute = attribute_specs[option]
            if attribute not in attributes:
                raise ValueError(f"AD did not return {attribute}, required by {option}")
            principals.extend(attributes[attribute])
        elif option.startswith("spn_prefixes="):
            principals.extend(
                f"{prefix}/{host}"
                for prefix in option.split("=", 1)[1].split(",")
                for host in prefix_hosts(settings, spec)
            )
        elif option.startswith("spns="):
            principals.extend(option.split("=", 1)[1].split(","))
        elif option not in flags:
            raise ValueError(f"Unsupported keytab synchronization option: {option}")
    if not principals:
        raise ValueError("The managed keytab requires at least one principal specifier")
    kvno = int(attributes["msds-keyversionnumber"][0]) if "sync_kvno" in spec else 0xFFFFFFFF
    realm = settings["realm"]
    return {name if "@" in name else f"{name}@{realm}": kvno for name in principals}


@dataclass
class SambaCommands:
    """Execute Samba tools without shell interpolation or password arguments."""

    module: AnsibleModule
    config: str
    server: str

    def run(self, tool: str, arguments: list[str]) -> str:
        """Fail on native errors; return only stdout to the metadata parser."""
        executable = self.module.get_bin_path(tool, required=True)
        command = [executable]
        if tool == "net":
            command.extend([f"--configfile={self.config}", f"--server={self.server}"])
        else:
            command.append(self.config)
        status, output, error = self.module.run_command(command + arguments)
        if status != 0:
            self.module.fail_json(
                msg=f"{tool} {' '.join(arguments)} failed", rc=status, stderr=error
            )
        return str(output)

    def settings(self) -> configparser.SectionProxy:
        """Read effective native defaults as well as explicitly configured values."""
        parser = configparser.ConfigParser(interpolation=None, strict=False)
        parser.read_string(
            self.run("testparm", ["--suppress-prompt", "--verbose", "--section-name=global"])
        )
        return parser["global"]

    def versions(self, path: str) -> dict[str, int]:
        """Do not treat unreadable or corrupt keytabs as missing files."""
        try:
            Path(path).stat()
        except FileNotFoundError:
            return {}
        return keytab_versions(self.run("net", ["ads", "keytab", "list", path]))


def reconcile(module: AnsibleModule) -> None:
    """Inspect state, report check-mode drift, and synchronize only when needed."""
    path = str(module.params["path"])
    sync = str(module.params["sync"])
    if sync.strip().lower() in ("", "disabled"):
        module.exit_json(changed=False, path=path, enabled=False)
    commands = SambaCommands(module, str(module.params["config"]), str(module.params["server"]))
    settings = commands.settings()
    attributes = account_attributes(commands.run("net", ["ads", "status", "--machine-pass"]))
    desired = expected_versions(settings, attributes, sync_specification(sync, path))
    observed = commands.versions(path)
    changed = observed != desired
    if changed and not module.check_mode:
        commands.run("net", ["ads", "keytab", "create", "--machine-pass"])
        observed = commands.versions(path)
        if observed != desired:
            module.fail_json(
                msg="Keytab synchronization did not produce the configured principals and AD KVNO",
                changed=True, path=path, expected=desired, observed=observed,
            )
    if observed:
        file_args = module.load_file_common_arguments(module.params)
        changed = module.set_fs_attributes_if_different(file_args, changed)
    module.exit_json(
        changed=changed, path=path, enabled=True,
        ad_kvno=int(attributes["msds-keyversionnumber"][0]),
        principals=sorted(desired), observed=observed,
    )


def main() -> None:
    """Ansible module entry point."""
    module = AnsibleModule(
        argument_spec={
            "path": {"type": "path", "required": True},
            "config": {"type": "path", "default": "/etc/samba/smb.conf"},
            "server": {"type": "str", "required": True},
            "sync": {"type": "str", "required": True},
        },
        add_file_common_args=True,
        supports_check_mode=True,
    )
    try:
        reconcile(module)
    except (OSError, ValueError, configparser.Error) as error:
        module.fail_json(msg=str(error))


if __name__ == "__main__":
    main()
