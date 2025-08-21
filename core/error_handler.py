"""
Error handling and recovery module for auto_trigger system.
Provides comprehensive error handling, recovery mechanisms, and rollback capabilities.
"""

import os
import shutil
import subprocess
import logging
from contextlib import contextmanager
from typing import Optional, List, Dict, Any, Callable
from dataclasses import dataclass
from enum import Enum
import time
import traceback


logger = logging.getLogger(__name__)


class ErrorSeverity(Enum):
    """Error severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class ErrorContext:
    """Context information for errors."""
    operation: str
    file_path: Optional[str] = None
    branch_name: Optional[str] = None
    worktree_path: Optional[str] = None
    command: Optional[str] = None
    session_name: Optional[str] = None
    timestamp: Optional[float] = None
    retry_count: int = 0
    
    def __post_init__(self):
        if self.timestamp is None:
            self.timestamp = time.time()


class AutoTriggerError(Exception):
    """Base exception for auto_trigger system."""
    def __init__(self, message: str, context: Optional[ErrorContext] = None, 
                 severity: ErrorSeverity = ErrorSeverity.MEDIUM):
        self.message = message
        self.context = context
        self.severity = severity
        super().__init__(message)


class GitOperationError(AutoTriggerError):
    """Git operation specific errors."""
    pass


class TmuxOperationError(AutoTriggerError):
    """Tmux operation specific errors."""
    pass


class FileOperationError(AutoTriggerError):
    """File operation specific errors."""
    pass


class ConfigurationError(AutoTriggerError):
    """Configuration related errors."""
    pass


class ErrorRecoveryStrategy:
    """Base class for error recovery strategies."""
    
    def can_recover(self, error: AutoTriggerError) -> bool:
        """Check if this strategy can handle the error."""
        return False
    
    def recover(self, error: AutoTriggerError) -> bool:
        """Attempt to recover from the error. Returns True if successful."""
        return False


class GitWorktreeRecovery(ErrorRecoveryStrategy):
    """Recovery strategy for git worktree operations."""
    
    def can_recover(self, error: AutoTriggerError) -> bool:
        return isinstance(error, GitOperationError) and error.context and error.context.worktree_path
    
    def recover(self, error: GitOperationError) -> bool:
        """Attempt to clean up failed worktree creation."""
        if not error.context or not error.context.worktree_path:
            return False
        
        try:
            worktree_path = error.context.worktree_path
            branch_name = error.context.branch_name
            
            logger.info(f"Attempting to recover from git worktree error: {worktree_path}")
            
            # Remove worktree if it exists
            if os.path.exists(worktree_path):
                try:
                    subprocess.run(["git", "worktree", "remove", worktree_path, "--force"], 
                                 check=True, capture_output=True, timeout=30)
                    logger.info(f"Removed worktree: {worktree_path}")
                except subprocess.CalledProcessError as e:
                    logger.warning(f"Failed to remove worktree via git command, trying manual cleanup: {e}")
                    # Manual cleanup
                    if os.path.exists(worktree_path):
                        shutil.rmtree(worktree_path, ignore_errors=True)
            
            # Remove branch if it exists
            if branch_name:
                try:
                    subprocess.run(["git", "branch", "-D", branch_name], 
                                 check=True, capture_output=True, timeout=30)
                    logger.info(f"Removed branch: {branch_name}")
                except subprocess.CalledProcessError:
                    logger.warning(f"Failed to remove branch: {branch_name}")
            
            return True
            
        except Exception as recovery_error:
            logger.error(f"Recovery failed: {recovery_error}")
            return False


class TmuxSessionRecovery(ErrorRecoveryStrategy):
    """Recovery strategy for tmux session operations."""
    
    def can_recover(self, error: AutoTriggerError) -> bool:
        return isinstance(error, TmuxOperationError) and error.context and error.context.session_name
    
    def recover(self, error: TmuxOperationError) -> bool:
        """Attempt to clean up failed tmux session."""
        if not error.context or not error.context.session_name:
            return False
        
        try:
            session_name = error.context.session_name
            logger.info(f"Attempting to recover from tmux error: {session_name}")
            
            # Check if session exists and kill it
            result = subprocess.run(["tmux", "has-session", "-t", session_name], 
                                  capture_output=True, timeout=10)
            if result.returncode == 0:
                subprocess.run(["tmux", "kill-session", "-t", session_name], 
                             check=True, capture_output=True, timeout=10)
                logger.info(f"Killed tmux session: {session_name}")
            
            return True
            
        except Exception as recovery_error:
            logger.error(f"Tmux recovery failed: {recovery_error}")
            return False


class FileOperationRecovery(ErrorRecoveryStrategy):
    """Recovery strategy for file operations."""
    
    def can_recover(self, error: AutoTriggerError) -> bool:
        return isinstance(error, FileOperationError) and error.context
    
    def recover(self, error: FileOperationError) -> bool:
        """Attempt to recover from file operation errors."""
        try:
            # Generic file cleanup if needed
            if error.context and error.context.worktree_path:
                worktree_path = error.context.worktree_path
                if os.path.exists(worktree_path):
                    logger.info(f"Cleaning up directory: {worktree_path}")
                    shutil.rmtree(worktree_path, ignore_errors=True)
            
            return True
            
        except Exception as recovery_error:
            logger.error(f"File operation recovery failed: {recovery_error}")
            return False


class ErrorHandler:
    """Central error handler with recovery capabilities."""
    
    def __init__(self):
        self.recovery_strategies: List[ErrorRecoveryStrategy] = [
            GitWorktreeRecovery(),
            TmuxSessionRecovery(),
            FileOperationRecovery(),
        ]
        self.error_counts: Dict[str, int] = {}
        self.max_retries = 3
        self.retry_delays = [1, 5, 15]  # seconds
    
    def add_recovery_strategy(self, strategy: ErrorRecoveryStrategy):
        """Add a custom recovery strategy."""
        self.recovery_strategies.append(strategy)
    
    def handle_error(self, error: AutoTriggerError, operation: str = None) -> bool:
        """
        Handle an error with recovery attempts.
        
        Args:
            error: The error to handle
            operation: Optional operation name for tracking
            
        Returns:
            True if error was recovered, False otherwise
        """
        operation_key = operation or error.context.operation if error.context else "unknown"
        
        # Log the error
        logger.error(f"Handling error in {operation_key}: {error.message}", 
                    extra={"error_context": error.context.__dict__ if error.context else None})
        
        # Track error count
        self.error_counts[operation_key] = self.error_counts.get(operation_key, 0) + 1
        
        # Try recovery strategies
        for strategy in self.recovery_strategies:
            if strategy.can_recover(error):
                logger.info(f"Attempting recovery with {strategy.__class__.__name__}")
                try:
                    if strategy.recover(error):
                        logger.info(f"Successfully recovered from error in {operation_key}")
                        return True
                except Exception as recovery_error:
                    logger.error(f"Recovery strategy failed: {recovery_error}")
        
        logger.error(f"Could not recover from error in {operation_key}")
        return False
    
    def should_retry(self, error: AutoTriggerError, operation: str) -> bool:
        """Check if operation should be retried."""
        if not error.context:
            return False
        
        retry_count = error.context.retry_count
        operation_error_count = self.error_counts.get(operation, 0)
        
        # Don't retry critical errors
        if error.severity == ErrorSeverity.CRITICAL:
            return False
        
        # Don't exceed max retries
        if retry_count >= self.max_retries:
            return False
        
        # Don't retry if too many errors for this operation
        if operation_error_count > self.max_retries * 2:
            return False
        
        return True
    
    def get_retry_delay(self, retry_count: int) -> float:
        """Get delay before retry based on attempt count."""
        if retry_count < len(self.retry_delays):
            return self.retry_delays[retry_count]
        return self.retry_delays[-1] * (retry_count - len(self.retry_delays) + 2)
    
    def reset_error_counts(self):
        """Reset error counts (useful for periodic cleanup)."""
        self.error_counts.clear()
    
    def get_error_stats(self) -> Dict[str, Any]:
        """Get error statistics."""
        return {
            "error_counts": dict(self.error_counts),
            "total_errors": sum(self.error_counts.values()),
            "operations_with_errors": len(self.error_counts)
        }


@contextmanager
def error_context(operation: str, **kwargs):
    """Context manager for error handling."""
    context = ErrorContext(operation=operation, **kwargs)
    error_handler = ErrorHandler()
    
    try:
        yield context
    except subprocess.CalledProcessError as e:
        # Handle subprocess errors
        error = GitOperationError(
            f"Command failed: {e.cmd}, return code: {e.returncode}, stderr: {e.stderr}",
            context=context,
            severity=ErrorSeverity.HIGH
        )
        if not error_handler.handle_error(error, operation):
            raise error
    except OSError as e:
        # Handle file system errors
        error = FileOperationError(
            f"File system error: {str(e)}",
            context=context,
            severity=ErrorSeverity.MEDIUM
        )
        if not error_handler.handle_error(error, operation):
            raise error
    except Exception as e:
        # Handle unexpected errors
        error = AutoTriggerError(
            f"Unexpected error: {str(e)}\n{traceback.format_exc()}",
            context=context,
            severity=ErrorSeverity.HIGH
        )
        if not error_handler.handle_error(error, operation):
            raise error


def retry_on_error(max_attempts: int = 3, delay: float = 1.0, 
                   exponential_backoff: bool = True):
    """Decorator for retrying operations on error."""
    def decorator(func: Callable):
        def wrapper(*args, **kwargs):
            error_handler = ErrorHandler()
            last_error = None
            
            for attempt in range(max_attempts):
                try:
                    return func(*args, **kwargs)
                except AutoTriggerError as e:
                    last_error = e
                    if not e.context:
                        e.context = ErrorContext(operation=func.__name__)
                    e.context.retry_count = attempt
                    
                    if attempt == max_attempts - 1:
                        # Last attempt, don't retry
                        break
                    
                    if not error_handler.should_retry(e, func.__name__):
                        break
                    
                    # Calculate delay
                    retry_delay = delay
                    if exponential_backoff:
                        retry_delay = error_handler.get_retry_delay(attempt)
                    
                    logger.info(f"Retrying {func.__name__} (attempt {attempt + 2}/{max_attempts}) "
                              f"after {retry_delay}s delay")
                    time.sleep(retry_delay)
                
                except Exception as e:
                    # Convert to AutoTriggerError
                    auto_error = AutoTriggerError(
                        f"Error in {func.__name__}: {str(e)}",
                        context=ErrorContext(operation=func.__name__, retry_count=attempt),
                        severity=ErrorSeverity.MEDIUM
                    )
                    last_error = auto_error
                    
                    if attempt == max_attempts - 1:
                        break
                    
                    retry_delay = delay
                    if exponential_backoff:
                        retry_delay = error_handler.get_retry_delay(attempt)
                    
                    logger.info(f"Retrying {func.__name__} (attempt {attempt + 2}/{max_attempts}) "
                              f"after {retry_delay}s delay")
                    time.sleep(retry_delay)
            
            # All attempts failed
            if last_error:
                raise last_error
            
        return wrapper
    return decorator