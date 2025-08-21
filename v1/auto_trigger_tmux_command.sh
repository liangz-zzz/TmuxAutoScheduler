#!/bin/bash
source ~/.bashrc

# 创建 tmux session
function create_tmux() {
    local session_name="$1"
    local startup_command="$2"

    if tmux has-session -t "$session_name" 2>/dev/null; then
        echo "Session '$session_name' already exists. Skipping creation."
    else
        echo "Creating session '$session_name' with command: $startup_command"
        tmux new-session -d -s "$session_name" "$startup_command"
    fi
}

# 向 tmux session 发送命令
function send_tmux_command() {
    local session_name="$1"
    local command="$2"

    # Send the message
    tmux send-keys -t "$session_name:0" "$command"
}

# 向 tmux session 发送命令
function send_tmux_enter() {
    local session_name="$1"

    # Send Enter to submit
    tmux send-keys -t "$session_name:0" C-m
}

function main() {
    local input_file="$1"

    if [[ ! -f "$input_file" ]]; then
        echo "File not found: $input_file"
        exit 1
    fi

    # 使用 file descriptor 3 来读取，保持更好控制
    exec 3< "$input_file"

    while true; do
        IFS= read -r session_name <&3 || break
        IFS= read -r claude_command <&3 || break
        IFS= read -r inner_command <&3 || break

        if [[ -z "$session_name" || -z "$claude_command" ]]; then
        echo "Skipping incomplete block"
        continue
        fi

        create_tmux "$session_name" "$claude_command"
        sleep 1.5  # 等待 session 启动
        send_tmux_command "$session_name" "$inner_command"
        sleep 1.5  # wait to send command
        send_tmux_enter "$session_name"
        # send two times
        send_tmux_enter "$session_name"
    done

    exec 3<&-
}

main "$@"
