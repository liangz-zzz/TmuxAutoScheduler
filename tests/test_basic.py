"""
Basic tests for auto trigger system.
"""

import sys
import os
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

def test_imports():
    """Test that all modules can be imported."""
    try:
        from core.security_validator import SecurityValidator
        from core.error_handler import ErrorHandler
        from config.config_manager import ConfigManager
        from monitoring.monitoring import MonitoringSystem
        assert True
    except ImportError as e:
        assert False, f"Import failed: {e}"

def test_config_loading():
    """Test configuration loading."""
    from config.config_manager import ConfigManager
    
    # Test default config creation
    config_manager = ConfigManager()
    config = config_manager.get_config()
    
    assert config is not None
    assert config.git.base_branch == "main"
    assert config.tmux.max_sessions > 0
    assert config.security.validate_commands == True

def test_security_validator():
    """Test security validator functionality."""
    from core.security_validator import SecurityValidator
    
    validator = SecurityValidator()
    
    # Test safe branch name sanitization
    safe_name = validator.sanitize_branch_name("feature/test-branch")
    assert "/" in safe_name or "_" in safe_name
    
    # Test command validation
    assert validator.validate_command("git status")
    
def test_error_handler():
    """Test error handler functionality."""
    from core.error_handler import ErrorHandler, ErrorContext, AutoTriggerError
    
    handler = ErrorHandler()
    context = ErrorContext(operation="test_operation")
    error = AutoTriggerError("Test error", context=context)
    
    # Test error handling (should not crash)
    result = handler.handle_error(error, "test_operation")
    assert isinstance(result, bool)

if __name__ == "__main__":
    test_imports()
    test_config_loading()
    test_security_validator()
    test_error_handler()
    print("All basic tests passed!")