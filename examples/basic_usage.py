#!/usr/bin/env python3
"""
Basic usage examples for Auto Trigger System v2.0
"""

import sys
import os
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

def example_config_generation():
    """Example: Generate and use custom configuration"""
    print("=== Configuration Example ===")
    
    from config.config_manager import ConfigManager
    
    # Generate default config
    config_manager = ConfigManager()
    config_manager.save_default_config("example_config.yaml")
    print("✅ Generated example_config.yaml")
    
    # Load custom config
    custom_config_manager = ConfigManager("example_config.yaml")
    config = custom_config_manager.get_config()
    print(f"✅ Loaded config with base branch: {config.git.base_branch}")
    
    # Cleanup
    if os.path.exists("example_config.yaml"):
        os.remove("example_config.yaml")
        print("✅ Cleaned up example config file")

def example_security_validation():
    """Example: Security validation usage"""
    print("\n=== Security Validation Example ===")
    
    from core.security_validator import SecurityValidator
    
    validator = SecurityValidator()
    
    # Test file path validation
    try:
        validator.validate_file_path("docs/feature/test.md")
        print("✅ File path validation passed")
    except Exception as e:
        print(f"⚠️ File path validation: {e}")
    
    # Test branch name sanitization
    unsafe_name = "feature/user@input#special$chars"
    safe_name = validator.sanitize_branch_name(unsafe_name)
    print(f"✅ Sanitized branch name: {unsafe_name} → {safe_name}")
    
    # Test command validation
    safe_commands = ["git status", "python script.py", "ls -la"]
    dangerous_commands = ["rm -rf /", "sudo rm -rf *", "cat /etc/passwd"]
    
    for cmd in safe_commands:
        try:
            validator.validate_command(cmd)
            print(f"✅ Safe command: {cmd}")
        except Exception as e:
            print(f"❌ Command rejected: {cmd} - {e}")
    
    for cmd in dangerous_commands:
        try:
            validator.validate_command(cmd)
            print(f"❌ Dangerous command accepted: {cmd}")
        except Exception as e:
            print(f"✅ Dangerous command blocked: {cmd}")

def example_monitoring_system():
    """Example: Monitoring system usage"""
    print("\n=== Monitoring System Example ===")
    
    from config.config_manager import LoggingConfig, MonitoringConfig
    from monitoring.monitoring import MonitoringSystem
    
    # Create basic logging config
    logging_config = LoggingConfig(level="INFO")
    monitoring_config = MonitoringConfig(enable_metrics=True)
    
    # Initialize monitoring system
    monitoring = MonitoringSystem(logging_config, monitoring_config)
    
    # Start an operation
    operation_id = monitoring.start_operation("example_operation", test_param="test_value")
    print(f"✅ Started operation: {operation_id}")
    
    # Record some metrics
    monitoring.metrics.increment_counter("example_counter", 1.0)
    monitoring.metrics.set_gauge("example_gauge", 42.0)
    print("✅ Recorded metrics")
    
    # End the operation
    monitoring.end_operation("example_operation", operation_id, success=True)
    print("✅ Completed operation")
    
    # Get system status
    status = monitoring.get_system_status()
    print(f"✅ System status: {len(status['operations']['stats'])} operations tracked")

def example_error_handling():
    """Example: Error handling and recovery"""
    print("\n=== Error Handling Example ===")
    
    from core.error_handler import (
        ErrorHandler, ErrorContext, AutoTriggerError, 
        GitOperationError, retry_on_error
    )
    
    # Create error handler
    error_handler = ErrorHandler()
    
    # Example 1: Basic error handling
    context = ErrorContext(operation="example_git_operation", 
                          file_path="test.md", 
                          branch_name="feature/test")
    
    git_error = GitOperationError("Simulated git failure", context=context)
    
    print("✅ Created example git error")
    
    # Handle the error (this will attempt recovery)
    recovery_success = error_handler.handle_error(git_error, "git_operation")
    print(f"✅ Error handling result: {'Recovered' if recovery_success else 'Could not recover'}")
    
    # Example 2: Retry decorator
    @retry_on_error(max_attempts=3, delay=0.1)
    def example_operation_that_might_fail():
        """Example function that might fail"""
        import random
        if random.random() < 0.7:  # 70% chance of failure
            raise AutoTriggerError("Random failure for demo")
        return "Success!"
    
    try:
        result = example_operation_that_might_fail()
        print(f"✅ Retry operation result: {result}")
    except Exception as e:
        print(f"❌ Operation failed after retries: {e}")

def main():
    """Run all examples"""
    print("🚀 Auto Trigger System v2.0 - Examples\n")
    
    try:
        example_config_generation()
        example_security_validation()
        example_monitoring_system()
        example_error_handling()
        
        print("\n🎉 All examples completed successfully!")
        
    except Exception as e:
        print(f"\n❌ Example failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()