# Auto Trigger System 文件结构说明

## 📁 目录结构

```
scripts/auto_trigger/
├── v1/                          # 原始版本 (v1.0)
│   ├── auto_trigger.py          # 原始主脚本
│   ├── auto_trigger.sh          # 原始部署脚本
│   ├── auto_trigger_control.txt # 原始cron配置
│   └── auto_trigger_tmux_command.sh # 原始tmux管理
│
├── core/                        # 核心系统模块
│   ├── auto_trigger_v2.py       # 主系统协调器
│   ├── security_validator.py    # 安全验证模块
│   ├── error_handler.py         # 错误处理和恢复
│   ├── git_manager.py           # Git操作管理
│   ├── tmux_manager.py          # Tmux会话管理
│   ├── file_scanner.py          # 文件扫描和分类
│   └── resource_manager.py      # 资源管理和清理
│
├── config/                      # 配置管理
│   ├── config_manager.py        # 配置加载和验证
│   └── config.yaml              # 默认配置文件
│
├── monitoring/                  # 监控和日志
│   └── monitoring.py            # 结构化日志和监控
│
├── deployment/                  # 部署和调度
│   ├── scheduler.py             # 定时调度器
│   ├── deploy_v2.sh             # 部署脚本
│   └── auto_trigger_v2_control.txt # 新版cron配置
│
├── docs/                        # 文档
│   └── README.md                # 详细使用说明
│
├── STRUCTURE.md                 # 本文件 - 结构说明
└── __init__.py                  # Python包标识
```

## 🎯 各模块功能说明

### 🏗️ **core/ - 核心模块**
- **auto_trigger_v2.py**: 主系统协调器，整合所有功能模块
- **security_validator.py**: 输入验证、命令清理、防止注入攻击
- **error_handler.py**: 错误捕获、恢复策略、自动重试机制
- **git_manager.py**: Git仓库操作、工作树管理、分支创建
- **tmux_manager.py**: Tmux会话创建、命令执行、会话管理
- **file_scanner.py**: 文件发现、时间调度、分类处理
- **resource_manager.py**: 系统资源监控、自动清理、限制管理

### ⚙️ **config/ - 配置模块** 
- **config_manager.py**: YAML配置加载、验证、环境变量覆盖
- **config.yaml**: 系统默认配置模板

### 📊 **monitoring/ - 监控模块**
- **monitoring.py**: 结构化日志、指标收集、健康检查、告警

### 🚀 **deployment/ - 部署模块**
- **scheduler.py**: 定时调度器、cron解析、任务执行
- **deploy_v2.sh**: 自动化部署脚本 (cron/daemon/manual模式)
- **auto_trigger_v2_control.txt**: cron配置模板

### 📖 **docs/ - 文档**
- **README.md**: 完整的使用说明、配置参考、故障排除

### 📜 **v1/ - 历史版本**
- 保留原始版本用于参考和向后兼容

## 🔗 模块依赖关系

```mermaid
graph TD
    A[auto_trigger_v2.py] --> B[config_manager.py]
    A --> C[monitoring.py]
    A --> D[resource_manager.py]
    A --> E[git_manager.py] 
    A --> F[tmux_manager.py]
    A --> G[file_scanner.py]
    
    E --> H[security_validator.py]
    E --> I[error_handler.py]
    F --> H
    F --> I
    G --> H
    G --> I
    
    D --> B
    D --> C
    D --> I
    
    C --> B
    
    J[scheduler.py] --> B
    J --> C
    J --> A
```

## 🚦 如何使用不同入口

### 1. 直接运行主系统
```bash
python core/auto_trigger_v2.py --status
python core/auto_trigger_v2.py --cleanup
python core/auto_trigger_v2.py --config config/config.yaml
```

### 2. 使用调度器
```bash
python deployment/scheduler.py --status
python deployment/scheduler.py --run-once
python deployment/scheduler.py --daemon
```

### 3. 生成配置
```bash
python core/auto_trigger_v2.py --generate-config my_config.yaml
```

### 4. 部署到生产环境
```bash
# Cron模式
sudo SCHEDULER_MODE=cron bash deployment/deploy_v2.sh

# Daemon模式  
sudo SCHEDULER_MODE=daemon bash deployment/deploy_v2.sh
```

## 🔧 扩展指南

### 添加新功能模块
1. 在对应功能目录下创建模块文件
2. 更新相关的`__init__.py`文件
3. 在主系统中集成新模块
4. 更新配置和文档

### 自定义配置
1. 复制默认配置: `cp config/config.yaml my_config.yaml`
2. 修改配置项
3. 使用自定义配置运行: `--config my_config.yaml`

### 添加新的调度策略
1. 在`deployment/scheduler.py`中扩展调度逻辑
2. 更新配置中的调度选项
3. 测试新的调度模式

这个结构设计遵循了模块化、职责分离和易于维护的原则，每个模块都有明确的功能边界。