#!/bin/bash
# Starts one Galera node. All nodes know all peers.
#  - If any peer answers on the Galera port, this node joins it.
#  - If nobody answers and this is the designated bootstrap node, it starts a new cluster.
#    MariaDB itself refuses (safe_to_bootstrap) when this node was not the last one up.
#  - Otherwise it exits and the restart policy tries again, so it never starts a second cluster.
set -u
me=$(hostname)

# Optional encryption at rest (encryption.cnf), only when DB_ENCRYPTION_KEY is set. Same key on
# every node: rsync SST copies the encrypted files between nodes as they are.
if [ -n "${DB_ENCRYPTION_KEY:-}" ]; then
  case "$DB_ENCRYPTION_KEY" in
    *[!0-9a-fA-F]*) echo "pistas: DB_ENCRYPTION_KEY must be 64 hex characters"; exit 1 ;;
  esac
  if [ ${#DB_ENCRYPTION_KEY} -ne 64 ]; then echo "pistas: DB_ENCRYPTION_KEY must be 64 hex characters"; exit 1; fi
  mkdir -p /run/pistas
  printf '1;%s\n' "$DB_ENCRYPTION_KEY" > /run/pistas/keyfile
  chown -R mysql:mysql /run/pistas
  chmod 700 /run/pistas
  chmod 400 /run/pistas/keyfile
  cp /etc/mysql/pistas-encryption.cnf /etc/mysql/conf.d/zz-encryption.cnf
else
  rm -f /etc/mysql/conf.d/zz-encryption.cnf
fi
reachable=0
for peer in galera1 galera2 galera3; do
  [ "$peer" = "$me" ] && continue
  if (exec 3<>"/dev/tcp/$peer/4567") 2>/dev/null; then reachable=1; fi
done

extra=""
if [ "$reachable" = 0 ]; then
  if [ "$me" = "${BOOTSTRAP_NODE:-galera1}" ]; then
    echo "pistas: no peer reachable, bootstrapping a new cluster from $me"
    extra="--wsrep-new-cluster"
  else
    echo "pistas: no peer reachable and $me is not the bootstrap node, retrying shortly"
    sleep 5
    exit 1
  fi
fi
exec docker-entrypoint.sh mariadbd --wsrep-node-name="$me" --wsrep-node-address="$me" $extra
