"""
Tmux session manager for auto_trigger system.
Handles tmux session creation, management, and cleanup.
"""

import subprocess
import logging
import time
import shlex
from typing import List, Dict, Optional, Set
from dataclasses import dataclass
from datetime import datetime, timedelta

from security_validator import SecurityValidator, SecurityValidationError
from error_handler import (
    ErrorContext, TmuxOperationError, retry_on_error, error_context
)

logger = logging.getLogger(__name__)


@dataclass
class SessionInfo:
    """Information about a tmux session."""
    name: str
    windows: int
    created: datetime
    attached: bool = False
    pid: Optional[int] = None


@dataclass
class SessionCommand:
    """Command to execute in a tmux session."""
    file: str
    session_name: str
    startup_command: str
    inner_command: str
    working_directory: Optional[str] = None


class TmuxManager:
    """Manages tmux sessions for the auto_trigger system."""
    
    def __init__(self, max_sessions: int = 10, session_ttl_hours: int = 24):
        self.max_sessions = max_sessions
        self.session_ttl = timedelta(hours=session_ttl_hours)
        self.security_validator = SecurityValidator()
        self.active_sessions: Dict[str, SessionInfo] = {}
        
        # Check if tmux is available
        if not self._is_tmux_available():
            raise TmuxOperationError(
                "Tmux is not available or not installed",
                context=ErrorContext(operation="init_tmux_manager"),
                severity="critical"
            )
        
        # Initialize tmux server
        self._ensure_tmux_server_running()
    
    def _is_tmux_available(self) -> bool:
        """Check if tmux is available."""
        try:
            subprocess.run(
                ["tmux", "-V"],
                check=True,
                capture_output=True,
                timeout=10
            )
            return True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
            return False
    
    def _ensure_tmux_server_running(self) -> bool:
        """Ensure tmux server is running."""
        try:
            # Try to list sessions to check if server is running
            result = subprocess.run(
                ["tmux", "list-sessions"],
                capture_output=True,
                timeout=10
            )
            
            # If server is running, this will succeed (even if no sessions exist)
            # Error code 1 means no sessions but server is running
            if result.returncode in [0, 1]:
                logger.debug("Tmux server is running")
                return True
            
            # Try to start server if not running
            logger.info("Starting tmux server")
            start_result = subprocess.run(
                ["tmux", "new-session", "-d", "-s", "temp_init_session", "sleep 1"],
                capture_output=True,
                timeout=10
            )
            
            if start_result.returncode == 0:
                # Kill the temporary session
                subprocess.run(["tmux", "kill-session", "-t", "temp_init_session"], 
                             capture_output=True, timeout=5)
                logger.info("Tmux server started successfully")
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error ensuring tmux server is running: {e}")
            return False
    
    def _validate_session_name(self, session_name: str) -> str:
        """Validate and sanitize session name."""
        if not session_name or len(session_name) > 100:
            raise SecurityValidationError(f"Invalid session name length: {len(session_name)}")
        
        # Sanitize session name for tmux
        sanitized = session_name.replace(' ', '_').replace(':', '_').replace('.', '_')
        sanitized = ''.join(c for c in sanitized if c.isalnum() or c in '_-')
        
        if not sanitized:
            raise SecurityValidationError(f"Invalid session name after sanitization: {session_name}")
        
        return sanitized
    
    def session_exists(self, session_name: str) -> bool:
        """Check if a tmux session exists."""
        safe_session_name = self._validate_session_name(session_name)
        
        try:
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                "tmux", "has-session", "-t", safe_session_name
            )
            result = subprocess.run(cmd_list, **kwargs)
            return result.returncode == 0
        except Exception as e:
            # logger.error(f"Error checking session existence {safe_session_name}: {e}")
            return False
    
    @retry_on_error(max_attempts=2, delay=1.0)
    def create_session(self, session_name: str, startup_command: str, 
                      working_directory: Optional[str] = None, 
                      detached: bool = True) -> bool:
        """
        Create a new tmux session.
        
        Args:
            session_name: Name of the session
            startup_command: Command to run in the session
            working_directory: Working directory for the session
            detached: Whether to create detached session
            
        Returns:
            True if successful
            
        Raises:
            TmuxOperationError: If session creation fails
        """
        safe_session_name = self._validate_session_name(session_name)
        
        # Validate command
        self.security_validator.validate_command(startup_command)
        
        # Check if we're at session limit
        if len(self.active_sessions) >= self.max_sessions:
            logger.warning(f"Maximum session limit reached ({self.max_sessions}), cleaning up old sessions")
            self.cleanup_old_sessions()
        
        with error_context("create_session", 
                          session_name=safe_session_name,
                          command=startup_command) as ctx:
            
            if self.session_exists(safe_session_name):
                logger.info(f"Session '{safe_session_name}' already exists, skipping creation")
                return True
            
            try:
                # Build tmux command
                cmd_args = ["tmux", "new-session"]
                if detached:
                    cmd_args.append("-d")
                cmd_args.extend(["-s", safe_session_name])
                
                if working_directory:
                    # Validate directory
                    self.security_validator.validate_directory_path(working_directory)
                    cmd_args.extend(["-c", working_directory])
                
                # Add the startup command
                cmd_args.append(startup_command)
                
                cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(*cmd_args)
                
                result = subprocess.run(cmd_list, **kwargs)
                
                if result.returncode != 0:
                    raise TmuxOperationError(
                        f"Failed to create tmux session {safe_session_name}: {result.stderr}",
                        context=ctx,
                        severity="high"
                    )
                
                # Track the session
                self.active_sessions[safe_session_name] = SessionInfo(
                    name=safe_session_name,
                    windows=1,
                    created=datetime.now(),
                    attached=not detached
                )
                
                logger.info(f"Created tmux session: {safe_session_name}")
                return True
                
            except subprocess.TimeoutExpired:
                raise TmuxOperationError(
                    f"Tmux session creation timed out: {safe_session_name}",
                    context=ctx,
                    severity="medium"
                )
    
    @retry_on_error(max_attempts=2, delay=0.5)
    def send_command(self, session_name: str, command: str, 
                    send_enter: bool = False, delay: float = 0.0) -> bool:
        """
        Send a command to a tmux session.
        
        Args:
            session_name: Name of the session
            command: Command to send
            send_enter: Whether to send Enter after command
            delay: Delay in seconds before sending
            
        Returns:
            True if successful
        """
        safe_session_name = self._validate_session_name(session_name)
        
        # Validate command
        if not send_enter:
            self.security_validator.validate_command(command)
        else:
            command = "C-m"
        
        if not self.session_exists(safe_session_name):
            raise TmuxOperationError(
                f"Session does not exist: {safe_session_name}",
                context=ErrorContext(operation="send_command", session_name=safe_session_name),
                severity="medium"
            )
        
        if delay > 0:
            time.sleep(delay)
        
        try:
            # Send command
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                "tmux", "send-keys", "-t", f"{safe_session_name}:0", command
            )
            
            result = subprocess.run(cmd_list, **kwargs)
            
            if result.returncode != 0:
                raise TmuxOperationError(
                    f"Failed to send command to session {safe_session_name}: {result.stderr}",
                    context=ErrorContext(operation="send_command", 
                                        session_name=safe_session_name,
                                        command=command),
                    severity="medium"
                )
            
            # # Send Enter if requested
            # if send_enter:
            #     time.sleep(0.1)  # Small delay before Enter
            #     enter_cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
            #         "tmux", "send-keys", "-t", f"{safe_session_name}:0", "C-m"
            #     )
            #     subprocess.run(enter_cmd_list, **kwargs)
            
            logger.debug(f"Sent command to {safe_session_name}: {command}")
            return True
            
        except subprocess.TimeoutExpired:
            raise TmuxOperationError(
                f"Send command timed out for session {safe_session_name}",
                context=ErrorContext(operation="send_command", session_name=safe_session_name),
                severity="medium"
            )
    
    def kill_session(self, session_name: str) -> bool:
        """
        Kill a tmux session.
        
        Args:
            session_name: Name of the session to kill
            
        Returns:
            True if successful
        """
        safe_session_name = self._validate_session_name(session_name)
        
        try:
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                "tmux", "kill-session", "-t", safe_session_name
            )
            
            result = subprocess.run(cmd_list, **kwargs)
            
            # Remove from active sessions regardless of result
            if safe_session_name in self.active_sessions:
                del self.active_sessions[safe_session_name]
            
            if result.returncode != 0:
                logger.warning(f"Failed to kill session {safe_session_name}: {result.stderr}")
                return False
            
            logger.info(f"Killed tmux session: {safe_session_name}")
            return True
            
        except Exception as e:
            logger.error(f"Error killing session {safe_session_name}: {e}")
            return False
    
    def list_sessions(self) -> List[SessionInfo]:
        """
        List all tmux sessions.
        
        Returns:
            List of SessionInfo objects
        """
        try:
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                "tmux", "list-sessions", "-F", 
                "#{session_name}:#{session_windows}:#{session_created}:#{session_attached}"
            )
            
            result = subprocess.run(cmd_list, **kwargs)
            
            if result.returncode != 0:
                logger.warning(f"Failed to list tmux sessions: {result.stderr}")
                return []
            
            sessions = []
            for line in result.stdout.strip().split('\n'):
                if not line:
                    continue
                
                parts = line.split(':')
                if len(parts) >= 4:
                    try:
                        session_info = SessionInfo(
                            name=parts[0],
                            windows=int(parts[1]),
                            created=datetime.fromtimestamp(int(parts[2])),
                            attached=parts[3] == '1'
                        )
                        sessions.append(session_info)
                    except (ValueError, IndexError) as e:
                        logger.warning(f"Failed to parse session info: {line}, error: {e}")
            
            return sessions
            
        except Exception as e:
            logger.error(f"Error listing tmux sessions: {e}")
            return []
    
    def cleanup_old_sessions(self, max_age_hours: Optional[int] = None) -> int:
        """
        Clean up old tmux sessions.
        
        Args:
            max_age_hours: Maximum age in hours (uses default TTL if None)
            
        Returns:
            Number of sessions cleaned up
        """
        if max_age_hours is None:
            max_age = self.session_ttl
        else:
            max_age = timedelta(hours=max_age_hours)
        
        sessions = self.list_sessions()
        current_time = datetime.now()
        cleaned_count = 0
        
        for session in sessions:
            try:
                age = current_time - session.created
                
                if age > max_age:
                    logger.info(f"Cleaning up old session: {session.name} (age: {age})")
                    if self.kill_session(session.name):
                        cleaned_count += 1
                        
            except Exception as e:
                logger.error(f"Error cleaning up session {session.name}: {e}")
        
        logger.info(f"Cleaned up {cleaned_count} old tmux sessions")
        return cleaned_count
    
    def process_session_commands(self, commands: List[SessionCommand], 
                                startup_delay: float = 1.5,
                                command_delay: float = 1.5) -> Dict[str, bool]:
        """
        Process multiple session commands.
        
        Args:
            commands: List of SessionCommand objects
            startup_delay: Delay after creating session
            command_delay: Delay between commands
            
        Returns:
            Dictionary mapping session names to success status
        """
        results = {}
        
        for cmd in commands:
            try:
                # Create session
                success = self.create_session(
                    cmd.session_name,
                    cmd.startup_command,
                    cmd.working_directory
                )
                
                if not success:
                    results[cmd.session_name] = False
                    continue
                
                # Wait for session to start
                time.sleep(startup_delay)
                
                # Verify session exists before sending commands
                if not self.session_exists(cmd.session_name):
                    logger.error(f"Session {cmd.session_name} does not exist after creation")
                    results[cmd.session_name] = False
                    continue
                
                # Send inner command if provided
                if cmd.inner_command:
                    self.send_command(cmd.session_name, cmd.inner_command, delay=command_delay)
                    time.sleep(command_delay)
                    
                    # Send Enter twice (as in original script)
                    self.send_command(cmd.session_name, "", send_enter=True)
                    time.sleep(command_delay)
                    self.send_command(cmd.session_name, "", send_enter=True)
                    time.sleep(command_delay)
                
                results[cmd.session_name] = True
                
            except Exception as e:
                logger.error(f"Error processing session command {cmd.session_name}: {e}")
                results[cmd.session_name] = False
        
        return results
    
    def get_session_status(self, session_name: str) -> Optional[Dict]:
        """
        Get detailed status of a session.
        
        Args:
            session_name: Name of the session
            
        Returns:
            Dictionary with session status or None if not found
        """
        safe_session_name = self._validate_session_name(session_name)
        
        try:
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                "tmux", "display-message", "-t", safe_session_name, "-p",
                "#{session_name}:#{session_windows}:#{session_created}:#{session_attached}:#{pane_pid}"
            )
            
            result = subprocess.run(cmd_list, **kwargs)
            
            if result.returncode != 0:
                return None
            
            parts = result.stdout.strip().split(':')
            if len(parts) >= 5:
                return {
                    'name': parts[0],
                    'windows': int(parts[1]),
                    'created': datetime.fromtimestamp(int(parts[2])),
                    'attached': parts[3] == '1',
                    'pid': int(parts[4]) if parts[4].isdigit() else None
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Error getting session status for {safe_session_name}: {e}")
            return None
    
    def kill_all_sessions(self) -> int:
        """
        Kill all tmux sessions.
        
        Returns:
            Number of sessions killed
        """
        sessions = self.list_sessions()
        killed_count = 0
        
        for session in sessions:
            try:
                if self.kill_session(session.name):
                    killed_count += 1
            except Exception as e:
                logger.error(f"Error killing session {session.name}: {e}")
        
        # Clear active sessions tracking
        self.active_sessions.clear()
        
        logger.info(f"Killed {killed_count} tmux sessions")
        return killed_count