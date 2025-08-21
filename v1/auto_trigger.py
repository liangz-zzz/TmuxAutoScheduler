import os
import shutil
import subprocess
import time
from datetime import datetime
import inspect
import argparse
import shlex

# 配置部分（可自定义扩展）
CONFIG = {
    "feature": {
        "root": "docs/feature",
        "claude_command": "export IS_SANDBOX=1 && git reset --hard origin/main && claude --dangerously-skip-permissions",
        "inner_command": "/sc:implement {filename}, submit you commit and PR --with-tests"
    }
}

BASE_BRANCH = "main"

SCRIPT_PATH = os.path.abspath(inspect.getfile(inspect.currentframe()))
SCRIPT_DIR = os.path.dirname(SCRIPT_PATH)
SCRIPT_NAME = os.path.splitext(os.path.basename(SCRIPT_PATH))[0]
LOG_FILE = os.path.join(SCRIPT_DIR, f"{SCRIPT_NAME}_trigger_history.md")
ROOT_PARENT = os.path.abspath(".")

def get_all_untracked_md_files():
    result = subprocess.run(["git", "ls-files", "--others", "--exclude-standard"], stdout=subprocess.PIPE, text=True)
    files = result.stdout.strip().split("\n")
    return [f for f in files if f.endswith(".md") and os.path.isfile(f)]

def file_tracked_in_any_branch(md_rel_path):
    try:
        result = subprocess.run(
            ["git", "log", "--all", "--pretty=format:", "--name-only", "--", md_rel_path],
            cwd=ROOT_PARENT,
            stdout=subprocess.PIPE,
            text=True,
        )
        return bool(result.stdout.strip())
    except subprocess.CalledProcessError:
        return False

def append_trigger_log(type_key, file_path, branch, worktree_path, command=None):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    filename = os.path.basename(file_path)
    log_entry = [
        f"### 🕒 {now_str}",
        f"- **类型**: `{type_key}`",
        f"- **文件**: `{os.path.join(ROOT_PARENT, file_path)}`",
        f"- **分支名**: `{branch}`",
        f"- **工作树目录**: `{worktree_path}`",
    ]
    if command:
        log_entry.append(f"- **执行命令**: `{command}`")
    log_entry.append("")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write("\n".join(log_entry))

def get_tmux_session_and_command(config, worktree_path, branch, filename):
    session_name = f"trigger_{branch.replace('/', '_')}"
    claude_command = config.get("claude_command", "claude")
    inner_command = config.get("inner_command", "").format(filename=filename)

    filedir = os.path.dirname(filename)
    abs_worktree_path = os.path.abspath(worktree_path)
    dst_full = os.path.join(abs_worktree_path, filedir)

    # 准备目录和复制文件夹
    os.makedirs(os.path.dirname(dst_full), exist_ok=True)
    shutil.copytree(filedir, dst_full, dirs_exist_ok=True)

    # 构造完整的 shell command
    command = f"cd {shlex.quote(abs_worktree_path)} && {claude_command}"

    return session_name, command, inner_command

def create_branch_and_worktree(file_path, type_key):
    no_ext = file_path[:-3]
    branch_name = f"{type_key}/{no_ext.replace('/', '-')}"
    worktree_path = f"../{type_key}/{no_ext}"

    print(f"🚀 创建分支 {branch_name}，工作树 {worktree_path}")

    subprocess.run(["git", "worktree", "add", worktree_path, "-b", branch_name], check=True)
    
    session_name, command, inner_command = get_tmux_session_and_command(CONFIG[type_key], worktree_path, branch_name, file_path)
    return file_path, session_name, command, inner_command

def process_files_by_type(file_paths_by_type):
    triggered_files = []
    for type_key, paths in file_paths_by_type.items():
        for path in paths:
            if not file_tracked_in_any_branch(path):
                file_path, session_name, command, inner_command = create_branch_and_worktree(path, type_key)
                triggered_files.append((file_path, session_name, command, inner_command))
            else:
                print(f"🔁 跳过已存在于分支历史中的文件：{path}")
    return triggered_files

def prepare_git_env():
    print("\n📥 Step 1: Fetch 最新远程代码...")
    subprocess.run(["git", "fetch"], check=True)

    print("🔄 Step 2: Rebase 当前分支到 origin/main...")
    subprocess.run(["git", "rebase", f"origin/{BASE_BRANCH}"], check=True)

    now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    trigger_branch = f"auto_trigger/{now_str}"
    print(f"🌿 Step 3: 创建并切换到新分支: {trigger_branch}")
    subprocess.run(["git", "checkout", "-b", trigger_branch], check=True)

    return trigger_branch


def commit_and_push_changes(triggered_files):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    # subprocess.run(["git", "add", LOG_FILE], check=True)
    for triggered_file in triggered_files:
        subprocess.run(["git", "add", f"{os.path.dirname(triggered_file[0])}/*"], check=True)
    subprocess.run(["git", "commit", "-m", f"auto trigger at {now_str}"], check=True)
    # subprocess.run(["git", "push", "-u", "origin", trigger_branch], check=True)
    # print(f"✅ 已提交并推送分支 {trigger_branch}")


def create_pull_request(trigger_branch):
    try:
        subprocess.run([
            "gh", "pr", "create",
            "--base", BASE_BRANCH,
            "--head", trigger_branch,
            "--title", f"Auto Trigger: {trigger_branch}",
            "--body", "This PR was auto-generated by trigger script."
        ], check=True)
        print("🚀 Pull Request 已成功创建")
    except subprocess.CalledProcessError:
        print("⚠️ 无法创建 PR，请确保已安装并登录 GitHub CLI（gh）")


def main(output_file:str):
    # trigger_branch = prepare_git_env()
    print(f"\n🚀 正在执行自动触发脚本...\n")

    all_files = get_all_untracked_md_files()
    file_paths_by_type = {key: [] for key in CONFIG}
    triggered_files = []

    for f in all_files:
        for key, info in CONFIG.items():
            if f.startswith(info["root"]):
                parts = os.path.normpath(f).split(os.sep)
                if len(parts) > 3 and parts[2].isdigit() and len(parts[2]) == 14:
                    scheduled_time = datetime.strptime(parts[2], "%Y%m%d%H%M%S")
                    if datetime.now() >= scheduled_time:
                        file_paths_by_type[key].append(f)
                        print(f"✅ 到达调度时间，准备处理: {f}")
                    else:
                        print(f"⏳ 跳过未到时间的文件: {f} (调度时间: {scheduled_time})")
                else:
                    file_paths_by_type[key].append(f)
    triggered_files = process_files_by_type(file_paths_by_type)
    if len(triggered_files) == 0:
        return
    with open(output_file, "w") as f:
        for (file_path, session_name, startup_command, inner_command) in triggered_files:
            f.write(f"{session_name}\n{startup_command}\n{inner_command}\n")
    commit_and_push_changes(triggered_files)
    # create_pull_request(trigger_branch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=str, required=True, help="Path to output sessions.txt")
    args = parser.parse_args()
    main(args.output)
