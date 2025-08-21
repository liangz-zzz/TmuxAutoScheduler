# Tmux Auto Scheduler

A modern file-based automation system that monitors directories and executes scheduled tasks using tmux sessions and git worktrees. Built with a modular architecture featuring security hardening, error recovery, resource management, and comprehensive monitoring.

## ✨ Key Features

- ⚡ **Modular Architecture** - Clean separation of concerns with component-based design
- 🔒 **Security Hardening** - Input validation, command sanitization, injection protection
- 🛡️ **Error Recovery** - Automatic retries, rollback mechanisms, fault tolerance
- 📊 **Monitoring System** - Structured logging, metrics collection, health checks
- 🧹 **Resource Management** - Automatic cleanup, resource limits, lifecycle management
- ⏰ **Flexible Scheduling** - Cron/Daemon/Manual execution modes
- 🔧 **Configuration-Driven** - YAML configuration with environment variable overrides

## 🔧 Requirements

- Python 3.8+
- Git
- Tmux
- Linux/macOS

## 🚀 Quick Start

### 1. Install Dependencies

```bash
# Install Python dependencies
pip install -r requirements.txt

# Install system dependencies (Ubuntu/Debian)
sudo apt update && sudo apt install -y tmux git

# Install system dependencies (macOS)
brew install tmux git
```

### 2. Basic Usage

```bash
# Check system status
python core/auto_trigger_v2.py --status

# Generate default configuration
python core/auto_trigger_v2.py --generate-config my_config.yaml

# Run with custom configuration
python core/auto_trigger_v2.py --config my_config.yaml

# Cleanup resources
python core/auto_trigger_v2.py --cleanup
```

### 3. Deploy to Production

```bash
# Cron mode (recommended)
sudo SCHEDULER_MODE=cron bash deployment/deploy_v2.sh

# Daemon mode  
sudo SCHEDULER_MODE=daemon bash deployment/deploy_v2.sh

# Manual mode
sudo SCHEDULER_MODE=manual bash deployment/deploy_v2.sh
```

## 📁 Project Structure

```
tmux_scheduler/
├── v1/                    # Original version
├── core/                  # Core system modules  
├── config/                # Configuration management
├── monitoring/            # Monitoring and logging
├── deployment/            # Deployment and scheduling
├── docs/                  # Detailed documentation
└── STRUCTURE.md           # Structure documentation
```

## 📖 Documentation

- **[Complete Usage Guide](docs/README.md)** - Detailed feature descriptions and configuration reference
- **[Project Structure](STRUCTURE.md)** - Module organization and dependencies
- **Deployment Scripts** - `deployment/deploy_v2.sh`
- **Configuration Template** - `config/config.yaml`

## 🔧 Core Features

### File-Based Scheduling

The system processes files based on directory structure:

```
docs/feature/20250108120000/feature.md  # Scheduled processing (2025-01-08 12:00:00)
docs/feature/urgent_fix.md              # Immediate processing
```

### Three Scheduling Modes

1. **Cron Mode**: Uses system cron for scheduled execution
2. **Daemon Mode**: Runs as a system service with continuous monitoring
3. **Manual Mode**: On-demand execution only

### Security Features

- Input validation and path sanitization
- Command injection protection
- Secure subprocess execution
- Permission checks and access control

### Monitoring Capabilities

- Structured JSON logging
- System resource monitoring
- Operation metrics collection
- Health checks and alerting

## 🛠️ Development

### Running Tests

```bash
# Install test dependencies
pip install pytest pytest-cov

# Run tests
pytest tests/ -v

# Run coverage tests
pytest --cov=core --cov=config --cov=monitoring tests/
```

### Code Formatting

```bash
# Install formatting tools
pip install black flake8 mypy

# Format code
black core/ config/ monitoring/ deployment/

# Check code quality
flake8 core/ config/ monitoring/ deployment/
mypy core/ config/ monitoring/ deployment/
```

## 📋 Usage Examples

### Basic Usage

```bash
# Check system status
python core/auto_trigger_v2.py --status

# Run once immediately
python core/auto_trigger_v2.py

# Use scheduler
python deployment/scheduler.py --run-once
python deployment/scheduler.py --status
```

### Custom Configuration

```yaml
# my_config.yaml
git:
  base_branch: "develop"
  auto_fetch: true
  
tmux:
  max_sessions: 15
  startup_delay: 2.0

scheduling:
  check_interval_cron: "*/30 * * * *"  # Every 30 minutes
  
security:
  allowed_file_extensions: [".md", ".txt"]
```

### Monitoring and Logging

```bash
# View system logs
tail -f /var/log/auto_trigger.log

# View scheduler logs  
tail -f /var/log/auto_trigger_scheduler.log

# Check service status (daemon mode)
systemctl status auto-trigger-scheduler
```

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙋‍♂️ Support

- **Bug Reports**: Submit on the [Issues](../../issues) page
- **Feature Requests**: Suggest on the [Issues](../../issues) page
- **Documentation**: Check [docs/README.md](docs/README.md)

## 🏆 Version History

- **v2.0** - Complete modular system rewrite
- **v1.0** - Original version (preserved in `v1/` directory)

---

**Tmux Auto Scheduler** - Making file-based automation simpler, more reliable, and more secure! 🚀