# Ansible Role: samba_ad_member

![GitHub](https://img.shields.io/github/license/jomrr/ansible-role-samba_ad_member)
![GitHub last commit](https://img.shields.io/github/last-commit/jomrr/ansible-role-samba_ad_member)
![GitHub issues](https://img.shields.io/github/issues-raw/jomrr/ansible-role-samba_ad_member)
[![dev](https://img.shields.io/github/actions/workflow/status/jomrr/ansible-role-samba_ad_member/dev.yml?branch=dev&label=dev)](https://github.com/jomrr/ansible-role-samba_ad_member/actions/workflows/dev.yml?query=branch%3Adev)
[![main](https://img.shields.io/github/actions/workflow/status/jomrr/ansible-role-samba_ad_member/main.yml?branch=main&label=main)](https://github.com/jomrr/ansible-role-samba_ad_member/actions/workflows/main.yml?query=branch%3Amain)

Join Samba AD members with winbind, RFC2307 identity mapping, and managed file
shares.

## Purpose

Join Linux file servers to Active Directory with jomrr.samba.samba_join_member,
run Samba and winbind, and manage shares with POSIX permissions or filesystem
NTACLs. The default ad backend reads domain-wide RFC2307 identities.

## Scope

### Managed

- Samba and winbind packages, member configuration, domain join, enabled and
  running services.
- System Kerberos through jomrr.krb5 and native winbind PAM/NSS integration
  through jomrr.pam.
- Optional machine keytab synchronization with AD principals and key versions;
  automatic application of machine GPOs by winbind.
- Stopped, disabled and masked NetBIOS name service; SMB uses TCP 445 by
  default.
- Winbind PAM packages and pam_winbind.conf with Kerberos authentication, cached
  logins and the platform cache type.
- Optional account-phase group restrictions passed to jomrr.pam.
- Authoritative Samba share definitions, static share roots, access/default
  POSIX ACL entries, and persistent SELinux directory labels.
- Optional filesystem NTACLs, ownership and inheritance for share roots, managed
  subfolders and existing contents.

### Not Managed

- AD users, groups, RFC2307 allocation, DNS resolver configuration, host
  identity, clock synchronization, or firewall rules.
- SSSD, domain leave, automatic rejoin or domain migrations.
- Share-level permissions (sharesec), AD home/profile path assignments, and
  Windows client GPOs.
- Client drive mappings, quotas, or storage mounts.

## Requirements

- Galaxy installs jomrr.krb5 and jomrr.pam through meta/requirements.yml when
  installing this role. For a Git checkout, run ansible-galaxy role install -r
  requirements.yml. Kerberos is configured before the join; native PAM
  integration follows the join and winbind startup. jomrr.pam must support
  pam_access_groups.
- Ansible Core >= 2.20; jomrr.samba >= 2.3.0 for samba_ntacl, ansible.posix >=
  2.0.0, and community.general >= 12.0.0.
- An existing AD domain, working AD DNS including SRV records, a stable
  hostname/FQDN, synchronized clocks, and connectivity to the DC. The role uses
  the system Samba Python bindings.
- Explicit keytab synchronization requires Samba >= 4.21 and a corrected
  testparm accepting multiple SPN specifiers. Debian 13 uses Samba >= 4.24 from
  trixie-backports, configured automatically by the role. All platforms use the
  same installed-version check and native configuration validation.
- Ubuntu is not supported. Ubuntu 26.04 ships Samba 4.23.6, whose testparm
  rejects the required combination of sync_spns and spn_prefixes=host with
  "unknown option 'spn_prefixes=host'". Neither resolute-backports nor
  Canonical's server-backports PPA currently provides a corrected Samba package.
  Third-party packages with a different service and package layout are not
  integrated by this role. Ubuntu can return to the platform matrix when a
  compatible package is available and passes the full scenario.
- A delegated join account and secret for the first join. Subsequent runs may
  omit the secret; the module checks local machine membership without contacting
  a DC.
- For ad, provisioned RFC2307 schema AND explicitly populated unique uidNumber
  values on users and gidNumber values on groups. With
  ad_unix_primary_group=true, also populate each user gidNumber with a mapped
  group GID. Provisioning RFC2307 does not assign these values.
- A filesystem supporting POSIX ACLs and extended attributes, including
  protected security.NTACL storage for the default acl_xattr module. Parent
  directories must allow intended users to traverse them.

## Dependencies

```yaml
collections:
  - name: ansible.posix
    version: '>=2.0.0'
  - name: community.general
    version: '>=12.0.0'
  - name: jomrr.samba
    version: '>=2.3.0'
roles:
  - name: jomrr.krb5
    src: https://github.com/jomrr/ansible-role-krb5.git
    scm: git
    version: main
  - name: jomrr.pam
    src: https://github.com/jomrr/ansible-role-pam.git
    scm: git
    version: main
```

## Role Variables

### `samba_ad_member_realm`

Type: `str`. Required: `true`.

AD DNS domain and Kerberos realm; immutable after joining.

### `samba_ad_member_domain`

Type: `str`. Required: `true`.

AD NetBIOS domain name; immutable after joining.

### `samba_ad_member_server`

Type: `str`. Required: `true`.

DNS hostname of an existing DC used for joining.

### `samba_ad_member_computer_ou`

Type: `str`. Required: `false`.

LDAP DN of the OU for new computer accounts; the OU must already exist. Omitted
or empty uses the domain's default computers container. Existing accounts are
not moved, even on a forced rejoin.

### `samba_ad_member_join_username`

Type: `str`. Required: `false`.

Domain account delegated permission to join computers.

Default:

```yaml
samba_ad_member_join_username: Administrator
```

### `samba_ad_member_join_password`

Type: `str`. Required: `false`.

Join account password from a secret store; required for the initial join or a
forced rejoin.

### `samba_ad_member_join_use_kerberos`

Type: `str`. Required: `false`.

Join authentication policy; desired permits NTLM fallback.

Default:

```yaml
samba_ad_member_join_use_kerberos: required
```

### `samba_ad_member_force_join`

Type: `bool`. Required: `false`.

Re-establish the machine account on every run; enable only for deliberate
repair.

Default:

```yaml
samba_ad_member_force_join: false
```

### `samba_ad_member_netbios_name`

Type: `str`. Required: `false`.

Member computer name, at most 15 characters; must match the host identity and
remain stable.

Default:

```yaml
samba_ad_member_netbios_name: '{{ ansible_facts.hostname | upper }}'
```

### `samba_ad_member_idmap_backend`

Type: `str`. Required: `false`.

Domain identity mapping backend; ad reads centrally assigned RFC2307 IDs.

Default:

```yaml
samba_ad_member_idmap_backend: ad
```

### `samba_ad_member_idmap_range`

Type: `str`. Required: `false`.

Inclusive domain UID/GID range for ad or rid; ad discards RFC2307 IDs outside
this range.

Default:

```yaml
samba_ad_member_idmap_range: 70000-99999
```

### `samba_ad_member_idmap_default_range`

Type: `str`. Required: `false`.

Disjoint writable tdb range for BUILTIN and unmapped domains with ad or rid.

Default:

```yaml
samba_ad_member_idmap_default_range: 65536-69999
```

### `samba_ad_member_idmap_autorid_range`

Type: `str`. Required: `false`.

Inclusive autorid pool replacing the separate tdb/domain ranges; only complete
rangesize blocks are usable.

Default:

```yaml
samba_ad_member_idmap_autorid_range: 65536-99999
```

### `samba_ad_member_idmap_autorid_rangesize`

Type: `int`. Required: `false`.

IDs per autorid domain range; reserve at least two whole ranges.

Default:

```yaml
samba_ad_member_idmap_autorid_rangesize: 10000
```

### `samba_ad_member_ad_unix_primary_group`

Type: `bool`. Required: `false`.

Read the primary GID from the user gidNumber instead of AD primaryGroupID.

Default:

```yaml
samba_ad_member_ad_unix_primary_group: true
```

### `samba_ad_member_ad_unix_nss_info`

Type: `bool`. Required: `false`.

Read unixHomeDirectory and loginShell from AD with the ad backend.

Default:

```yaml
samba_ad_member_ad_unix_nss_info: true
```

### `samba_ad_member_winbind_use_default_domain`

Type: `bool`. Required: `false`.

Allow unqualified domain names in NSS; false avoids local/domain name
collisions.

Default:

```yaml
samba_ad_member_winbind_use_default_domain: false
```

### `samba_ad_member_template_homedir`

Type: `str`. Required: `false`.

Home path for rid/autorid and AD accounts without unixHomeDirectory; does not
create directories.

Default:

```yaml
samba_ad_member_template_homedir: /home/%D/%U
```

### `samba_ad_member_template_shell`

Type: `str`. Required: `false`.

Login shell for rid/autorid and AD accounts without loginShell; does not
configure PAM.

Default:

```yaml
samba_ad_member_template_shell: /bin/bash
```

### `samba_ad_member_keytab_path`

Type: `path`. Required: `false`.

Compatibility default for samba_ad_member_keytab; new configurations can set
samba_ad_member_keytab directly.

Default:

```yaml
samba_ad_member_keytab_path: /etc/krb5.keytab
```

### `samba_ad_member_keytab`

Type: `str`. Required: `false`.

Machine keytab path, defaulting to samba_ad_member_keytab_path
(/etc/krb5.keytab). Use disabled to stop synchronization and keytab management
without deleting an existing file.

### `samba_ad_member_pam_winbind_options`

Type: `dict`. Required: `false`.

Native pam_winbind options; the platform cache type and disabled module home
creation are role-owned.

Default:

```yaml
samba_ad_member_pam_winbind_options:
  krb5_auth: true
  cached_login: true
```

### `samba_ad_member_login_groups`

Type: `list`. Required: `false`.

Groups allowed by the PAM account phase, as group SIDs or NSS names. Defaults to
the comma-separated require_membership_of in
samba_ad_member_pam_winbind_options. An empty list disables this restriction.

### `samba_ad_member_global_defaults`

Type: `dict`. Required: `false`.

Baseline global smb.conf options with scalar values;
samba_ad_member_global_options overrides individual entries. Role-owned
identity/idmap settings take precedence.

Default:

```yaml
samba_ad_member_global_defaults:
  kerberos method: secrets only
  sync machine password to keytab: /etc/krb5.keytab:account_name:sync_spns:spn_prefixes=host:sync_kvno:machine_password
  apply group policies: true
  server min protocol: SMB3
  server signing: mandatory
  server smb encrypt: required
  client signing: required
  map to guest: Never
  restrict anonymous: 2
  disable netbios: true
  smb ports: '445'
  load printers: false
  disable spoolss: true
  printing: bsd
  printcap name: /dev/null
  logging: file
  log file: /var/log/samba/log.samba
  log level: 1 auth_audit:4
  max log size: 10000
  winbind refresh tickets: true
  winbind offline logon: true
  winbind enum users: false
  winbind enum groups: false
```

### `samba_ad_member_global_options`

Type: `dict`. Required: `false`.

Global smb.conf options merged over samba_ad_member_global_defaults; supplied
keys override or extend the baseline. Values are scalars; role-owned
identity/idmap settings take precedence.

Default:

```yaml
samba_ad_member_global_options: {}
```

### `samba_ad_member_share_options`

Type: `dict`. Required: `false`.

Native options applied to every share and overridden by each share options
dictionary; scalar values, Samba lists as strings.

Default:

```yaml
samba_ad_member_share_options:
  browseable: true
  read only: true
  guest ok: false
  inherit acls: true
  map acl inherit: true
  store dos attributes: true
  vfs objects: full_audit acl_xattr streams_xattr recycle
  acl_xattr:ignore system acls: false
  recycle:repository: .recycle
  recycle:keeptree: true
  recycle:versions: true
  recycle:directory_mode: '0770'
  recycle:subdir_mode: '0770'
  full_audit:prefix: samba_audit|%u|%I|%S
  full_audit:success: connect disconnect create_file mkdirat renameat unlinkat fset_nt_acl
  full_audit:failure: all
  full_audit:syslog: false
```

### `samba_ad_member_share_owner`

Type: `str`. Required: `false`.

Default owner for POSIX-managed share roots; accepts local names, qualified AD
names, or numeric IDs.

Default:

```yaml
samba_ad_member_share_owner: root
```

### `samba_ad_member_share_group`

Type: `str`. Required: `false`.

Default group for POSIX-managed share roots; accepts local names, qualified AD
names, or numeric IDs.

Default:

```yaml
samba_ad_member_share_group: root
```

### `samba_ad_member_share_mode`

Type: `str`. Required: `false`.

Default mode for POSIX-managed share roots including the access ACL mask; keep
it consistent with named ACL permissions.

Default:

```yaml
samba_ad_member_share_mode: '0770'
```

### `samba_ad_member_share_acls`

Type: `list`. Required: `false`.

Default ACL entries for POSIX-managed share roots; item acls replaces this list.
Unlisted ACL entries are preserved.

Default:

```yaml
samba_ad_member_share_acls: []
```

### `samba_ad_member_share_setype`

Type: `str`. Required: `false`.

Persistent SELinux type for share directory trees on SELinux-enabled hosts.

Default:

```yaml
samba_ad_member_share_setype: samba_share_t
```

### `samba_ad_member_shares`

Type: `list`. Required: `false`.

Shares with permissions for their static root directory; removing entries
preserves stored data.

Default:

```yaml
samba_ad_member_shares: []
```

## Managed Files

- `/etc/krb5.conf and /etc/krb5.conf.d through jomrr.krb5`
- `Native PAM profiles and passwd/group NSS sources through jomrr.pam`
- `/etc/samba/smb.conf (complete file; previous version backed up)`
- `/etc/security/pam_winbind.conf (root:root, mode 0644, complete file with
  backup)`
- `Native account authorization profiles through jomrr.pam`
- `Machine keytab at samba_ad_member_keytab (default /etc/krb5.keytab; Samba
  owns its contents), unless disabled`
- `/etc/apt/sources.list.d/samba-backports.sources on Debian 13`
- `Static share roots declared in samba_ad_member_shares, with POSIX ACLs or
  filesystem NTACLs`
- `Subfolders and permissions declared under a share's ntacl, including
  configured propagation to existing contents`
- `Persistent SELinux file-context rules for share roots when SELinux is
  enabled`

## Check Mode

Ansible check mode predicts supported changes; the join module does not perform
a join.

- A full first-run check cannot resolve domain directory owners or validate a
  configuration before its packages and join exist. Run check mode against a
  converged member.
- NTACL checks require an existing share in smb.conf and its static root; check
  mode does not create either.
- Keytab checks read the active Samba configuration, local principal/KVNO
  metadata and AD; they do not create or synchronize keys.
- force_join=true deliberately rejoins on every normal run and is not
  idempotent. Leave it false during routine management.

## Service Behavior

Samba configuration and join changes restart winbind and Samba. Winbind becomes
available before AD directory owners and ACL principals are resolved.

### Handlers

- restart winbind
- restart samba
- relabel shared directories

## Security Notes

- See [Security considerations](docs/security.md) for security defaults,
  decisions and sources.

## Operational Notes

- The role passes samba_ad_member_realm and the enabled samba_ad_member_keytab
  to jomrr.krb5 as krb5_realm and krb5_default_keytab, and selects
  pam_provider=winbind for jomrr.pam. Other `krb5_` and `pam_` options can be
  set in inventory, including pam_mkhomedir and pam_authselect_force. Kerberos
  configuration changes do not trigger this role's handlers; smb.conf changes
  restart winbind and Samba.
- kerberos method=secrets only retains winbind's periodic machine-password
  rotation (machine password timeout defaults to 604800 seconds). The explicit
  sync machine password to keytab rule exports the machine account, host
  principals and AD SPNs with the AD KVNO after native password changes. After
  joining, each role run checks principals and KVNO and calls net ads keytab
  create only on drift. The DC must be reachable for this check. Samba owns key
  material and historical keys; the role enforces root:root 0600.
- Set samba_ad_member_keytab=disabled for members without a managed keytab. This
  renders disabled in the default synchronization option, skips keytab
  reconciliation and leaves existing files untouched. Remove an old keytab
  explicitly if it is no longer needed. samba_ad_member_keytab_path remains the
  compatibility default; samba_ad_member_keytab takes precedence when explicitly
  set.
- jomrr.pam owns the native PAM stack and passwd/group NSS sources.
  samba_ad_member_pam_winbind_options configures pam_winbind.conf with
  krb5_auth=true and cached_login=true. Offline logins also require winbind
  offline logon=true in the effective global options (enabled in
  samba_ad_member_global_defaults). The platform krb5_ccache_type overrides the
  dictionary: FILE on Debian or KEYRING on Red Hat/openSUSE, matching
  jomrr.krb5. Home creation is disabled in pam_winbind itself and belongs to
  pam_mkhomedir. Native PAM module arguments take precedence over
  pam_winbind.conf. No daemon restart is needed for this file; subsequent logins
  read it.
- samba_ad_member_login_groups defaults to the groups in pam_winbind.conf's
  require_membership_of. Set a list of group SIDs or NSS group names to choose
  different account-phase groups; [] disables this restriction. At least one
  group must match. Groups must resolve through NSS, including RFC2307 GIDs with
  the ad backend. Local accounts are exempt. Applications must include the
  system PAM account stack; separate PAM stacks and SMB authorization are
  unaffected. SSH server settings remain outside this role.
- The role manages each share root up to the first path component containing a
  Samba substitution: /srv/samba/profiles/%U/Documents manages
  /srv/samba/profiles. Root permission overrides apply there; shares using the
  same root must agree on the permission model and settings. The full path is
  preserved in smb.conf. The immediate parent is created first and managed with
  mode 0755; existing ownership is preserved.
- POSIX root permissions are non-recursive; removing a share preserves its data.
  Undeclared POSIX ACL entries are preserved: revoke entries with state: absent.
  An empty acls list applies no entries. The role takes the access ACL mask from
  the directory mode and does not recalculate it.
- A share's ntacl uses jomrr.samba.samba_ntacl and requires acl_xattr in its
  effective VFS stack. Explicit owner, group, mode and acls beside ntacl are
  rejected, including null values; role-wide POSIX defaults are ignored. Set
  ownership under ntacl.owner/group instead. Other NTACL options use the module
  defaults when omitted.
- Global options merge over samba_ad_member_global_defaults; share options merge
  over samba_ad_member_share_options. The share path and role-owned global
  identity/idmap settings take precedence over native options.

## Supported Platforms

| OS Family | Distribution | Version | Container Image |
| --------- | ------------ | ------- | --------------- |
| RedHat | AlmaLinux | latest | [jomrr/molecule-almalinux:latest](https://hub.docker.com/r/jomrr/molecule-almalinux) |
| Debian | Debian | latest | [jomrr/molecule-debian:latest](https://hub.docker.com/r/jomrr/molecule-debian) |
| RedHat | Fedora | latest | [jomrr/molecule-fedora:latest](https://hub.docker.com/r/jomrr/molecule-fedora) |
| Suse | OpenSuse Tumbleweed | latest | [jomrr/molecule-opensuse-tumbleweed:latest](https://hub.docker.com/r/jomrr/molecule-opensuse-tumbleweed) |

## Example Playbook

### Member without a machine keytab

Native machine-password rotation remains enabled; Samba authenticates with secrets.tdb.

```yaml
samba_ad_member_keytab: disabled
```

### Restrict system logins to AD groups

The account phase inherits these groups and also restricts SSH GSSAPI
and public-key logins.

```yaml
samba_ad_member_pam_winbind_options:
  krb5_auth: true
  cached_login: true
  require_membership_of: S-1-5-21-111111111-222222222-333333333-1100
# Optional independent account-phase policy:
# samba_ad_member_login_groups:
#   - 'EXAMPLE\Linux Admins'
```

### Join with RFC2307 identities

Minimal membership; the host resolver already uses AD DNS.

```yaml
---
- name: Configure AD file servers
  hosts: fileservers
  gather_facts: true
  roles:
    - role: jomrr.samba_ad_member
      samba_ad_member_realm: AD.EXAMPLE.COM
      samba_ad_member_domain: EXAMPLE
      samba_ad_member_server: dc1.ad.example.com
      samba_ad_member_join_password: "{{ vault_samba_join_password }}"
```

### Join into an organizational unit

Set the OU's LDAP DN alongside the join variables above. The OU must already exist.
This controls new computer account creation; existing accounts stay in their current
container, including during a forced rejoin.

```yaml
samba_ad_member_computer_ou: OU=Servers,DC=ad,DC=example,DC=com
```

### Send Samba logs to the systemd journal

Set individual global options without repeating the baseline. This changes
only the logging backend; authentication auditing and the other defaults
remain active. Additional native global options can be added to the same
dictionary. The installed Samba must support the systemd logging backend.

```yaml
samba_ad_member_global_options:
  logging: systemd
```

### Group drive with readers and writers

Both AD groups have gidNumber values inside the configured ad range.
Access ACLs control the root; default ACLs pass reader/writer permissions
to new content, including the common recycle bin.

```yaml
samba_ad_member_shares:
  - name: Projects
    path: /srv/samba/projects
    mode: '2770'
    acls:
      - {etype: group, entity: 'EXAMPLE\File Readers', permissions: r-x}
      - {etype: group, entity: 'EXAMPLE\File Writers', permissions: rwx}
      - {etype: user, permissions: rwx, default: true}
      - {etype: group, permissions: '---', default: true}
      - {etype: group, entity: 'EXAMPLE\File Readers', permissions: r-x,
         default: true}
      - {etype: group, entity: 'EXAMPLE\File Writers', permissions: rwx,
         default: true}
      - {etype: mask, permissions: rwx, default: true}
      - {etype: other, permissions: '---', default: true}
    options:
      comment: Shared projects
      valid users: '@"EXAMPLE\File Readers" @"EXAMPLE\File Writers"'
      read list: '@"EXAMPLE\File Readers"'
      write list: '@"EXAMPLE\File Writers"'
      create mask: '0660'
      directory mask: '0770'
      access based share enum: true
      hide unreadable: true
```

### Group drive with managed Windows filesystem ACLs

Each domain trustee needs an RFC2307 UID or GID in the configured range.
The share is writable; its filesystem NTACL grants readers read access
and writers modification rights.
`Confidential` has a protected DACL accessible only to File Admins.

`aces` is required. Optional `folders` maps relative paths to `aces`,
`protected`, `owner` and `group`; the module creates missing folders.
`owner` and `group` preserve current root ownership when omitted.
`propagate` accepts `none`, `inherit` (default) or `replace`;
`propagate_owner` accepts `none` (default) or `parent`.
See [Security considerations](docs/security.md) for the effect on existing permissions.

```yaml
samba_ad_member_shares:
  - name: Departments
    path: /srv/samba/departments
    options:
      read only: false
    ntacl:
      aces:
        - {trustee: 'EXAMPLE\File Admins', rights: full}
        - {trustee: 'EXAMPLE\File Writers', rights: modify}
        - {trustee: 'EXAMPLE\File Readers', rights: read_execute}
      folders:
        Confidential:
          protected: true
          aces:
            - {trustee: 'EXAMPLE\File Admins', rights: full}
```

### Home folders provisioned through ADUC

This example prepares the common root and leaves its Windows ACLs
to separate administration
following [Samba User Home Folders](https://wiki.samba.org/index.php/User_Home_Folders#Using_Windows_ACLs).
ADUC can then create the user's home folder and permissions when assigning
a path such as `\\server\users\alice`.

`Unix Admins` is an existing delegated administration group with a `gidNumber`
in the configured range. It provides initial access to configure the root ACLs.

```yaml
samba_ad_member_shares:
  - name: users
    path: /srv/samba/users
    owner: root
    group: 'EXAMPLE\Unix Admins'
    mode: '0770'
    acls: []
    options:
      read only: false
      csc policy: documents
      recycle:repository: '%U/.recycle'
```

### Roaming Windows profiles

This example leaves the common root's Windows ACLs to separate administration following
[Samba Roaming Windows User Profiles](https://wiki.samba.org/index.php/Roaming_Windows_User_Profiles#Using_Windows_ACLs),
including permission to create profile folders and private inheritance.
Use the same mapped administration group as in the home-folder example.
The shares remain browsable for initial ACL administration.

Assign `\\server\profiles\%USERNAME%` through AD or a Windows GPO, without
a profile-version suffix. Windows creates the versioned profile folders.
Keep profile storage separate from redirected Documents/Pictures; caching
is disabled on this share. Recycle repositories are private to each user.

```yaml
samba_ad_member_shares:
  - name: profiles
    path: /srv/samba/profiles
    owner: root
    group: 'EXAMPLE\Unix Admins'
    mode: '0770'
    acls: []
    options:
      read only: false
      csc policy: disable
      recycle:repository: '%U/.recycle'
```

### Btrfs snapshots for Windows Previous Versions

This layout assumes an existing Btrfs filesystem mounted at `/srv/samba`.
Create a dedicated live subvolume and keep its snapshots outside that
subvolume. Run these setup commands as root before applying the role:

```console
btrfs subvolume create /srv/samba/projects
install -d -m 0755 /srv/samba/.snapshots/projects
```

Start with the complete Projects share above, retaining its root permissions
and ACLs, and merge the shadow options below into its `options`.
Storage provisioning must manage permissions and SELinux labels for the
external snapshot directories. Establish file labels before creating
read-only snapshots. After the initial
permissions and data are in place, create a read-only snapshot as root:

```sh
btrfs subvolume snapshot -r /srv/samba/projects \
  "/srv/samba/.snapshots/projects/$(date -u +@GMT-%Y.%m.%d-%H.%M.%S)"
```

For example, the live file `/srv/samba/projects/report.txt` then has an
older version at
`/srv/samba/.snapshots/projects/@GMT-2026.01.01-00.00.00/report.txt`.
`shadow:basedir` equals the snapshotted subvolume, so Samba adds no extra
`projects/` component below the timestamp. Snapshot names use UTC and
periods between time fields, avoiding Windows-invalid colons.
`shadow:fixinodes` gives snapshot files distinct inode identifiers for
Windows restore/copy operations. The snapshot parent directories must
allow traversal; the snapshots retain the original POSIX and Windows ACLs.

In Windows Explorer, open the file or folder properties and select
**Previous Versions / Vorgängerversionen**. Open or copy a historical
version, or restore it when the live destination is writable. Read-only
Btrfs snapshots prevent modification of the historical data. Historical
ACLs remain in snapshots when live ACLs change; account and share access
policy must also cover access to older data.

`shadow_copy2` exposes snapshots that already exist. Snapshot schedules,
retention and Btrfs storage belong to separate storage management.
Snapshots are not recursive across nested subvolumes and do not replace
backups. The `btrfs` VFS module is optional for clone/compression offload;
its experimental FSRVP snapshot manipulation is not enabled here.
[Snapper's](https://doc.opensuse.org/documentation/tumbleweed/snapper/)
numeric `.snapshots/<id>/snapshot` layout cannot be substituted
unchanged for this timestamp layout.

Sources: [Samba shadow_copy2](https://www.samba.org/samba/docs/current/man-html/vfs_shadow_copy2.8.html),
[Samba btrfs](https://www.samba.org/samba/docs/current/man-html/vfs_btrfs.8.html),
[Btrfs subvolumes](https://btrfs.readthedocs.io/en/latest/btrfs-subvolume.html).

```yaml
# Merge into the Projects share's options dictionary:
options:
  vfs objects: full_audit shadow_copy2 acl_xattr streams_xattr recycle
  shadow:snapdir: /srv/samba/.snapshots/projects
  shadow:basedir: /srv/samba/projects
  shadow:format: '@GMT-%Y.%m.%d-%H.%M.%S'
  shadow:localtime: false
  shadow:sort: desc
  shadow:fixinodes: true
```

### Alternative backends

Choose before joining and storing data. These alternatives do not read RFC2307
IDs.

```yaml
# Deterministic RID mapping with the same range on every member:
samba_ad_member_idmap_backend: rid
samba_ad_member_idmap_range: 70000-99999
samba_ad_member_idmap_default_range: 65536-69999

# Alternatively, automatic local range allocation:
# samba_ad_member_idmap_backend: autorid
# samba_ad_member_idmap_autorid_range: 65536-99999
# samba_ad_member_idmap_autorid_rangesize: 10000
```

## References

- [Samba idmap_ad](https://www.samba.org/samba/docs/current/man-html/idmap_ad.8.html)
- [Samba idmap_rid](https://www.samba.org/samba/docs/current/man-html/idmap_rid.8.html)
- [Samba idmap_autorid](https://www.samba.org/samba/docs/current/man-html/idmap_autorid.8.html)
- [Samba autorid block allocation](https://github.com/samba-team/samba/blob/master/source3/winbindd/idmap_autorid.c)
- [login.defs defaults](https://man7.org/linux/man-pages/man5/login.defs.5.html)
- [Linux and systemd UID/GID ranges](https://systemd.io/UIDS-GIDS/)
- [Samba configuration options](https://www.samba.org/samba/docs/current/man-html/smb.conf.5.html)
- [Samba acl_xattr](https://www.samba.org/samba/docs/current/man-html/vfs_acl_xattr.8.html)
- [Samba streams_xattr](https://www.samba.org/samba/docs/current/man-html/vfs_streams_xattr.8.html)
- [Samba recycle](https://www.samba.org/samba/docs/current/man-html/vfs_recycle.8.html)
- [Samba full_audit](https://www.samba.org/samba/docs/current/man-html/vfs_full_audit.8.html)
- [Samba shadow_copy2](https://www.samba.org/samba/docs/current/man-html/vfs_shadow_copy2.8.html)
- [Windows file naming](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file)
- [pam_winbind configuration](https://www.samba.org/samba/docs/current/man-html/pam_winbind.conf.5.html)

## Author

[Jonas Mauer](https://github.com/jomrr)

## License

This project is licensed under the MIT License.
See [LICENSE](LICENSE) for the full license text.

Copyright (c) 2026 Jonas Mauer.
