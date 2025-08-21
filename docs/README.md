# Auto Trigger System v2.0

一个现代化的自动触发系统，用于处理基于时间调度的文件和自动化工作流。系统采用模块化架构，具有安全增强、错误恢复、资源管理和全面的监控功能。

## 🚀 快速开始

### 1. 系统要求

- Python 3.8+
- Git
- Tmux
- 系统依赖：`psutil`, `pyyaml`

```bash
# 安装 Python 依赖
pip install psutil pyyaml

# 确认系统工具
git --version
tmux -V
```

### 2. 基本使用

```bash
# 使用默认配置运行
python scripts/auto_trigger/auto_trigger_v2.py

# 使用自定义配置
python scripts/auto_trigger/auto_trigger_v2.py --config /path/to/config.yaml

# 生成默认配置文件
python scripts/auto_trigger/auto_trigger_v2.py --generate-config config.yaml
```

## 📋 功能特性

### ✨ 核心功能
- **文件扫描与分类**：自动发现并分类待处理文件
- **时间调度**：基于文件路径中的时间戳进行调度
- **Git集成**：自动创建工作树和分支
- **Tmux会话管理**：创建和管理执行环境
- **资源管理**：自动清理和资源限制

### 🔒 安全特性
- **输入验证**：防止路径遍历和命令注入
- **命令清理**：安全的子进程执行
- **权限检查**：文件和目录权限验证

### 🛡️ 可靠性
- **错误恢复**：自动重试和回滚机制
- **资源清理**：防止资源泄漏
- **健康检查**：系统状态监控

## ⚙️ 配置系统

### 配置文件结构

系统使用 YAML 配置文件，支持以下配置选项：

```yaml
# Git 相关配置
git:
  base_branch: "main"                    # 基础分支
  worktree_base: "../auto_trigger_workspaces"  # 工作树目录
  remote_name: "origin"                  # 远程仓库名
  auto_fetch: true                       # 自动获取更新
  auto_rebase: true                      # 自动变基
  cleanup_stale_worktrees_hours: 24      # 清理过期工作树(小时)

# Tmux 会话管理
tmux:
  max_sessions: 10                       # 最大会话数
  session_ttl_hours: 24                  # 会话生存时间(小时)
  startup_delay: 1.5                     # 启动延迟(秒)
  command_delay: 1.5                     # 命令间延迟(秒)
  cleanup_old_sessions: true             # 清理旧会话
  send_enter_twice: true                 # 发送两次回车

# 安全设置
security:
  allowed_file_extensions: [".md"]       # 允许的文件扩展名
  allowed_directory_prefixes: ["docs/feature"]  # 允许的目录前缀
  max_file_path_length: 500              # 最大文件路径长度
  validate_commands: true                # 验证命令安全性
  sanitize_inputs: true                  # 输入清理

# 资源管理
resources:
  max_concurrent_operations: 5           # 最大并发操作数
  operation_timeout_seconds: 300         # 操作超时(秒)
  cleanup_interval_hours: 6              # 清理间隔(小时)
  max_disk_usage_mb: 1000                # 最大磁盘使用(MB)
  enable_resource_monitoring: true       # 启用资源监控

# 触发器类型配置
trigger_types:
  feature:
    root: "docs/feature"                 # 根目录
    claude_command: "export IS_SANDBOX=1 && git reset --hard origin/main && claude --dangerously-skip-permissions"
    inner_command: "/sc:implement {filename}, submit you commit and PR --with-tests"
    description: "功能实现触发器"
    enabled: true                        # 是否启用
    max_concurrent: 3                    # 最大并发数
    timeout_minutes: 30                  # 超时时间(分钟)
```

### 配置文件查找顺序

系统按以下顺序查找配置文件：
1. `--config` 参数指定的文件
2. `auto_trigger_config.yaml` (当前目录)
3. `config/auto_trigger.yaml`
4. `scripts/auto_trigger/config.yaml`
5. `~/.auto_trigger/config.yaml`

## 🚦 使用方式

### 命令行接口

```bash
# 基本运行
python auto_trigger_v2.py

# 使用自定义配置
python auto_trigger_v2.py --config my_config.yaml

# 生成会话命令到文件 (兼容性)
python auto_trigger_v2.py --output /tmp/sessions.txt

# 查看系统状态
python auto_trigger_v2.py --status

# 执行清理
python auto_trigger_v2.py --cleanup

# 生成默认配置
python auto_trigger_v2.py --generate-config config.yaml
```

### 环境变量覆盖

```bash
# 覆盖配置项
export AUTO_TRIGGER_GIT_BASE_BRANCH="develop"
export AUTO_TRIGGER_TMUX_MAX_SESSIONS="15"
export AUTO_TRIGGER_LOG_LEVEL="DEBUG"
export AUTO_TRIGGER_SECURITY_VALIDATE="true"

python auto_trigger_v2.py
```

## 📁 文件结构和调度

### 文件组织

系统处理以下目录结构的文件：

```
docs/
├── feature/
│   ├── 20250108120000/          # 时间戳目录 (YYYYMMDDHHMMSS)
│   │   └── user_auth.md         # 待处理文件
│   ├── 20250108150000/
│   │   └── payment_system.md
│   └── immediate_feature.md     # 立即处理的文件
```

### 时间调度

- **时间戳格式**：`YYYYMMDDHHMMSS` (年月日时分秒)
- **调度逻辑**：只有当前时间 >= 调度时间时才处理文件
- **立即处理**：没有时间戳目录的文件将立即处理

### 示例

```bash
# 创建一个在 2025年1月8日 12:00:00 处理的文件
mkdir -p docs/feature/20250108120000/
echo "# 用户认证功能" > docs/feature/20250108120000/user_auth.md

# 创建一个立即处理的文件
echo "# 紧急修复" > docs/feature/urgent_fix.md
```

## 🔧 系统组件

### 核心模块

| 模块 | 功能 | 说明 |
|------|------|------|
| `auto_trigger_v2.py` | 主系统 | 协调所有组件的执行 |
| `config_manager.py` | 配置管理 | YAML配置加载和验证 |
| `git_manager.py` | Git操作 | 工作树和分支管理 |
| `tmux_manager.py` | 会话管理 | Tmux会话创建和控制 |
| `file_scanner.py` | 文件扫描 | 文件发现和分类 |
| `security_validator.py` | 安全验证 | 输入验证和清理 |
| `error_handler.py` | 错误处理 | 错误恢复和重试 |
| `resource_manager.py` | 资源管理 | 资源跟踪和清理 |
| `monitoring.py` | 监控系统 | 日志和指标收集 |

### 工作流程

1. **初始化**：加载配置，初始化各个组件
2. **环境准备**：获取远程更新，变基到最新代码
3. **文件扫描**：发现未跟踪的文件，按类型分类
4. **时间过滤**：检查调度时间，过滤出需要处理的文件
5. **工作树创建**：为每个文件创建独立的工作树和分支
6. **会话执行**：创建Tmux会话，执行处理命令
7. **资源管理**：跟踪和清理创建的资源
8. **提交更改**：将处理结果提交到Git

## 📊 监控和日志

### 日志级别

- **DEBUG**：详细调试信息
- **INFO**：常规信息（默认）
- **WARNING**：警告信息
- **ERROR**：错误信息

### 监控指标

系统收集以下指标：
- 操作成功/失败率
- 资源使用情况（内存、磁盘、CPU）
- 会话数量和状态
- 处理文件数量
- 错误统计

### 健康检查

自动健康检查包括：
- 磁盘空间检查
- 内存使用检查
- 进程数检查
- 资源限制检查

## 🛠️ 故障排除

### 常见问题

#### 1. 配置文件未找到
```bash
# 错误：Configuration file not found
# 解决：生成默认配置或检查路径
python auto_trigger_v2.py --generate-config config.yaml
```

#### 2. Git操作失败
```bash
# 错误：Git worktree creation failed
# 解决：检查Git仓库状态和权限
git status
git worktree list
```

#### 3. Tmux会话创建失败
```bash
# 错误：Failed to create tmux session
# 解决：检查tmux是否安装和运行
tmux -V
tmux list-sessions
```

#### 4. 资源限制触发
```bash
# 警告：Resource limit warnings
# 解决：清理资源或调整限制
python auto_trigger_v2.py --cleanup
```

### 调试技巧

```bash
# 启用详细日志
export AUTO_TRIGGER_LOG_LEVEL="DEBUG"

# 检查系统状态
python auto_trigger_v2.py --status

# 手动清理资源
python auto_trigger_v2.py --cleanup

# 测试配置
python auto_trigger_v2.py --generate-config test_config.yaml
python auto_trigger_v2.py --config test_config.yaml --status
```

## 🔄 从旧版本迁移

### v1 到 v2 迁移指南

1. **备份现有配置**
```bash
cp scripts/auto_trigger/auto_trigger.py scripts/auto_trigger/auto_trigger_v1_backup.py
```

2. **生成新配置**
```bash
python scripts/auto_trigger/auto_trigger_v2.py --generate-config config.yaml
```

3. **迁移设置**
将 `auto_trigger.py` 中的 `CONFIG` 字典内容迁移到新的 YAML 配置文件

4. **测试新系统**
```bash
python scripts/auto_trigger/auto_trigger_v2.py --config config.yaml --status
```

5. **更新cron作业**
```bash
# 旧版本
0 */1 * * * cd /auto_trigger && python scripts/auto_trigger.py --output /tmp/task_list.txt

# 新版本
0 */1 * * * cd /auto_trigger && python scripts/auto_trigger/auto_trigger_v2.py --config config.yaml
```

## 📈 性能优化

虽然当前版本没有包含性能优化，但系统设计支持未来的性能增强：

- **并发处理**：可以轻松添加异步/并行文件处理
- **缓存机制**：Git操作结果缓存
- **连接池**：数据库和外部服务连接池
- **批量操作**：批量Git和文件系统操作

## 🤝 贡献和扩展

### 添加新的触发器类型

1. 在配置文件中添加新的触发器类型：
```yaml
trigger_types:
  bugfix:
    root: "docs/bugfix"
    claude_command: "claude --safe-mode"
    inner_command: "/sc:fix {filename}"
    description: "Bug修复触发器"
    enabled: true
```

2. 创建相应的目录结构和文件

### 自定义错误恢复策略

```python
from error_handler import ErrorRecoveryStrategy, AutoTriggerError

class CustomRecoveryStrategy(ErrorRecoveryStrategy):
    def can_recover(self, error: AutoTriggerError) -> bool:
        # 实现自定义判断逻辑
        return True
    
    def recover(self, error: AutoTriggerError) -> bool:
        # 实现自定义恢复逻辑
        return True

# 注册策略
error_handler.add_recovery_strategy(CustomRecoveryStrategy())
```

## 📄 许可证

本项目遵循项目根目录的许可证条款。

## 📞 支持

如有问题或建议，请通过以下方式联系：
- 创建 GitHub Issue
- 查看日志文件获取详细错误信息
- 使用 `--status` 命令检查系统状态