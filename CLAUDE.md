# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Development Commands

### Core Commands
```bash
# Run the auto trigger system with default config
python core/auto_trigger_v2.py

# Run with custom config
python core/auto_trigger_v2.py --config path/to/config.yaml

# Check system status
python core/auto_trigger_v2.py --status

# Cleanup resources (worktrees, tmux sessions)
python core/auto_trigger_v2.py --cleanup

# Generate default configuration file
python core/auto_trigger_v2.py --generate-config my_config.yaml

# Run scheduler directly
python deployment/scheduler.py --status
python deployment/scheduler.py --run-once
python deployment/scheduler.py --daemon
```

### Testing & Code Quality
```bash
# Install development dependencies
pip install -e .[dev]

# Run tests
pytest tests/ -v

# Run tests with coverage
pytest --cov=core --cov=config --cov=monitoring tests/

# Code formatting
black core/ config/ monitoring/ deployment/

# Code linting
flake8 core/ config/ monitoring/ deployment/

# Type checking
mypy core/ config/ monitoring/ deployment/
```

### Deployment
```bash
# Deploy in cron mode (recommended)
sudo SCHEDULER_MODE=cron bash deployment/deploy_v2.sh

# Deploy in daemon mode
sudo SCHEDULER_MODE=daemon bash deployment/deploy_v2.sh

# Deploy in manual mode
sudo SCHEDULER_MODE=manual bash deployment/deploy_v2.sh
```

### Package Management
```bash
# Install as package
pip install -e .

# Use console scripts
auto-trigger --status
auto-trigger-scheduler --status
```

## Architecture Overview

This is a modular auto-trigger system that monitors file directories and executes scheduled tasks using tmux sessions and git worktrees.

### Core System Flow
1. **FileScanner** discovers files in configured directories (e.g., `docs/feature/`, `docs/debug/`)
2. **SecurityValidator** validates all inputs for safety
3. **GitManager** creates isolated worktrees for each task
4. **TmuxManager** executes commands in isolated tmux sessions
5. **ResourceManager** handles cleanup and resource limits
6. **MonitoringSystem** provides structured logging and metrics

### Key Components

#### Main Coordinator (`core/auto_trigger_v2.py`)
- `AutoTriggerSystem` class orchestrates all components
- Handles command-line arguments and main execution flow
- Integrates all managers and systems

#### File Processing (`core/file_scanner.py`)
- `FileScanner` class discovers and categorizes files
- Supports time-based scheduling (files named with timestamps: `20250108120000`)
- Handles immediate processing for non-scheduled files
- Returns `FileInfo` objects with metadata

#### Git Operations (`core/git_manager.py`)
- `GitManager` class handles all git operations
- Creates and manages isolated worktrees for each task
- Handles branch creation, cleanup, and repository state
- Uses `WorktreeInfo` dataclass for worktree metadata

#### Tmux Management (`core/tmux_manager.py`)
- `TmuxManager` class manages tmux sessions
- Creates isolated sessions for each task execution
- Handles command execution with proper escaping
- Manages session lifecycle and cleanup
- Uses `SessionInfo` and `SessionCommand` dataclasses

#### Configuration (`config/config_manager.py`)
- `ConfigManager` loads and validates YAML configuration
- `AutoTriggerConfig` main config dataclass with nested configs:
  - `GitConfig` - git settings
  - `TmuxConfig` - tmux session settings  
  - `SchedulingConfig` - scheduling and timing
  - `SecurityConfig` - security and validation rules
  - `LoggingConfig` - logging configuration
  - `MonitoringConfig` - metrics and health checks
  - `ResourcesConfig` - resource limits
  - `TriggerTypeConfig` - trigger type definitions

#### Security (`core/security_validator.py`)
- `SecurityValidator` class validates all inputs
- Sanitizes file paths, command arguments, branch names
- Prevents path traversal and command injection
- Enforces configured security policies

#### Error Handling (`core/error_handler.py`)
- Custom exceptions: `AutoTriggerError`, `GitOperationError`, `TmuxOperationError`, etc.
- `ErrorHandler` class with retry logic and recovery strategies
- `@retry_on_error` decorator for automatic retries
- `@error_context` decorator for error context tracking

#### Resource Management (`core/resource_manager.py`)
- `ResourceManager` handles system resource monitoring
- `ManagedResource` context manager for resource cleanup
- Tracks disk usage, memory, concurrent operations
- Automatic cleanup of stale resources

#### Monitoring (`monitoring/monitoring.py`)
- `MonitoringSystem` provides structured logging
- JSON log format with contextual information
- Metrics collection and health checks
- Integration with system monitoring tools

### Scheduling Modes

The system supports three scheduling modes:

1. **Cron Mode** (`SCHEDULER_MODE=cron`):
   - Uses system cron for scheduling
   - Most reliable for production
   - Configured via `/etc/cron.d/auto-trigger-v2-cron`

2. **Daemon Mode** (`SCHEDULER_MODE=daemon`):
   - Runs as systemd service
   - Continuous monitoring
   - Better for development/testing

3. **Manual Mode** (`SCHEDULER_MODE=manual`):
   - On-demand execution only
   - No automatic scheduling

### File Processing Logic

Files are processed based on their location and naming:

- **Scheduled Files**: `docs/feature/20250108120000/feature.md`
  - Timestamp format: `YYYYMMDDHHMMSS`
  - Processed at specified time
  
- **Immediate Files**: `docs/feature/urgent_fix.md`
  - No timestamp in path
  - Processed immediately when discovered

### Configuration Structure

The main config file (`config/config.yaml`) defines:

- **Trigger Types**: Define different processing categories (feature, debug, bugfix, etc.)
- **Security Rules**: File extensions, path prefixes, length limits
- **Resource Limits**: Max concurrent operations, timeouts, disk usage
- **Git Settings**: Branch management, worktree locations
- **Tmux Settings**: Session management, command execution
- **Monitoring**: Logging levels, metrics, health checks

### Error Recovery

The system includes comprehensive error handling:

- **Automatic Retries**: Configurable retry logic with exponential backoff
- **Resource Cleanup**: Automatic cleanup on failures
- **State Recovery**: Ability to recover from partial failures
- **Graceful Degradation**: Continue processing other files on individual failures

### Development Patterns

When working with this codebase:

- Use dataclasses for structured data (`@dataclass`)
- All external operations go through managers (GitManager, TmuxManager, etc.)
- Security validation is mandatory for all inputs
- Use context managers (`@error_context`) for error tracking
- Follow the monitoring patterns for structured logging
- Respect resource limits and cleanup requirements