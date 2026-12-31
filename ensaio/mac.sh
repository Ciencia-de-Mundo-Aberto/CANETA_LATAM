mkdir -p /tmp/semgit; printf '#!/bin/sh\necho "git chamado: $*" >> /tmp/git-chamado\nexit 1\n' > /tmp/semgit/git; chmod +x /tmp/semgit/git
export PATH="/tmp/semgit:$HOME/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin" CANETA_REF="$ALVO" UV_PYTHON_PREFERENCE=only-managed
sh install.sh > /tmp/log 2>&1 &
for i in $(seq 1 60); do sleep 3; grep -q 'http://127' /tmp/log && break; done
sed 's/auth?t=.*/auth/' /tmp/log | tail -8; v=$("$HOME/.local/bin/caneta" --version); echo "$v"; cat /tmp/git-chamado 2>/dev/null
[ "$v" = "caneta 0.1.12" ] && [ ! -f /tmp/git-chamado ]
