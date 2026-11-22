#!/usr/bin/env bash
# Read-only diagnostics. Run from the bench root as its owner, not with sudo.
set -u
site="${1:-mysite}"
if [[ ! "$site" =~ ^[A-Za-z0-9._-]+$ ]] || [[ ! -d "sites/$site" ]]; then
  echo 'Run from your bench root and supply an existing site name.' >&2
  exit 2
fi
printf '\nDisk capacity and inodes\n'
df -h . /var/lib/mysql
df -i . /var/lib/mysql
printf '\nDatabase service\n'
systemctl is-active mariadb
systemctl is-enabled mariadb
printf '\nMemory\n'
free -h
printf '\nBench scheduler and workers\n'
bench doctor
printf '\nInstalled app versions\n'
bench version
printf '\nLocal backup filenames and sizes (not a restore verification)\n'
if [[ -d "sites/$site/private/backups" ]]; then
  du -sh "sites/$site/private/backups"
  find "sites/$site/private/backups" -maxdepth 1 -type f -printf '%TY-%Tm-%Td %TH:%TM %s %f\n' | sort | tail -10
fi
printf '\nThis check changes no data. Database table checks and off-server restore testing are separate.\n'
