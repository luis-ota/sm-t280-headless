# Interactive SSH logins attach to a persistent tmux session.
# Non-interactive commands (ssh tablet 'cmd', scp, scripts) are unaffected.
if [ -n "$SSH_CONNECTION" ] && [ -z "$TMUX" ] && [ -t 0 ] && [ -t 1 ] && command -v tmux >/dev/null 2>&1; then
    exec tmux new-session -A -s main
fi
