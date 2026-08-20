#!/bin/bash
#
# Manual installation of samba-sysvol-replication on a Debian or Ubuntu domain
# controller. The Debian package is the reference method; this script exists for
# a controller without the package archive, and it installs the same files.
#
# It writes the following and nothing outside them. Every entry is declared in
# MODULE.yaml, which is what makes that claim checkable:
#
#   /usr/lib/python3/dist-packages/samba_sysvol_replication/   the module
#   /usr/share/samba-sysvol-replication/                       the driver
#   /usr/sbin/samba-sysvol-replication                         the entry point
#   /lib/systemd/system/samba-sysvol-replication.service       the pass
#   /lib/systemd/system/samba-sysvol-replication.timer         the schedule
#   /etc/hardensamba/samba-sysvol-replication/                 the configuration
#   /etc/sudoers.d/samba-sysvol-replication                    the inbound grant
#   /var/lib/samba-sysvol-replication/                         the run state
#   /var/lib/samba-sysvol-repl/                                the account's home
#   the service account samba-sysvol-repl, and its group
#
# Two things it touches that are not in that list, because they are not the
# module's: /etc/hardensamba, the directory every module's configuration sits
# under, created only if it is missing and never re-permissioned; and a
# transient .new file beside the
# sudoers fragment, which visudo validates before it is moved into place and
# which is removed on any exit.
#
# It does not enable the timer. Contract rule 4.2 makes enablement an explicit
# administrator action, or the job of hardensamba-roles.

set -euo pipefail

MODULE="samba-sysvol-replication"
trap 'rm -f "/etc/sudoers.d/.${MODULE}.new"' EXIT
ACCOUNT="samba-sysvol-repl"
ACCOUNT_HOME="/var/lib/${ACCOUNT}"
STATE_DIR="/var/lib/${MODULE}"
CONFIG_DIR="/etc/hardensamba/${MODULE}"
SHARE_DIR="/usr/share/${MODULE}"
UNIT_DIR="/lib/systemd/system"
PACKAGE_DIR="/usr/lib/python3/dist-packages"
SOURCE="$(cd "$(dirname "$0")" && pwd)"

if [ "$(id -u)" -ne 0 ]; then
    echo "${MODULE}: this installer must run as root" >&2
    exit 1
fi

# Everything below is used before the installer finishes. Missing any of them
# part way through, under set -e, would leave a half-installed controller.
missing=""
for needed in samba-tool install useradd groupadd visudo ssh-keygen rsync ssh; do
    command -v "${needed}" >/dev/null || missing="${missing} ${needed}"
done
if [ -n "${missing}" ]; then
    echo "${MODULE}: these commands are needed and were not found:${missing}" >&2
    echo "${MODULE}: nothing has been installed" >&2
    exit 1
fi

# pwsh runs the replication driver, not the installer, so a controller can be
# prepared before it is available. Say so rather than refusing to install.
command -v pwsh >/dev/null || echo "${MODULE}: warning: pwsh not found; a pass \
cannot run until it is installed. See docs/strategy.md." >&2

role="$(samba-tool testparm --suppress-prompt --parameter-name='server role' 2>/dev/null | tail -1)"
if [ "${role}" != "active directory domain controller" ]; then
    echo "${MODULE}: this machine is a '${role}', not a domain controller" >&2
    exit 1
fi

echo "${MODULE}: installing the module"
rm -rf "${PACKAGE_DIR:?}/samba_sysvol_replication"
install -d -m 0755 "${PACKAGE_DIR}/samba_sysvol_replication"
install -m 0644 "${SOURCE}"/src/samba_sysvol_replication/*.py \
    "${PACKAGE_DIR}/samba_sysvol_replication/"

install -d -m 0755 "${SHARE_DIR}"
install -m 0755 "${SOURCE}/powershell/Invoke-SysvolReplication.ps1" "${SHARE_DIR}/"

cat >"/usr/sbin/${MODULE}" <<'LAUNCHER'
#!/bin/sh
exec /usr/bin/python3 -m samba_sysvol_replication.cli "$@"
LAUNCHER
chmod 0755 "/usr/sbin/${MODULE}"

install -m 0644 "${SOURCE}/systemd/${MODULE}.service" "${UNIT_DIR}/"
install -m 0644 "${SOURCE}/systemd/${MODULE}.timer" "${UNIT_DIR}/"

echo "${MODULE}: creating the service account"
getent group "${ACCOUNT}" >/dev/null || groupadd --system "${ACCOUNT}"
getent passwd "${ACCOUNT}" >/dev/null || useradd --system --gid "${ACCOUNT}" \
    --home-dir "${ACCOUNT_HOME}" --shell /bin/sh --comment "SYSVOL replication" "${ACCOUNT}"
install -d -m 0700 -o "${ACCOUNT}" -g "${ACCOUNT}" "${ACCOUNT_HOME}" "${ACCOUNT_HOME}/.ssh"
if [ ! -f "${ACCOUNT_HOME}/.ssh/authorized_keys" ]; then
    install -m 0600 -o "${ACCOUNT}" -g "${ACCOUNT}" /dev/null "${ACCOUNT_HOME}/.ssh/authorized_keys"
fi
install -d -m 0700 "${STATE_DIR}"

echo "${MODULE}: delegating the inbound transfer"
umask 077
cat >"/etc/sudoers.d/.${MODULE}.new" <<SUDOERS
# Installed by ${MODULE}. The inbound half of a replication pass runs rsync as
# root on this controller, because SYSVOL carries POSIX ACLs and the
# security.NTACL extended attribute that only root can write, and the health
# check asks Samba whether those descriptors are still what it expects.
#
# Read this honestly: rsync running as root can read and write anywhere, so this
# grant is root-equivalent within rsync's reach. It is narrower than what the
# imported base wrote - no shell, no SETENV - but it is not unprivileged. Pinning
# it to the SYSVOL subtree with a forced command belongs to the packaging ticket,
# which can verify it against a live domain.
${ACCOUNT} ALL=(root) NOPASSWD: /usr/bin/rsync
${ACCOUNT} ALL=(root) NOPASSWD: /usr/bin/samba-tool ntacl sysvolcheck
SUDOERS
visudo -c -f "/etc/sudoers.d/.${MODULE}.new" >/dev/null
mv "/etc/sudoers.d/.${MODULE}.new" "/etc/sudoers.d/${MODULE}"
chmod 0440 "/etc/sudoers.d/${MODULE}"
umask 022

echo "${MODULE}: writing the configuration"
[ -d /etc/hardensamba ] || install -d -m 0755 /etc/hardensamba
install -d -m 0750 "${CONFIG_DIR}"
if [ -f "${CONFIG_DIR}/replication.conf" ]; then
    echo "${MODULE}: ${CONFIG_DIR}/replication.conf exists, left untouched"
else
    install -m 0640 "${SOURCE}/etc/replication.conf" "${CONFIG_DIR}/replication.conf"
fi
if [ ! -f "${CONFIG_DIR}/id_ed25519" ]; then
    ssh-keygen -q -t ed25519 -N "" -C "${MODULE}@$(hostname --short)" \
        -f "${CONFIG_DIR}/id_ed25519"
fi
chmod 0600 "${CONFIG_DIR}/id_ed25519"

systemctl daemon-reload

cat <<NEXT

${MODULE} is installed. The timer is not enabled, and nothing replicates yet.

Run this installer on every domain controller in the domain, then, on each of
them, authorise the other controllers to send:

  1. Append this line to ${ACCOUNT_HOME}/.ssh/authorized_keys on every OTHER
     controller, owned by ${ACCOUNT} and mode 0600:

restrict $(cat "${CONFIG_DIR}/id_ed25519.pub")

  2. Record the host key each of the other controllers presents. Read the
     expected fingerprint on that controller's own console first, so that the
     recording confirms an expectation rather than accepting whatever answers:

       ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub    # on the other one
       samba-sysvol-replication trust <other> --expect SHA256:...

  3. Check what this controller sees, and what a run would do:

       samba-sysvol-replication status
       samba-sysvol-replication plan

  4. Enable the schedule, on every controller:

       systemctl enable --now ${MODULE}.timer

NEXT
