"""
Configuration management module for auto_trigger system.
Handles loading, validation, and management of configuration files.
"""

import os
import yaml
import logging
from typing import Dict, Any, Optional, List
from pathlib import Path
from dataclasses import dataclass, field
from datetime import timedelta

logger = logging.getLogger(__name__)


@dataclass
class GitConfig:
    """Git-related configuration."""
    base_branch: str = "main"
    worktree_base: str = "../auto_trigger_workspaces"
    remote_name: str = "origin"
    auto_fetch: bool = True
    auto_rebase: bool = True
    cleanup_stale_worktrees_hours: int = 24


@dataclass
class TmuxConfig:
    """Tmux-related configuration."""
    max_sessions: int = 10
    session_ttl_hours: int = 24
    startup_delay: float = 1.5
    command_delay: float = 1.5
    cleanup_old_sessions: bool = True
    send_enter_twice: bool = True


@dataclass
class SchedulingConfig:
    """Scheduling-related configuration."""
    check_interval_cron: str = "0 */1 * * *"
    time_format: str = "%Y%m%d%H%M%S"
    enable_scheduling: bool = True
    timezone: str = "UTC"


@dataclass
class SecurityConfig:
    """Security-related configuration."""
    allowed_file_extensions: List[str] = field(default_factory=lambda: ['.md'])
    allowed_directory_prefixes: List[str] = field(default_factory=lambda: ['docs/feature'])
    max_file_path_length: int = 500
    max_branch_name_length: int = 100
    max_command_length: int = 1000
    validate_commands: bool = True
    sanitize_inputs: bool = True


@dataclass
class LoggingConfig:
    """Logging configuration."""
    level: str = "INFO"
    format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    file: Optional[str] = None
    max_file_size_mb: int = 10
    backup_count: int = 5
    enable_structured_logging: bool = False


@dataclass
class MonitoringConfig:
    """Monitoring and metrics configuration."""
    enable_metrics: bool = False
    metrics_port: int = 8090
    enable_health_checks: bool = True
    health_check_interval: int = 300  # seconds
    alert_on_failures: bool = True
    max_error_rate: float = 0.1  # 10%


@dataclass
class ResourceConfig:
    """Resource management configuration."""
    max_concurrent_operations: int = 5
    operation_timeout_seconds: int = 300
    cleanup_interval_hours: int = 6
    max_disk_usage_mb: int = 1000
    enable_resource_monitoring: bool = True


@dataclass
class TriggerTypeConfig:
    """Configuration for a specific trigger type."""
    root: str
    claude_command: str
    inner_command: str
    description: str = ""
    enabled: bool = True
    max_concurrent: int = 3
    timeout_minutes: int = 30


@dataclass
class AutoTriggerConfig:
    """Main configuration class."""
    git: GitConfig = field(default_factory=GitConfig)
    tmux: TmuxConfig = field(default_factory=TmuxConfig)
    scheduling: SchedulingConfig = field(default_factory=SchedulingConfig)
    security: SecurityConfig = field(default_factory=SecurityConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    monitoring: MonitoringConfig = field(default_factory=MonitoringConfig)
    resources: ResourceConfig = field(default_factory=ResourceConfig)
    trigger_types: Dict[str, TriggerTypeConfig] = field(default_factory=dict)
    
    def __post_init__(self):
        """Post-initialization validation."""
        if not self.trigger_types:
            # Set default trigger types if none provided
            self.trigger_types = {
                "feature": TriggerTypeConfig(
                    root="docs/feature",
                    claude_command="export IS_SANDBOX=1 && git reset --hard origin/main && claude --dangerously-skip-permissions",
                    inner_command="/sc:implement {filename}, submit you commit and PR --with-tests",
                    description="Feature implementation trigger"
                )
            }


class ConfigurationError(Exception):
    """Configuration-related errors."""
    pass


class ConfigManager:
    """Manages configuration loading and validation."""
    
    DEFAULT_CONFIG_PATHS = [
        "auto_trigger_config.yaml",
        "config/auto_trigger.yaml",
        "scripts/auto_trigger/config.yaml",
        os.path.expanduser("~/.auto_trigger/config.yaml"),
    ]
    
    def __init__(self, config_path: Optional[str] = None):
        self.config_path = config_path
        self.config: Optional[AutoTriggerConfig] = None
        self._load_config()
    
    def _find_config_file(self) -> Optional[str]:
        """Find configuration file from default locations."""
        if self.config_path:
            if Path(self.config_path).exists():
                return self.config_path
            else:
                raise ConfigurationError(f"Specified config file not found: {self.config_path}")
        
        for path in self.DEFAULT_CONFIG_PATHS:
            if Path(path).exists():
                logger.info(f"Found config file: {path}")
                return path
        
        logger.info("No config file found, using defaults")
        return None
    
    def _load_config(self):
        """Load configuration from file or use defaults."""
        config_file = self._find_config_file()
        
        if config_file:
            try:
                with open(config_file, 'r', encoding='utf-8') as f:
                    config_data = yaml.safe_load(f)
                
                if not config_data:
                    config_data = {}
                
                self.config = self._create_config_from_dict(config_data)
                logger.info(f"Loaded configuration from: {config_file}")
                
            except Exception as e:
                raise ConfigurationError(f"Error loading config from {config_file}: {e}")
        else:
            # Use default configuration
            self.config = AutoTriggerConfig()
            logger.info("Using default configuration")
        
        # Validate configuration
        self._validate_config()
    
    def _create_config_from_dict(self, data: Dict[str, Any]) -> AutoTriggerConfig:
        """Create configuration object from dictionary."""
        try:
            # Create sub-configurations
            git_config = GitConfig(**data.get('git', {}))
            tmux_config = TmuxConfig(**data.get('tmux', {}))
            scheduling_config = SchedulingConfig(**data.get('scheduling', {}))
            security_config = SecurityConfig(**data.get('security', {}))
            logging_config = LoggingConfig(**data.get('logging', {}))
            monitoring_config = MonitoringConfig(**data.get('monitoring', {}))
            resources_config = ResourceConfig(**data.get('resources', {}))
            
            # Create trigger type configurations
            trigger_types = {}
            if 'trigger_types' in data:
                for name, config in data['trigger_types'].items():
                    trigger_types[name] = TriggerTypeConfig(**config)
            
            return AutoTriggerConfig(
                git=git_config,
                tmux=tmux_config,
                scheduling=scheduling_config,
                security=security_config,
                logging=logging_config,
                monitoring=monitoring_config,
                resources=resources_config,
                trigger_types=trigger_types
            )
            
        except Exception as e:
            raise ConfigurationError(f"Error creating configuration: {e}")
    
    def _validate_config(self):
        """Validate configuration values."""
        if not self.config:
            raise ConfigurationError("Configuration not loaded")
        
        # Validate git configuration
        if not self.config.git.base_branch:
            raise ConfigurationError("Git base_branch cannot be empty")
        
        if not self.config.git.worktree_base:
            raise ConfigurationError("Git worktree_base cannot be empty")
        
        # Validate tmux configuration
        if self.config.tmux.max_sessions <= 0:
            raise ConfigurationError("Tmux max_sessions must be positive")
        
        if self.config.tmux.session_ttl_hours <= 0:
            raise ConfigurationError("Tmux session_ttl_hours must be positive")
        
        # Validate security configuration
        if not self.config.security.allowed_file_extensions:
            raise ConfigurationError("Security allowed_file_extensions cannot be empty")
        
        if not self.config.security.allowed_directory_prefixes:
            raise ConfigurationError("Security allowed_directory_prefixes cannot be empty")
        
        # Validate trigger types
        if not self.config.trigger_types:
            raise ConfigurationError("At least one trigger type must be configured")
        
        for name, trigger_config in self.config.trigger_types.items():
            if not trigger_config.root:
                raise ConfigurationError(f"Trigger type '{name}' must have a root directory")
            
            if not trigger_config.claude_command:
                raise ConfigurationError(f"Trigger type '{name}' must have a claude_command")
        
        # Validate resource configuration
        if self.config.resources.max_concurrent_operations <= 0:
            raise ConfigurationError("Resources max_concurrent_operations must be positive")
        
        logger.info("Configuration validation passed")
    
    def get_config(self) -> AutoTriggerConfig:
        """Get the loaded configuration."""
        if not self.config:
            raise ConfigurationError("Configuration not loaded")
        return self.config
    
    def get_trigger_config(self, trigger_type: str) -> TriggerTypeConfig:
        """Get configuration for specific trigger type."""
        if not self.config:
            raise ConfigurationError("Configuration not loaded")
        
        if trigger_type not in self.config.trigger_types:
            raise ConfigurationError(f"Unknown trigger type: {trigger_type}")
        
        return self.config.trigger_types[trigger_type]
    
    def reload_config(self):
        """Reload configuration from file."""
        logger.info("Reloading configuration")
        self._load_config()
    
    def save_default_config(self, output_path: str):
        """Save default configuration to file for reference."""
        default_config = AutoTriggerConfig()
        
        config_dict = {
            'git': {
                'base_branch': default_config.git.base_branch,
                'worktree_base': default_config.git.worktree_base,
                'remote_name': default_config.git.remote_name,
                'auto_fetch': default_config.git.auto_fetch,
                'auto_rebase': default_config.git.auto_rebase,
                'cleanup_stale_worktrees_hours': default_config.git.cleanup_stale_worktrees_hours
            },
            'tmux': {
                'max_sessions': default_config.tmux.max_sessions,
                'session_ttl_hours': default_config.tmux.session_ttl_hours,
                'startup_delay': default_config.tmux.startup_delay,
                'command_delay': default_config.tmux.command_delay,
                'cleanup_old_sessions': default_config.tmux.cleanup_old_sessions,
                'send_enter_twice': default_config.tmux.send_enter_twice
            },
            'scheduling': {
                'check_interval_cron': default_config.scheduling.check_interval_cron,
                'time_format': default_config.scheduling.time_format,
                'enable_scheduling': default_config.scheduling.enable_scheduling,
                'timezone': default_config.scheduling.timezone
            },
            'security': {
                'allowed_file_extensions': default_config.security.allowed_file_extensions,
                'allowed_directory_prefixes': default_config.security.allowed_directory_prefixes,
                'max_file_path_length': default_config.security.max_file_path_length,
                'max_branch_name_length': default_config.security.max_branch_name_length,
                'max_command_length': default_config.security.max_command_length,
                'validate_commands': default_config.security.validate_commands,
                'sanitize_inputs': default_config.security.sanitize_inputs
            },
            'logging': {
                'level': default_config.logging.level,
                'format': default_config.logging.format,
                'file': default_config.logging.file,
                'max_file_size_mb': default_config.logging.max_file_size_mb,
                'backup_count': default_config.logging.backup_count,
                'enable_structured_logging': default_config.logging.enable_structured_logging
            },
            'monitoring': {
                'enable_metrics': default_config.monitoring.enable_metrics,
                'metrics_port': default_config.monitoring.metrics_port,
                'enable_health_checks': default_config.monitoring.enable_health_checks,
                'health_check_interval': default_config.monitoring.health_check_interval,
                'alert_on_failures': default_config.monitoring.alert_on_failures,
                'max_error_rate': default_config.monitoring.max_error_rate
            },
            'resources': {
                'max_concurrent_operations': default_config.resources.max_concurrent_operations,
                'operation_timeout_seconds': default_config.resources.operation_timeout_seconds,
                'cleanup_interval_hours': default_config.resources.cleanup_interval_hours,
                'max_disk_usage_mb': default_config.resources.max_disk_usage_mb,
                'enable_resource_monitoring': default_config.resources.enable_resource_monitoring
            },
            'trigger_types': {
                name: {
                    'root': config.root,
                    'claude_command': config.claude_command,
                    'inner_command': config.inner_command,
                    'description': config.description,
                    'enabled': config.enabled,
                    'max_concurrent': config.max_concurrent,
                    'timeout_minutes': config.timeout_minutes
                }
                for name, config in default_config.trigger_types.items()
            }
        }
        
        with open(output_path, 'w', encoding='utf-8') as f:
            yaml.dump(config_dict, f, default_flow_style=False, sort_keys=False)
        
        logger.info(f"Default configuration saved to: {output_path}")
    
    def update_config(self, updates: Dict[str, Any]) -> bool:
        """
        Update configuration with new values.
        
        Args:
            updates: Dictionary of updates to apply
            
        Returns:
            True if successful
        """
        try:
            if not self.config:
                raise ConfigurationError("Configuration not loaded")
            
            # Apply updates (simplified - would need more sophisticated merging)
            for section, values in updates.items():
                if hasattr(self.config, section):
                    section_config = getattr(self.config, section)
                    for key, value in values.items():
                        if hasattr(section_config, key):
                            setattr(section_config, key, value)
            
            # Re-validate
            self._validate_config()
            
            logger.info("Configuration updated successfully")
            return True
            
        except Exception as e:
            logger.error(f"Error updating configuration: {e}")
            return False
    
    def get_environment_overrides(self) -> Dict[str, Any]:
        """Get configuration overrides from environment variables."""
        overrides = {}
        
        # Check for common environment variable overrides
        env_mappings = {
            'AUTO_TRIGGER_GIT_BASE_BRANCH': ('git', 'base_branch'),
            'AUTO_TRIGGER_TMUX_MAX_SESSIONS': ('tmux', 'max_sessions'),
            'AUTO_TRIGGER_LOG_LEVEL': ('logging', 'level'),
            'AUTO_TRIGGER_SECURITY_VALIDATE': ('security', 'validate_commands'),
        }
        
        for env_var, (section, key) in env_mappings.items():
            value = os.environ.get(env_var)
            if value is not None:
                if section not in overrides:
                    overrides[section] = {}
                # Simple type conversion
                if value.lower() in ('true', 'false'):
                    value = value.lower() == 'true'
                elif value.isdigit():
                    value = int(value)
                overrides[section][key] = value
        
        return overrides