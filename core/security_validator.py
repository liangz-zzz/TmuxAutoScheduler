"""
Security validation module for auto_trigger system.
Provides input validation and sanitization to prevent security vulnerabilities.
"""

import re
import os
import subprocess
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import logging

logger = logging.getLogger(__name__)


class SecurityValidationError(Exception):
    """Raised when security validation fails."""
    pass


class SecurityValidator:
    """Provides security validation and sanitization methods."""
    
    # Allowed file extensions for processing
    ALLOWED_EXTENSIONS = {'.md'}
    
    # Allowed directory prefixes
    ALLOWED_PREFIXES = ['docs']
    
    # Maximum lengths for various inputs
    MAX_BRANCH_NAME_LENGTH = 100
    MAX_FILE_PATH_LENGTH = 500
    MAX_COMMAND_LENGTH = 1000
    
    # Regex patterns for validation
    SAFE_BRANCH_NAME_PATTERN = re.compile(r'^[a-zA-Z0-9/_-]+$')
    SAFE_FILENAME_PATTERN = re.compile(r'^[a-zA-Z0-9._/-]+$')
    DANGEROUS_COMMAND_PATTERNS = [
        re.compile(r'\$\(.*\)'),  # Command substitution
        re.compile(r'`.*`'),      # Backticks
        re.compile(r'>\s*/'),     # Redirect to root paths
        re.compile(r'rm\s+-rf'),  # Dangerous rm commands
        re.compile(r'sudo'),      # Sudo commands
        re.compile(r'chmod\s+777'), # Dangerous permissions
    ]
    
    @staticmethod
    def validate_file_path(file_path: str, project_root: Optional[Path] = None) -> bool:
        """
        Validate file path for security.
        
        Args:
            file_path: The file path to validate (relative to project root)
            project_root: Project root directory path for validation
            
        Returns:
            True if path is safe, False otherwise
            
        Raises:
            SecurityValidationError: If path is invalid or unsafe
        """
        if not file_path or len(file_path) > SecurityValidator.MAX_FILE_PATH_LENGTH:
            raise SecurityValidationError(f"Invalid file path length: {len(file_path)}")
        
        try:
            # 如果提供了项目根目录，基于它构建完整路径，否则使用相对路径解析
            if project_root:
                clean_path = project_root / file_path
                clean_path = clean_path.resolve()
            else:
                clean_path = Path(file_path).resolve()
            
            # Check file extension
            if clean_path.suffix not in SecurityValidator.ALLOWED_EXTENSIONS:
                raise SecurityValidationError(f"File extension not allowed: {clean_path.suffix}")
            
            # Check if path is within allowed prefixes (check relative path)
            if not any(file_path.startswith(prefix) for prefix in SecurityValidator.ALLOWED_PREFIXES):
                raise SecurityValidationError(f"File not in allowed directory: {file_path}")
            
            # Check for path traversal attempts (only in original path)
            if '..' in file_path:
                raise SecurityValidationError(f"Path traversal detected: {file_path}")
            
            # Check filename safety
            if not SecurityValidator.SAFE_FILENAME_PATTERN.match(clean_path.name):
                raise SecurityValidationError(f"Unsafe characters in filename: {clean_path.name}")
            
            # Check if file exists and is readable
            if not clean_path.exists():
                raise SecurityValidationError(f"File does not exist: {file_path}")
            
            if not os.access(clean_path, os.R_OK):
                raise SecurityValidationError(f"File not readable: {file_path}")
                
            return True
            
        except (OSError, ValueError) as e:
            raise SecurityValidationError(f"Invalid file path: {file_path}, error: {str(e)}")
    
    @staticmethod
    def sanitize_branch_name(name: str) -> str:
        """
        Sanitize branch name to prevent injection attacks.
        
        Args:
            name: The branch name to sanitize
            
        Returns:
            Sanitized branch name
            
        Raises:
            SecurityValidationError: If name is invalid
        """
        if not name or len(name) > SecurityValidator.MAX_BRANCH_NAME_LENGTH:
            raise SecurityValidationError(f"Invalid branch name length: {len(name)}")
        
        # Replace unsafe characters with underscores
        sanitized = re.sub(r'[^a-zA-Z0-9/_-]', '_', name)
        
        # Ensure it doesn't start with special characters
        sanitized = re.sub(r'^[^a-zA-Z0-9]', 'branch_', sanitized)
        
        # Truncate if too long
        sanitized = sanitized[:SecurityValidator.MAX_BRANCH_NAME_LENGTH]
        
        # Validate final result
        if not SecurityValidator.SAFE_BRANCH_NAME_PATTERN.match(sanitized):
            raise SecurityValidationError(f"Unable to sanitize branch name: {name}")
        
        logger.info(f"Sanitized branch name: {name} -> {sanitized}")
        return sanitized
    
    @staticmethod
    def validate_command(command: str) -> bool:
        """
        Validate command for dangerous patterns.
        
        Args:
            command: The command to validate
            
        Returns:
            True if command is safe
            
        Raises:
            SecurityValidationError: If command contains dangerous patterns
        """
        if not command or len(command) > SecurityValidator.MAX_COMMAND_LENGTH:
            raise SecurityValidationError(f"Invalid command length: {len(command)}")
        
        # Check for dangerous patterns
        for pattern in SecurityValidator.DANGEROUS_COMMAND_PATTERNS:
            if pattern.search(command):
                raise SecurityValidationError(f"Dangerous pattern detected in command: {command}")
        
        return True
    
    @staticmethod
    def sanitize_command_args(args: List[str]) -> List[str]:
        """
        Sanitize command arguments.
        
        Args:
            args: List of command arguments
            
        Returns:
            List of sanitized arguments
        """
        sanitized_args = []
        
        for arg in args:
            # Remove null bytes and control characters
            sanitized = arg.replace('\x00', '').replace('\n', '').replace('\r', '')
            
            # # Escape shell metacharacters if present
            # if any(char in sanitized for char in ';&|`$()'):
            #     logger.warning(f"Potentially dangerous characters in argument: {arg}")
            #     # For now, replace with safe alternatives
            #     sanitized = sanitized.replace(';', '_').replace('&', '_').replace('|', '_')
            #     sanitized = sanitized.replace('`', "'").replace('$', '_').replace('(', '_').replace(')', '_')
            
            sanitized_args.append(sanitized)
        
        return sanitized_args
    
    @staticmethod
    def validate_git_ref(ref: str) -> bool:
        """
        Validate git reference (branch, tag, commit).
        
        Args:
            ref: Git reference to validate
            
        Returns:
            True if reference is valid
            
        Raises:
            SecurityValidationError: If reference is invalid
        """
        if not ref or len(ref) > 200:
            raise SecurityValidationError(f"Invalid git ref length: {len(ref)}")
        
        # Git refs have specific rules
        invalid_patterns = [
            r'\.\.', r'/\.', r'\.$', r'^\.', r'@{', r'\\', r'\*', r'\?', r'\[', r'\s'
        ]
        
        for pattern in invalid_patterns:
            if re.search(pattern, ref):
                raise SecurityValidationError(f"Invalid git ref pattern: {ref}")
        
        return True
    
    @staticmethod
    def validate_directory_path(path: str) -> bool:
        """
        Validate directory path for worktree creation.
        
        Args:
            path: Directory path to validate
            
        Returns:
            True if path is safe
            
        Raises:
            SecurityValidationError: If path is unsafe
        """
        if not path or len(path) > SecurityValidator.MAX_FILE_PATH_LENGTH:
            raise SecurityValidationError(f"Invalid directory path length: {len(path)}")
        
        try:
            clean_path = Path(path).resolve()
            
            # Check for path traversal (only in original path)
            if '..' in path:
                raise SecurityValidationError(f"Path traversal detected: {path}")
            
            # Check if parent directory is writable
            parent = clean_path.parent
            if parent.exists() and not os.access(parent, os.W_OK):
                raise SecurityValidationError(f"Parent directory not writable: {parent}")
            
            return True
            
        except (OSError, ValueError) as e:
            raise SecurityValidationError(f"Invalid directory path: {path}, error: {str(e)}")
    
    @staticmethod
    def create_safe_subprocess_args(command: str, *args) -> Tuple[List[str], Dict]:
        """
        Create safe subprocess arguments.
        
        Args:
            command: The command to execute
            *args: Command arguments
            
        Returns:
            Tuple of (command_list, subprocess_kwargs)
        """        
        # Create command list
        cmd_list = [command] + list(args)
        
        # Sanitize arguments
        cmd_list = SecurityValidator.sanitize_command_args(cmd_list)
        
        # Safe subprocess kwargs
        safe_kwargs = {
            'shell': False,  # Never use shell=True
            'check': True,
            'capture_output': True,
            'text': True,
            'timeout': 300,  # 5 minute timeout
            'env': dict(os.environ),  # Clean environment
        }
        
        return cmd_list, safe_kwargs