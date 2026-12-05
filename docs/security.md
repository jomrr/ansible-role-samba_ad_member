# Security considerations

These defaults target an AD member with winbind, private redirected folders and
group shares. The table records the choices and their reasons.

| Setting or measure | Decision and reason | Sources |
| --- | --- | --- |
| Minimum dialect | `SMB3` (alias SMB3_11); require modern clients. | [Samba] |
| Maximum dialect | Leave negotiated; avoid an unnecessary upper limit. | [Samba] |
| SMB encryption | Required globally, including private and group data. | [BSI] A15; [CIS 3] |
| Server/client signing | Require signatures on Samba connections. | [Samba]; [Windows] |
| Guest and anonymous IPC access | Deny; shares require authentication. | [Samba] |
| Authentication | ADS membership with winbind; verify Samba Kerberos tickets from machine secrets, retaining periodic password rotation. | [Samba] |
| System Kerberos | Invoke `jomrr.krb5` for the AD realm, DNS KDC discovery and default keytab path. | [Kerberos] |
| Machine keytab | Explicit synchronization to a root-owned 0600 keytab on native machine-password changes. | [Samba] |
| Machine GPOs | Enable application by winbind; AD administrators control linked policies. | [Samba] |
| Printing and NetBIOS | Disable unused services; SMB uses TCP 445. | [CIS 4] |
| Network access | Configure trusted networks and firewalls per site. | [BSI] A2 |
| Connection logs | `1 auth_audit:4`; bounded file rollover. | [Samba]; [CIS 8] |
| File permissions | Read-only shares by default; POSIX ACLs or declared NTACLs. | [BSI] A3; [CIS 3] |
| Windows ACL storage | Enable `acl_xattr`; retain POSIX enforcement. | [ACL module] |
| Alternate data streams | Enable `streams_xattr` for Windows metadata such as zone information. | [Streams] |
| Deleted files | One `.recycle` per share; access follows its users/groups. | [recycle] |
| File operation logs | Enable `full_audit` with explicit operations. | [Full audit] |
| Additional VFS modules | Explicit ordered stack and native options. | [BSI] A1/A10 |
| Identity mapping | RFC2307 `ad`; domain 70000-99999, catch-all 65536-69999. | [BSI] A6; [ID mapping]; [Login defaults] |
| Share administration | Generate and validate the complete smb.conf. | [BSI] A2/A5 |
| PAM integration | jomrr.pam owns native PAM/NSS selection and account group checks; this role owns pam_winbind.conf. | [Authselect]; [BSI] A6 |
| Offline logins | Enable cached PAM logins after successful online authentication. | [Samba]; [PAM Winbind] |
| DNS and time | Use existing AD infrastructure. | [BSI] A7-A9 |
| Backups | Preserve data, ACLs, xattrs, secrets and idmap state. | [BSI] A13 |

## Why some recommendations differ

[BSI] APP.3.4 A3 recommends retaining signing defaults unless local policy
differs. This role deliberately requires signing. A15 recommends SMB3 encryption
for higher protection needs; it is enabled by default here because the intended
shares contain private and group data. Windows CIS/STIG signing settings in the
[Microsoft mapping][Windows] support the same protection goal; their Windows
policy identifiers are not Linux configuration requirements. [CIS 3], [CIS 4]
and [CIS 8] provide general guidance for access, services and logging.

BSI A5 recommends registry-managed shares. This role instead owns smb.conf
through reviewed Ansible inventory and validates candidates with `testparm`.
Registry administration would introduce a second configuration authority.

## Machine credentials and policies

The role invokes `jomrr.krb5` with `samba_ad_member_realm` before joining.
It owns `/etc/krb5.conf` and `/etc/krb5.conf.d`, configures DNS SRV discovery
and explicit realm mappings, and disables DNS hostname canonicalization and
reverse lookups. Service names must match their AD SPNs. Its final include
retains distribution crypto policies while giving the managed single-valued
relations precedence over snippets.
`samba_ad_member_keytab` is passed as `krb5_default_keytab` when enabled,
keeping Samba exports and the Kerberos library on the same path. [Kerberos]

`kerberos method = secrets only` keeps winbind's periodic machine-password
rotation active. In Samba 4.25.1, the domain child schedules that rotation only
when `USE_KERBEROS_KEYTAB` is false. `secrets and keytab` makes it true and also
allows authentication paths to attempt reading the root-only keytab as an
unprivileged user. The role uses upstream's recommended `secrets only`
configuration and restricts keytab access to root. [Machine rotation];
[Kerberos method macros]; [Samba]

The explicit `sync machine password to keytab` rule exports the machine
account, AD SPNs and `host` principals with the AD key version. Samba updates
these keys during periodic rotation, `wbinfo --change-secret` and
`net ads changetrustpw`. After joining, the role compares principal names and
KVNO metadata with AD and invokes `net ads keytab create` only on drift.
Samba owns the keys; Ansible does not read or distribute machine passwords.
Check mode performs the metadata comparison without synchronization. [Samba]

With `samba_ad_member_keytab: disabled`, the default synchronization rule is
`disabled` and the role leaves existing keytabs untouched. Existing copies
contain credentials until their keys expire through rotation; remove files
that are no longer needed. This setting does not disable password rotation.
The synchronization option requires Samba 4.21 or newer. The configured rule
must also pass native `testparm` validation; older validators reject multiple
SPN specifiers. Debian 13 installs a corrected Samba version from Backports.

`apply group policies = yes` lets winbind apply supported machine policies at
startup and every 90-120 minutes. The selected AD policies may change local
system configuration; do not assign GPOs that compete with Ansible for smb.conf
or managed directory permissions. This does not configure Windows client folder
redirection or create/link GPOs. [Samba]

## ACLs and VFS modules

`acl_xattr:ignore system acls: false` keeps POSIX permission checks active while
Windows descriptors use the protected `security.NTACL` attribute. Changing that
attribute to `user.NTACL` would allow local tampering. The module forces
`inherit acls`, `dos filemode` and `force unknown acl user` on. In particular,
writers can change permissions through SMB. [ACL module]

Share-level permissions (`sharesec`) are administered outside this role.
Filesystem permissions use either the POSIX fields or a share's `ntacl` definition.
For NTACL-managed shares, only `samba_ntacl` writes ownership and permissions;
explicit POSIX fields are rejected and role-wide POSIX defaults are ignored.
Samba derives the POSIX permissions through the share's VFS stack. External
`chown`, `chmod` or `setfacl` can invalidate the stored descriptor and make Samba
fall back to a POSIX-derived descriptor. [ACL implementation]; [NTACL module]

The root's `aces` are authoritative and its DACL is protected from inheritance.
Managed `folders` inherit unless `protected: true`; their explicit ACEs are also
authoritative. Manual Windows ACL changes to these managed definitions are
overwritten on the next run. Domain trustees must have mapped RFC2307 IDs when
using `idmap_ad`. Check mode cannot detect every idmap-related write failure.
[NTACL module]

For other contents, `propagate: inherit` recomputes inherited ACEs while retaining
explicit ACEs and protected DACLs. `none` leaves their DACLs unchanged; `replace`
removes explicit ACEs and protection, replacing them with inherited permissions.
Use `replace` only when that replacement is intended. `propagate_owner: none`
preserves ownership; `parent` applies the nearest managed parent's owner and group.
These operations can traverse existing share contents. [NTACL module]

Without `ntacl`, Ansible reapplies only the declared POSIX root permissions.
Coordinate manual Windows ACL administration with those settings to avoid
invalidating stored descriptors. [ACL implementation]

Windows-only administration can explicitly select `ignore system acls: true`;
then SMB no longer enforces the Ansible POSIX policy. This is an alternative
access model, not a hardening switch. [ACL module]

The default stack is `full_audit acl_xattr streams_xattr recycle`. Configure
plugins through `vfs objects` in `samba_ad_member_share_options` or a share's
`options`; each
value replaces the complete stack. Keep `full_audit` first so client operations
are observed before `recycle` handles deletions. Additional modules may require
distribution packages.

`streams_xattr` stores alternate data streams, including client-supplied
`Zone.Identifier`, in `user.DosStream.*` extended attributes. Keep the module's
default prefix and stream-type storage. This supports retaining Windows zone
metadata; the module does not create or validate that metadata. Stream sizes
are limited by the filesystem's xattr capacity, so this is suitable for small
metadata streams rather than arbitrary NTFS stream sizes. Backups and local
file copies must preserve xattrs to retain the streams. [Streams]

Keep `streams_xattr` before `recycle`. The reverse order aborts the smbd process
when deleting a file with ADS on the tested Samba 4.24.6 systems: `recycle`
passes a named stream to an ordinary file rename operation. With the selected
order, Samba removes the streams before recycling the base file. Restoring
from `.recycle` recovers the ordinary file data without its ADS, including
`Zone.Identifier`. The role deliberately accepts this loss in exchange for
working file recycling and ADS support on live files. [Stream deletion];
[Streams implementation]; [Recycle implementation]

Recycle bins use `.recycle` relative to the share root, with versioning and
`0770` directory creation modes. This permits group access and inherited named
ACLs while excluding others. Samba creates the common group-drive bin on first
deletion; it and its nested paths inherit the drive's POSIX default ACLs and
setgid group ownership. No separate bin configuration is needed. Private shares
keep the bin inside the user's private directory. Redirected folders below a
common non-writable share root
use `%U/.recycle`. Recycled files retain their existing ownership and ACLs;
recycling does not make restricted files readable by every share user.
Reading a recycled file requires read access, restoring it into the live tree
requires write access. [recycle]; [Recycle implementation]

The destination must be writable by the deleting user on the same filesystem.
Creation modes and default ACL inheritance apply to new directories; they do not
repair existing directories. Creation or move failures can result in permanent
deletion. Previous repositories are not renamed or merged automatically.
Retention, space management and backups remain
separate responsibilities. [recycle]; [Recycle implementation]

`full_audit` logs selected successful opens, namespace and ACL changes, plus
failed VFS operations. `full_audit:syslog: false` routes records through Samba
logging at debug level 1. It does not record every successful I/O chunk; names
and paths in the records require appropriate access and retention controls.
Unknown operation names prevent share connections, so module changes require
functional verification as well as `testparm`. [Full audit]

The README's Btrfs example uses server-created read-only snapshots with
`shadow_copy2` for Windows Previous Versions. Historical permissions remain in
snapshots; current access policy and snapshot retention must account for this.
[Shadow copies]; [Btrfs]

## Deployment choices

The default ID ranges sit above the usual `login.defs` UID/GID maximum of 60000
and reserved IDs 65534/65535, and below the usual subordinate UID/GID allocation
starting at 100000. This avoids those default allocations; custom limits,
existing accounts and subordinate-ID assignments must still remain disjoint.
The `ad` backend filters existing RFC2307 IDs; it does not renumber accounts
outside the selected domain range. [Login defaults]; [Linux IDs]; [ID mapping]

The alternative `autorid` backend uses 65536-99999 with blocks of 10000 IDs.
Samba uses only complete blocks: three cover 65536-95535, leaving 4464 IDs unused.
BUILTIN and local/well-known SID mappings also consume blocks; additional
domains and RID extensions are limited by the remaining capacity. The upstream
block size of 100000 is too large for this pool. [Autorid]; [Autorid implementation]

Configure host allow/deny rules and the firewall from actual trusted IPv4/IPv6
networks. The role cannot infer a safe subnet. Protect and centrally collect
logs: the default file rotates to `.old` at 10000 KiB, which does not establish
retention or cover every file operation. Configure storage encryption, backups,
restoration tests and log retention separately. [BSI] A2/A13; [CIS 3]; [CIS 8]

`samba_ad_member_global_options` overrides individual entries in
`samba_ad_member_global_defaults`; omitted entries retain their baseline values.
Changing the logging backend therefore preserves the other security settings.
Explicit overrides can still weaken protections. Globally required encryption
cannot be relaxed by a share. Domain-user NTLM policy belongs on the DCs;
the member's `ntlm auth` setting controls local passdb authentication. [Samba]

Native PAM management uses `authselect` on Red Hat systems, `pam-auth-update`
on Debian and `pam-config` on openSUSE. It avoids editing generated
authentication files directly. [Authselect]; [Debian PAM]; [SUSE PAM]

In particular, `authselect select winbind` manages both NSS and PAM and enables
domain authentication for PAM consumers; it cannot merely add winbind to NSS.
PAM logins and automatic home creation are separate choices from SMB access.
The role invokes `jomrr.pam` with `pam_provider: winbind` after joining
and starting winbind. The dependency owns native profile and NSS selection.
This role owns `/etc/security/pam_winbind.conf`, enables Kerberos
authentication and selects FILE caches on Debian or persistent KEYRING
caches on Red Hat/openSUSE, matching `jomrr.krb5`. It installs the Winbind
PAM/NSS modules before invoking `jomrr.pam`.
`pam_mkhomedir` controls home creation; pam_winbind's own home creation stays
disabled. Native PAM module arguments take precedence over pam_winbind.conf.
The file is read on subsequent logins without restarting winbind. [Authselect];
[PAM Winbind]

`require_membership_of` in pam_winbind restricts password authentication,
but its account entry point does not repeat that group check. Therefore the
role also restricts the system PAM account phase through
`samba_ad_member_login_groups`. By default it inherits `require_membership_of`;
an explicit list replaces the account policy and `[]` disables it. Without
configured groups, this role adds no login restriction. [PAM Winbind source]

The account check uses `pam_access` and NSS group membership. Group SIDs are
resolved after the join; groups need working NSS mappings, including populated
RFC2307 GIDs with the `ad` backend. NSS resolves membership at login time;
Winbind caches can delay the effect of AD changes, particularly offline.
Unlike `require_membership_of`, this option accepts groups, not individual user
SIDs. Password logins must satisfy both configured policies. [PAM Access]

After winbind starts, this role resolves the configured group SIDs and NSS
names and passes the resulting names as `pam_access_groups` to `jomrr.pam`.
That role owns the account configuration, native profiles and local-user
exemption. Accounts in `/etc/passwd`, including root, remain exempt from this
group restriction. See the [PAM role] for platform behavior and requirements.

The restriction applies to services using the system PAM account stack,
including OpenSSH with `UsePAM yes`. Independent PAM stacks, SSH server
configuration and SMB authorization remain separate. [OpenSSH PAM]

`cached_login = yes` and `winbind offline logon = yes` enable PAM logins with
locally cached credentials after a successful online login. While offline,
the member cannot check current AD account restrictions or obtain a new TGT.
The offline credential cache is separate from the Kerberos ticket cache.
Set both options to false when online-only authentication is required.
[Samba]; [PAM Winbind]

[Samba]: https://www.samba.org/samba/docs/current/man-html/smb.conf.5.html
[ACL module]: https://www.samba.org/samba/docs/current/man-html/vfs_acl_xattr.8.html
[Streams]: https://www.samba.org/samba/docs/current/man-html/vfs_streams_xattr.8.html
[Stream deletion]: https://github.com/samba-team/samba/blob/samba-4.24.6/source3/smbd/close.c
[Streams implementation]: https://github.com/samba-team/samba/blob/samba-4.24.6/source3/modules/vfs_streams_xattr.c
[ACL implementation]: https://github.com/samba-team/samba/blob/master/source3/modules/vfs_acl_common.c
[ID mapping]: https://www.samba.org/samba/docs/current/man-html/idmap_ad.8.html
[Linux IDs]: https://systemd.io/UIDS-GIDS/
[Login defaults]: https://man7.org/linux/man-pages/man5/login.defs.5.html
[Autorid]: https://www.samba.org/samba/docs/current/man-html/idmap_autorid.8.html
[Autorid implementation]: https://github.com/samba-team/samba/blob/master/source3/winbindd/idmap_autorid.c
[recycle]: https://www.samba.org/samba/docs/current/man-html/vfs_recycle.8.html
[Recycle implementation]: https://github.com/samba-team/samba/blob/master/source3/modules/vfs_recycle.c
[Full audit]: https://www.samba.org/samba/docs/current/man-html/vfs_full_audit.8.html
[Shadow copies]: https://www.samba.org/samba/docs/current/man-html/vfs_shadow_copy2.8.html
[Btrfs]: https://btrfs.readthedocs.io/en/latest/btrfs-subvolume.html
[BSI]: https://www.bsi.bund.de/SharedDocs/Downloads/DE/BSI/Grundschutz/IT-GS-Kompendium_Einzel_PDFs_2023/06_APP_Anwendungen/APP_3_4_Samba_Edition_2023.pdf?__blob=publicationFile&v=3
[CIS 3]: https://cas8.docs.cisecurity.org/en/latest/source/Controls3/
[CIS 4]: https://cas8.docs.cisecurity.org/en/latest/source/Controls4/
[CIS 8]: https://cas8.docs.cisecurity.org/en/latest/source/Controls8/
[Windows]: https://learn.microsoft.com/en-us/azure/governance/policy/samples/guest-configuration-baseline-windows
[Authselect]: https://github.com/authselect/authselect/blob/master/src/man/authselect.8.adoc
[Debian PAM]: https://manpages.debian.org/testing/libpam-runtime/pam-auth-update.8.en.html
[SUSE PAM]: https://manpages.opensuse.org/Tumbleweed/pam-config/pam-config.8.en.html

[Machine rotation]: https://github.com/samba-team/samba/blob/samba-4.25.1/source3/winbindd/winbindd_dual.c
[Kerberos method macros]: https://github.com/samba-team/samba/blob/samba-4.25.1/source3/include/smb_macros.h

[Kerberos]: https://web.mit.edu/kerberos/krb5-latest/doc/admin/conf_files/krb5_conf.html

[PAM Winbind]: https://www.samba.org/samba/docs/current/man-html/pam_winbind.conf.5.html

[NTACL module]: https://github.com/jomrr/ansible-collection-samba/blob/v2.3.0/plugins/modules/samba_ntacl.py

[PAM Winbind source]: https://github.com/samba-team/samba/blob/samba-4.24.6/nsswitch/pam_winbind.c
[PAM Access]: https://man7.org/linux/man-pages/man8/pam_access.8.html
[OpenSSH PAM]: https://github.com/openssh/openssh-portable/blob/master/sshd_config.5
[PAM role]: https://github.com/jomrr/ansible-role-pam#security-notes
