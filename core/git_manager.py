"""
Git operations manager for auto_trigger system.
Handles git worktree, branch, and repository operations with proper error handling.
"""

import os
import subprocess
import logging
from typing import List, Dict, Optional, Set
from dataclasses import dataclass
from pathlib import Path

from security_validator import SecurityValidator, SecurityValidationError
from error_handler import (
    ErrorContext, GitOperationError, retry_on_error, error_context
)

logger = logging.getLogger(__name__)


@dataclass
class WorktreeInfo:
    """Information about a git worktree."""
    path: str
    branch: str
    head: str
    bare: bool = False
    detached: bool = False


@dataclass
class BranchInfo:
    """Information about a git branch."""
    name: str
    commit: str
    upstream: Optional[str] = None
    is_current: bool = False
    is_remote: bool = False


class GitManager:
    """Manages git operations for the auto_trigger system."""
    
    def __init__(self):
        self.repository_root = Path(__file__).resolve().parent.parent.parent
        self.security_validator = SecurityValidator()
        
        # Verify we're in a git repository
        if not self._is_git_repository():
            raise GitOperationError(
                f"Not a git repository: {self.repository_root}",
                context=ErrorContext(operation="init_git_manager"),
                severity="critical"
            )
    
    def _is_git_repository(self) -> bool:
        """Check if current directory is a git repository."""
        try:
            subprocess.run(
                ["git", "rev-parse", "--git-dir"],
                cwd=self.repository_root,
                check=True,
                capture_output=True,
                timeout=10
            )
            return True
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return False
    
    @retry_on_error(max_attempts=2, delay=1.0)
    def fetch_remote(self, remote: str = "origin") -> bool:
        """
        Fetch from remote repository.
        
        Args:
            remote: Remote name to fetch from
            
        Returns:
            True if successful
            
        Raises:
            GitOperationError: If fetch fails
        """
        with error_context("fetch_remote", command=f"git fetch {remote}") as ctx:
            try:
                cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                    "git", "fetch", remote
                )
                
                result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
                
                if result.returncode != 0:
                    raise GitOperationError(
                        f"Git fetch failed: {result.stderr}",
                        context=ctx,
                        severity="high"
                    )
                
                logger.info(f"Successfully fetched from {remote}")
                return True
                
            except subprocess.TimeoutExpired:
                raise GitOperationError(
                    f"Git fetch timed out for remote {remote}",
                    context=ctx,
                    severity="medium"
                )
    
    @retry_on_error(max_attempts=2, delay=2.0)
    def rebase_branch(self, target_branch: str, base_branch: str = "origin/main") -> bool:
        """
        Rebase current branch onto target branch.
        
        Args:
            target_branch: Current branch to rebase
            base_branch: Branch to rebase onto
            
        Returns:
            True if successful
            
        Raises:
            GitOperationError: If rebase fails
        """
        # Validate branches
        self.security_validator.validate_git_ref(target_branch)
        self.security_validator.validate_git_ref(base_branch)
        
        with error_context("rebase_branch", 
                          command=f"git rebase {base_branch}",
                          branch_name=target_branch) as ctx:
            try:
                cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                    "git", "rebase", base_branch
                )
                
                result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
                
                if result.returncode != 0:
                    # Try to abort rebase if it failed
                    try:
                        subprocess.run(["git", "rebase", "--abort"], 
                                     cwd=self.repository_root, 
                                     capture_output=True, timeout=30)
                    except:
                        pass  # Ignore errors in abort
                    
                    raise GitOperationError(
                        f"Git rebase failed: {result.stderr}",
                        context=ctx,
                        severity="high"
                    )
                
                logger.info(f"Successfully rebased {target_branch} onto {base_branch}")
                return True
                
            except subprocess.TimeoutExpired:
                raise GitOperationError(
                    f"Git rebase timed out",
                    context=ctx,
                    severity="high"
                )
    
    def create_branch(self, branch_name: str, base_branch: str = "HEAD") -> bool:
        """
        Create a new git branch.
        
        Args:
            branch_name: Name of the new branch
            base_branch: Branch to create from
            
        Returns:
            True if successful
            
        Raises:
            GitOperationError: If branch creation fails
        """
        # Sanitize and validate branch name
        safe_branch_name = self.security_validator.sanitize_branch_name(branch_name)
        self.security_validator.validate_git_ref(base_branch)
        
        with error_context("create_branch", 
                          branch_name=safe_branch_name,
                          command=f"git checkout -b {safe_branch_name} {base_branch}") as ctx:
            try:
                cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                    "git", "checkout", "-b", safe_branch_name, base_branch
                )
                
                result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
                
                if result.returncode != 0:
                    raise GitOperationError(
                        f"Failed to create branch {safe_branch_name}: {result.stderr}",
                        context=ctx,
                        severity="medium"
                    )
                
                logger.info(f"Created branch: {safe_branch_name}")
                return True
                
            except subprocess.TimeoutExpired:
                raise GitOperationError(
                    f"Branch creation timed out: {safe_branch_name}",
                    context=ctx,
                    severity="medium"
                )
    
    def create_worktree(self, worktree_path: str, branch_name: str, 
                       base_branch: str = None) -> bool:
        """
        Create a git worktree.
        
        Args:
            worktree_path: Path for the new worktree
            branch_name: Name of the branch for the worktree
            base_branch: Branch to create from (if None, creates new branch)
            
        Returns:
            True if successful
            
        Raises:
            GitOperationError: If worktree creation fails
        """
        # Validate inputs
        self.security_validator.validate_directory_path(worktree_path)
        safe_branch_name = self.security_validator.sanitize_branch_name(branch_name)
        
        if base_branch:
            self.security_validator.validate_git_ref(base_branch)
        
        with error_context("create_worktree",
                          worktree_path=worktree_path,
                          branch_name=safe_branch_name) as ctx:
            try:
                # Build command
                if base_branch:
                    cmd_args = ["git", "worktree", "add", worktree_path, "-b", safe_branch_name, base_branch]
                else:
                    cmd_args = ["git", "worktree", "add", worktree_path, "-b", safe_branch_name]
                
                cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(*cmd_args)
                
                # Ensure parent directory exists
                os.makedirs(os.path.dirname(worktree_path), exist_ok=True)
                
                result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
                
                if result.returncode != 0:
                    raise GitOperationError(
                        f"Failed to create worktree {worktree_path}: {result.stderr}",
                        context=ctx,
                        severity="high"
                    )
                
                logger.info(f"Created worktree: {worktree_path} with branch {safe_branch_name}")
                return True
                
            except subprocess.TimeoutExpired:
                raise GitOperationError(
                    f"Worktree creation timed out: {worktree_path}",
                    context=ctx,
                    severity="high"
                )
    
    def remove_worktree(self, worktree_path: str, force: bool = False) -> bool:
        """
        Remove a git worktree.
        
        Args:
            worktree_path: Path of the worktree to remove
            force: Whether to force removal
            
        Returns:
            True if successful
        """
        with error_context("remove_worktree", worktree_path=worktree_path) as ctx:
            try:
                cmd_args = ["git", "worktree", "remove", worktree_path]
                if force:
                    cmd_args.append("--force")
                
                cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(*cmd_args)
                
                result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
                
                if result.returncode != 0:
                    logger.warning(f"Failed to remove worktree via git command: {result.stderr}")
                    # Try manual cleanup
                    if os.path.exists(worktree_path):
                        import shutil
                        shutil.rmtree(worktree_path, ignore_errors=True)
                        logger.info(f"Manually removed worktree directory: {worktree_path}")
                
                return True
                
            except Exception as e:
                logger.error(f"Error removing worktree {worktree_path}: {e}")
                return False
    
    def list_worktrees(self) -> List[WorktreeInfo]:
        """
        List all git worktrees.
        
        Returns:
            List of WorktreeInfo objects
        """
        try:
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                "git", "worktree", "list", "--porcelain"
            )
            
            result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
            
            if result.returncode != 0:
                logger.error(f"Failed to list worktrees: {result.stderr}")
                return []
            
            worktrees = []
            current_worktree = {}
            
            for line in result.stdout.strip().split('\n'):
                if not line:
                    if current_worktree:
                        worktrees.append(WorktreeInfo(**current_worktree))
                        current_worktree = {}
                    continue
                
                if line.startswith('worktree '):
                    current_worktree['path'] = line.split(' ', 1)[1]
                elif line.startswith('HEAD '):
                    current_worktree['head'] = line.split(' ', 1)[1]
                elif line.startswith('branch '):
                    current_worktree['branch'] = line.split(' ', 1)[1]
                elif line == 'bare':
                    current_worktree['bare'] = True
                elif line == 'detached':
                    current_worktree['detached'] = True
            
            # Add last worktree if exists
            if current_worktree:
                worktrees.append(WorktreeInfo(**current_worktree))
            
            return worktrees
            
        except Exception as e:
            logger.error(f"Error listing worktrees: {e}")
            return []
    
    def file_tracked_in_any_branch(self, file_path: str) -> bool:
        """
        Check if a file has been tracked in any branch.
        
        Args:
            file_path: Path to the file
            
        Returns:
            True if file has been tracked
        """
        # Validate file path
        try:
            self.security_validator.validate_file_path(file_path)
        except SecurityValidationError:
            return False
        
        try:
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                "git", "log", "--all", "--pretty=format:", "--name-only", "--", file_path
            )
            
            result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
            
            return bool(result.stdout.strip())
            
        except Exception as e:
            logger.error(f"Error checking file tracking for {file_path}: {e}")
            return False
    
    def batch_check_file_tracking(self, file_paths: List[str]) -> Dict[str, bool]:
        """
        Check multiple files for tracking status efficiently.
        
        Args:
            file_paths: List of file paths to check
            
        Returns:
            Dictionary mapping file paths to tracking status
        """
        results = {}
        
        # Validate all paths first
        valid_paths = []
        for path in file_paths:
            try:
                self.security_validator.validate_file_path(path)
                valid_paths.append(path)
            except SecurityValidationError:
                results[path] = False
        
        if not valid_paths:
            return results
        
        try:
            # Use git log with multiple file paths
            cmd_args = ["git", "log", "--all", "--pretty=format:", "--name-only", "--"] + valid_paths
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(*cmd_args)
            
            result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
            
            tracked_files = set(result.stdout.strip().split('\n')) if result.stdout.strip() else set()
            
            for path in valid_paths:
                results[path] = path in tracked_files
            
        except Exception as e:
            logger.error(f"Error in batch file tracking check: {e}")
            # Fall back to individual checks
            for path in valid_paths:
                results[path] = self.file_tracked_in_any_branch(path)
        
        return results
    
    def add_and_commit(self, file_patterns: List[str], commit_message: str) -> bool:
        """
        Add files and create a commit.
        
        Args:
            file_patterns: List of file patterns to add
            commit_message: Commit message
            
        Returns:
            True if successful
        """
        with error_context("add_and_commit", command=f"git commit -m '{commit_message}'") as ctx:
            try:
                # Add files
                for pattern in file_patterns:
                    cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                        "git", "add", pattern
                    )
                    subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
                
                # Create commit
                cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                    "git", "commit", "-m", commit_message
                )
                
                result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
                
                if result.returncode != 0:
                    raise GitOperationError(
                        f"Commit failed: {result.stderr}",
                        context=ctx,
                        severity="medium"
                    )
                
                logger.info(f"Created commit: {commit_message}")
                return True
                
            except subprocess.TimeoutExpired:
                raise GitOperationError(
                    "Commit timed out",
                    context=ctx,
                    severity="medium"
                )
    
    def cleanup_stale_worktrees(self, max_age_hours: int = 24) -> int:
        """
        Clean up stale worktrees that are older than specified age.
        
        Args:
            max_age_hours: Maximum age in hours before cleanup
            
        Returns:
            Number of worktrees cleaned up
        """
        import time
        
        cleaned_count = 0
        worktrees = self.list_worktrees()
        current_time = time.time()
        max_age_seconds = max_age_hours * 3600
        
        for worktree in worktrees:
            try:
                # Skip main worktree
                if worktree.path == str(self.repository_root):
                    continue
                
                # Check age
                if os.path.exists(worktree.path):
                    stat_info = os.stat(worktree.path)
                    age_seconds = current_time - stat_info.st_mtime
                    
                    if age_seconds > max_age_seconds:
                        logger.info(f"Cleaning up stale worktree: {worktree.path}")
                        if self.remove_worktree(worktree.path, force=True):
                            cleaned_count += 1
                
            except Exception as e:
                logger.error(f"Error cleaning up worktree {worktree.path}: {e}")
        
        logger.info(f"Cleaned up {cleaned_count} stale worktrees")
        return cleaned_count
    
    def list_branches(self) -> List[BranchInfo]:
        """
        List all git branches.
        
        Returns:
            List of BranchInfo objects
        """
        try:
            cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                "git", "branch", "-a"
            )
            
            result = subprocess.run(cmd_list, cwd=self.repository_root, **kwargs)
            
            if result.returncode != 0:
                logger.error(f"Failed to list branches: {result.stderr}")
                return []
            
            branches = []
            
            for line in result.stdout.strip().split('\n'):
                line = line.strip()
                if not line:
                    continue
                
                # Parse branch information
                is_current = line.startswith('*')
                if is_current:
                    line = line[1:].strip()  # Remove the '*' marker
                    
                is_remote = line.startswith('remotes/')
                if is_remote:
                    line = line[8:]  # Remove 'remotes/' prefix
                    
                # Extract branch name and commit (if available)
                if '->' in line:  # Skip symbolic refs like origin/HEAD -> origin/main
                    continue
                    
                branch_name = line.strip()
                if branch_name:
                    branches.append(BranchInfo(
                        name=branch_name,
                        commit="",  # We could get this with additional git command
                        is_current=is_current,
                        is_remote=is_remote
                    ))
            
            return branches
            
        except Exception as e:
            logger.error(f"Error listing branches: {e}")
            return []