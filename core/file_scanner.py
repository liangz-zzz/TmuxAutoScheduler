"""
File scanning module for auto_trigger system.
Handles discovery and categorization of files for processing.
"""

import os
import subprocess
import logging
from datetime import datetime
from typing import List, Dict, Set, Optional, Tuple
from pathlib import Path
from dataclasses import dataclass

from security_validator import SecurityValidator, SecurityValidationError
from error_handler import ErrorContext, FileOperationError, error_context

logger = logging.getLogger(__name__)


@dataclass
class FileInfo:
    """Information about a file to be processed."""
    path: str
    full_path: str
    category: str
    scheduled_time: Optional[datetime] = None
    size: int = 0
    modified_time: Optional[datetime] = None
    is_scheduled: bool = False


class FileScanner:
    """Scans and categorizes files for auto_trigger processing."""
    
    def __init__(self, config: Dict):
        self.config = config
        self.security_validator = SecurityValidator()
        # 使用项目根目录作为基础路径 - 从当前位置向上找到项目根
        current_path = Path(__file__).resolve()
        # 从 TmuxAutoScheduler/core/ 向上两级到项目根目录
        self.project_path = current_path.parent.parent.parent
        self.root_path = self.project_path  # 统一使用项目根目录
        
        # Validate configuration
        self._validate_config()
    
    def _validate_config(self):
        """Validate the configuration."""
        for key, config_item in self.config.items():
            if not isinstance(config_item, dict):
                raise FileOperationError(
                    f"Invalid configuration for {key}: must be a dictionary",
                    context=ErrorContext(operation="validate_config"),
                    severity="critical"
                )
            
            if "root" not in config_item:
                raise FileOperationError(
                    f"Missing 'root' in configuration for {key}",
                    context=ErrorContext(operation="validate_config"),
                    severity="critical"
                )
    
    def get_untracked_files(self, file_extensions: Optional[Set[str]] = None) -> List[str]:
        """
        Get all untracked files from git.
        
        Args:
            file_extensions: Set of allowed file extensions (e.g., {'.md'})
            
        Returns:
            List of untracked file paths
            
        Raises:
            FileOperationError: If git operation fails
        """
        if file_extensions is None:
            file_extensions = {'.md'}
        
        with error_context("get_untracked_files") as ctx:
            try:
                cmd_list, kwargs = self.security_validator.create_safe_subprocess_args(
                    "git", "ls-files", "--others", "--exclude-standard"
                )
                
                result = subprocess.run(cmd_list, cwd=self.project_path, **kwargs)
                
                if result.returncode != 0:
                    raise FileOperationError(
                        f"Git ls-files failed: {result.stderr}",
                        context=ctx,
                        severity="high"
                    )
                
                files = result.stdout.strip().split('\n') if result.stdout.strip() else []
                
                # Filter by extension and existence
                filtered_files = []
                for file_path in files:
                    file_path = Path(file_path)
                    if not file_path:
                        continue                    
                    try:
                        # Check file extension
                        if file_path.suffix in file_extensions:
                            # Check if file exists and is readable
                            full_path = self.project_path / file_path
                            if full_path.exists() and os.access(full_path, os.R_OK):
                                filtered_files.append(str(file_path))
                            else:
                                logger.debug(f"File not accessible: {full_path}")
                    except Exception as e:
                        logger.warning(f"Skipping file due to error: {file_path}, {e}")
                
                logger.info(f"Found {len(filtered_files)} untracked files with valid extensions")
                return filtered_files
                
            except subprocess.TimeoutExpired:
                raise FileOperationError(
                    "Git ls-files command timed out",
                    context=ctx,
                    severity="medium"
                )
    
    def categorize_files(self, file_paths: List[str]) -> Dict[str, List[FileInfo]]:
        """
        Categorize files based on configuration.
        
        Args:
            file_paths: List of file paths to categorize
            
        Returns:
            Dictionary mapping categories to lists of FileInfo objects
        """
        categorized = {key: [] for key in self.config.keys()}
        
        for file_path in file_paths:
            try:
                # Validate file path - 传递项目根目录用于验证
                self.security_validator.validate_file_path(file_path, self.project_path)
                
                # Get file info - 使用项目根目录构建完整路径
                full_path = self.project_path / file_path
                file_info = self._create_file_info(file_path, full_path)
                
                # Categorize based on configuration
                for category, config_item in self.config.items():
                    root_dir = config_item["root"]
                    if file_path.startswith(root_dir):
                        file_info.category = category
                        
                        # Check for scheduling
                        scheduled_time = self._extract_scheduled_time(file_path)
                        if scheduled_time:
                            file_info.scheduled_time = scheduled_time
                            file_info.is_scheduled = True
                            
                            # Only include if scheduled time has passed
                            if datetime.now() >= scheduled_time:
                                categorized[category].append(file_info)
                                logger.info(f"File scheduled for processing: {file_path} (scheduled: {scheduled_time})")
                            else:
                                logger.info(f"Skipping file - not yet scheduled: {file_path} (scheduled: {scheduled_time})")
                        else:
                            categorized[category].append(file_info)
                        
                        break  # File can only belong to one category
                
            except SecurityValidationError as e:
                logger.warning(f"Skipping file due to validation error: {file_path}, {e}")
            except Exception as e:
                logger.error(f"Error processing file {file_path}: {e}")
        
        # Log categorization results
        for category, files in categorized.items():
            if files:
                logger.info(f"Category '{category}': {len(files)} files")
        
        return categorized
    
    def _create_file_info(self, file_path: str, full_path: Path) -> FileInfo:
        """Create FileInfo object from file path."""
        try:
            stat_info = full_path.stat()
            
            return FileInfo(
                path=file_path,
                full_path=str(full_path),
                category="",  # Will be set by categorize_files
                size=stat_info.st_size,
                modified_time=datetime.fromtimestamp(stat_info.st_mtime)
            )
        except OSError as e:
            logger.warning(f"Could not get file stats for {file_path}: {e}")
            return FileInfo(
                path=file_path,
                full_path=str(full_path),
                category=""
            )
    
    def _extract_scheduled_time(self, file_path: str) -> Optional[datetime]:
        """
        Extract scheduled time from file path if present.
        
        Expected format: docs/feature/YYYYMMDDHHMMSS/filename.md
        
        Args:
            file_path: Path to analyze
            
        Returns:
            datetime object if scheduled time found, None otherwise
        """
        try:
            parts = os.path.normpath(file_path).split(os.sep)
            
            # Look for timestamp directory (14 digits)
            for part in parts:
                if part.isdigit() and len(part) == 14:
                    try:
                        return datetime.strptime(part, "%Y%m%d%H%M%S")
                    except ValueError:
                        continue
            
            return None
            
        except Exception as e:
            logger.warning(f"Error extracting scheduled time from {file_path}: {e}")
            return None
    
    def filter_by_schedule(self, file_infos: List[FileInfo], 
                          check_time: Optional[datetime] = None) -> List[FileInfo]:
        """
        Filter files by their scheduled time.
        
        Args:
            file_infos: List of FileInfo objects
            check_time: Time to check against (uses current time if None)
            
        Returns:
            List of files that should be processed
        """
        if check_time is None:
            check_time = datetime.now()
        
        ready_files = []
        
        for file_info in file_infos:
            if not file_info.is_scheduled:
                # Non-scheduled files are always ready
                ready_files.append(file_info)
            elif file_info.scheduled_time and check_time >= file_info.scheduled_time:
                # Scheduled files that are due
                ready_files.append(file_info)
                logger.debug(f"File ready for processing: {file_info.path}")
            else:
                logger.debug(f"File not yet ready: {file_info.path} "
                           f"(scheduled: {file_info.scheduled_time})")
        
        return ready_files
    
    def scan_and_categorize(self, file_extensions: Optional[Set[str]] = None, 
                           check_schedule: bool = True) -> Dict[str, List[FileInfo]]:
        """
        Complete scan and categorization process.
        
        Args:
            file_extensions: Set of allowed file extensions
            check_schedule: Whether to check scheduled times
            
        Returns:
            Dictionary mapping categories to ready files
        """
        logger.info("Starting file scan and categorization")
        
        # Get untracked files
        untracked_files = self.get_untracked_files(file_extensions)
        
        if not untracked_files:
            logger.info("No untracked files found")
            return {key: [] for key in self.config.keys()}
        
        # Categorize files
        categorized = self.categorize_files(untracked_files)
        
        # Filter by schedule if requested
        if check_schedule:
            for category, files in categorized.items():
                categorized[category] = self.filter_by_schedule(files)
        
        # Log final results
        total_ready = sum(len(files) for files in categorized.values())
        logger.info(f"Scan complete: {total_ready} files ready for processing")
        
        return categorized
    
    def get_file_stats(self, categorized_files: Dict[str, List[FileInfo]]) -> Dict[str, Dict]:
        """
        Get statistics about categorized files.
        
        Args:
            categorized_files: Dictionary of categorized files
            
        Returns:
            Dictionary with statistics
        """
        stats = {}
        
        for category, files in categorized_files.items():
            if not files:
                stats[category] = {
                    'count': 0,
                    'total_size': 0,
                    'scheduled_count': 0,
                    'ready_count': 0
                }
                continue
            
            total_size = sum(f.size for f in files if f.size)
            scheduled_count = sum(1 for f in files if f.is_scheduled)
            ready_count = len(self.filter_by_schedule(files))
            
            stats[category] = {
                'count': len(files),
                'total_size': total_size,
                'scheduled_count': scheduled_count,
                'ready_count': ready_count,
                'files': [f.path for f in files]
            }
        
        return stats
    
    def validate_files_exist(self, file_infos: List[FileInfo]) -> Tuple[List[FileInfo], List[str]]:
        """
        Validate that files still exist and are accessible.
        
        Args:
            file_infos: List of FileInfo objects to validate
            
        Returns:
            Tuple of (valid_files, missing_files)
        """
        valid_files = []
        missing_files = []
        
        for file_info in file_infos:
            try:
                full_path = Path(file_info.full_path)
                if full_path.exists() and os.access(full_path, os.R_OK):
                    # Update modification time
                    stat_info = full_path.stat()
                    file_info.modified_time = datetime.fromtimestamp(stat_info.st_mtime)
                    file_info.size = stat_info.st_size
                    valid_files.append(file_info)
                else:
                    missing_files.append(file_info.path)
                    logger.warning(f"File no longer accessible: {file_info.path}")
            except Exception as e:
                logger.error(f"Error validating file {file_info.path}: {e}")
                missing_files.append(file_info.path)
        
        return valid_files, missing_files