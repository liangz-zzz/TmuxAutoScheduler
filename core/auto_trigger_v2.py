"""
Auto Trigger System v2.0
Refactored auto_trigger system with modular architecture, comprehensive error handling,
security enhancements, monitoring, and resource management.
"""

import os
import argparse
import sys
from typing import List, Dict, Optional
from pathlib import Path

# Add current directory and parent to path for imports
current_dir = str(Path(__file__).parent.resolve())
parent_dir = str(Path(__file__).parent.parent.resolve())
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

try:
    from config.config_manager import ConfigManager, AutoTriggerConfig
    from monitoring.monitoring import MonitoringSystem
    from resource_manager import ResourceManager, ManagedResource
    from git_manager import GitManager
    from tmux_manager import TmuxManager, SessionCommand
    from file_scanner import FileScanner
    from error_handler import ErrorHandler, ErrorContext, AutoTriggerError, retry_on_error
    from security_validator import SecurityValidator
except ImportError as e:
    print(f"Import error: {e}")
    print(f"Current directory: {current_dir}")
    print(f"Python path: {sys.path}")
    sys.exit(1)


class AutoTriggerSystem:
    """Main auto trigger system coordinator."""
    
    def __init__(self, config_path: Optional[str] = None):
        # Load configuration
        self.config_manager = ConfigManager(config_path)
        self.config = self.config_manager.get_config()
        
        # Initialize monitoring system
        self.monitoring = MonitoringSystem(
            self.config.logging,
            self.config.monitoring
        )
        
        # Initialize resource manager
        self.resource_manager = ResourceManager(
            self.config.resources,
            self.monitoring
        )
        
        # Initialize subsystems
        self.git_manager = GitManager()
        self.tmux_manager = TmuxManager(
            self.config.tmux.max_sessions,
            self.config.tmux.session_ttl_hours
        )
        self.file_scanner = FileScanner(
            {name: {"root": config.root} for name, config in self.config.trigger_types.items()}
        )
        
        # Initialize error handler
        self.error_handler = ErrorHandler()
        
        # Track processed files to avoid duplicates
        self._processed_files = set()
        
        self.monitoring.logger.info("Auto Trigger System v2.0 initialized successfully")
    
    def prepare_environment(self) -> bool:
        """Prepare git environment for processing."""
        operation_id = self.monitoring.start_operation("prepare_environment")
        
        try:
            if self.config.git.auto_fetch:
                self.monitoring.logger.info("Fetching latest remote changes")
                self.git_manager.fetch_remote(self.config.git.remote_name)
            
            if self.config.git.auto_rebase:
                current_branch = "HEAD"  # Simplified for now
                base_branch = f"{self.config.git.remote_name}/{self.config.git.base_branch}"
                self.monitoring.logger.info(f"Rebasing {current_branch} onto {base_branch}")
                self.git_manager.rebase_branch(current_branch, base_branch)
            
            self.monitoring.end_operation("prepare_environment", operation_id, True)
            return True
            
        except Exception as e:
            self.monitoring.end_operation("prepare_environment", operation_id, False, error=str(e))
            self.monitoring.record_error("prepare_environment", e)
            return False
    
    @retry_on_error(max_attempts=2, delay=1.0)
    def scan_and_categorize_files(self) -> Dict[str, List]:
        """Scan and categorize files for processing."""
        operation_id = self.monitoring.start_operation("scan_files")
        
        try:
            # Get allowed extensions from security config
            allowed_extensions = set(self.config.security.allowed_file_extensions)
            
            # Scan and categorize files
            categorized_files = self.file_scanner.scan_and_categorize(
                file_extensions=allowed_extensions,
                check_schedule=self.config.scheduling.enable_scheduling
            )
            
            # Get statistics
            stats = self.file_scanner.get_file_stats(categorized_files)
            
            # Log results
            total_files = sum(len(files) for files in categorized_files.values())
            self.monitoring.logger.info(f"File scan completed: {total_files} files found", 
                                      stats=stats)
            
            self.monitoring.end_operation("scan_files", operation_id, True, 
                                        total_files=total_files)
            
            return categorized_files
            
        except Exception as e:
            self.monitoring.end_operation("scan_files", operation_id, False, error=str(e))
            raise
    
    def create_worktree_and_branch(self, file_info, trigger_config) -> Optional[Dict[str, str]]:
        """Create worktree and branch for file processing."""
        operation_id = self.monitoring.start_operation("create_worktree")
        
        try:
            # Generate safe names
            file_path = file_info.path
            no_ext = file_path[:-3] if file_path.endswith('.md') else file_path
            
            security_validator = SecurityValidator()
            branch_name = security_validator.sanitize_branch_name(
                f"{file_info.category}/{no_ext.replace('/', '-')}"
            )
            
            # Create worktree path
            worktree_base = Path(os.path.join(self.file_scanner.root_path, self.config.git.worktree_base)).resolve()
            worktree_path = worktree_base / file_info.category / no_ext
            
            # Check if branch already exists
            existing_branches = self.git_manager.list_branches()
            branch_exists = any(branch.name == branch_name or branch.name.endswith(f"/{branch_name}") 
                              for branch in existing_branches)
            
            # Check if worktree already exists  
            existing_worktrees = self.git_manager.list_worktrees()
            worktree_exists = any(worktree.path == str(worktree_path) 
                                 for worktree in existing_worktrees)
            
            # Skip worktree creation if it already exists, but continue session processing
            if branch_exists or worktree_exists:
                self.monitoring.logger.info(f"Branch or worktree already exists for {file_path}, skipping creation but continuing session processing")
                # Still copy trigger file if worktree exists but file doesn't
                self._copy_trigger_file_to_worktree(file_info, str(worktree_path))
            else:
                # Ensure worktree base exists
                worktree_base.mkdir(parents=True, exist_ok=True)
                
                # Create worktree
                self.git_manager.create_worktree(
                    str(worktree_path),
                    branch_name,
                    self.config.git.base_branch
                )
                
                # Copy trigger file to worktree
                self._copy_trigger_file_to_worktree(file_info, str(worktree_path))
                
                # Register worktree as managed resource
                resource = ManagedResource(
                    resource_id=f"worktree_{branch_name}",
                    resource_type="worktree",
                    path=str(worktree_path),
                    metadata={
                        "branch_name": branch_name,
                        "file_path": file_path,
                        "trigger_type": file_info.category
                    }
                )
                self.resource_manager.register_resource(resource)
            
            # Prepare session command info - always continue with session processing
            session_name = f"trigger_{branch_name.replace('/', '_')}"
            
            # Format inner command with filename
            inner_command = trigger_config.inner_command.format(filename=file_path)
            
            result = {
                "file_path": file_path,
                "branch_name": branch_name,
                "worktree_path": str(worktree_path),
                "session_name": session_name,
                "startup_command": trigger_config.claude_command,
                "inner_command": inner_command
            }
            
            self.monitoring.end_operation("create_worktree", operation_id, True,
                                        branch_name=branch_name, worktree_path=str(worktree_path))
            
            return result
            
        except Exception as e:
            self.monitoring.end_operation("create_worktree", operation_id, False, error=str(e))
            self.monitoring.record_error("create_worktree", e)
            return None
    
    def _copy_trigger_file_to_worktree(self, file_info, worktree_path: str) -> bool:
        """Copy trigger file's entire directory to worktree."""
        try:
            import shutil
            
            # Get the directory containing the trigger file
            trigger_file_path = Path(file_info.path)
            trigger_dir = trigger_file_path.parent  # e.g., docs/feature/20250108120000
            
            # Get source directory path (relative to project root)
            source_dir = Path(self.file_scanner.project_path) / trigger_dir
            
            # Create destination directory path in worktree
            dest_dir = Path(worktree_path) / trigger_dir
            
            # Copy the entire directory
            if source_dir.exists() and source_dir.is_dir():
                # Remove destination if it exists to ensure clean copy
                if dest_dir.exists():
                    shutil.rmtree(dest_dir)
                
                # Copy the entire directory tree
                shutil.copytree(source_dir, dest_dir)
                self.monitoring.logger.info(f"Copied trigger directory {trigger_dir} to worktree {worktree_path}")
                return True
            else:
                self.monitoring.logger.warning(f"Source trigger directory not found: {source_dir}")
                return False
                
        except Exception as e:
            self.monitoring.logger.error(f"Failed to copy trigger directory for {file_info.path} to worktree: {e}")
            return False
    
    def process_files_by_category(self, categorized_files: Dict[str, List]) -> List[SessionCommand]:
        """Process files and create session commands."""
        session_commands = []
        
        for category, file_infos in categorized_files.items():
            if not file_infos:
                continue
            
            # Get trigger configuration
            try:
                trigger_config = self.config_manager.get_trigger_config(category)
            except Exception as e:
                self.monitoring.logger.error(f"No configuration for category {category}: {e}")
                continue
            
            if not trigger_config.enabled:
                self.monitoring.logger.info(f"Trigger type '{category}' is disabled, skipping")
                continue
            
            # Process each file
            for file_info in file_infos:
                # Skip if already processed
                if file_info.path in self._processed_files:
                    self.monitoring.logger.debug(f"Skipping already processed file: {file_info.path}")
                    continue
                
                # Check if file was tracked in git history
                if self.git_manager.file_tracked_in_any_branch(file_info.path):
                    self.monitoring.logger.info(f"Skipping file tracked in git history: {file_info.path}")
                    self._processed_files.add(file_info.path)
                    continue
                
                # Create worktree and session info
                session_info = self.create_worktree_and_branch(file_info, trigger_config)
                
                if session_info:
                    # Create session command
                    session_command = SessionCommand(
                        file=file_info,
                        session_name=session_info["session_name"],
                        startup_command=session_info["startup_command"],
                        inner_command=session_info["inner_command"],
                        working_directory=session_info["worktree_path"]
                    )
                    
                    session_commands.append(session_command)
                    self._processed_files.add(file_info.path)
                    
                    self.monitoring.logger.info(f"Prepared session for file: {file_info.path}")
        
        return session_commands
    
    def execute_session_commands(self, session_commands: List[SessionCommand]) -> Dict[str, bool]:
        """Execute tmux session commands."""
        if not session_commands:
            self.monitoring.logger.info("No session commands to execute")
            return {}
        
        operation_id = self.monitoring.start_operation("execute_sessions", 
                                                     session_count=len(session_commands))
        
        try:
            # Process sessions with configured delays
            results = self.tmux_manager.process_session_commands(
                session_commands,
                startup_delay=self.config.tmux.startup_delay,
                command_delay=self.config.tmux.command_delay
            )
            
            # Register tmux sessions as managed resources
            for command in session_commands:
                if results.get(command.session_name, False):
                    resource = ManagedResource(
                        resource_id=f"session_{command.session_name}",
                        resource_type="tmux_session",
                        session_name=command.session_name,
                        metadata={
                            "startup_command": command.startup_command,
                            "inner_command": command.inner_command,
                            "working_directory": command.working_directory
                        }
                    )
                    self.resource_manager.register_resource(resource)
            
            successful_count = sum(1 for success in results.values() if success)
            self.monitoring.logger.info(f"Session execution completed: {successful_count}/{len(session_commands)} successful")
            
            self.monitoring.end_operation("execute_sessions", operation_id, True,
                                        successful_sessions=successful_count,
                                        total_sessions=len(session_commands))
            
            return results
            
        except Exception as e:
            self.monitoring.end_operation("execute_sessions", operation_id, False, error=str(e))
            self.monitoring.record_error("execute_sessions", e)
            return {cmd.session_name: False for cmd in session_commands}
    
    def commit_changes(self, processed_sessions: List[str], session_commands: List[SessionCommand]) -> bool:
        """Commit processed files to git."""
        if not processed_sessions:
            return True
        processed_files = [session_command.file.path for session_command in session_commands if session_command.session_name in processed_sessions]
        operation_id = self.monitoring.start_operation("commit_changes", file_count=len(processed_files))
        try:
            # Add file directories
            file_patterns = []
            for processed_file in processed_files:
                processed_file = str(processed_file)
                file_dir = os.path.dirname(processed_file)
                if file_dir:
                    file_patterns.append(f"{file_dir}/*")
                else:
                    file_patterns.append(processed_file)
            
            # Create commit message
            timestamp = self.monitoring.logger.info("Creating commit for auto trigger")
            commit_message = f"auto trigger at {timestamp}"
            
            # Commit changes
            success = self.git_manager.add_and_commit(file_patterns, commit_message)
            
            self.monitoring.end_operation("commit_changes", operation_id, success,
                                        files_committed=len(processed_sessions))
            
            return success
            
        except Exception as e:
            self.monitoring.end_operation("commit_changes", operation_id, False, error=str(e))
            self.monitoring.record_error("commit_changes", e)
            return False
    
    def cleanup_resources(self):
        """Perform resource cleanup."""
        operation_id = self.monitoring.start_operation("cleanup_resources")
        
        try:
            # Cleanup stale resources
            cleaned_resources = self.resource_manager.cleanup_stale_resources(
                self.config.git.cleanup_stale_worktrees_hours
            )
            
            # Cleanup old tmux sessions
            if self.config.tmux.cleanup_old_sessions:
                cleaned_sessions = self.tmux_manager.cleanup_old_sessions(
                    self.config.tmux.session_ttl_hours
                )
            else:
                cleaned_sessions = 0
            
            self.monitoring.logger.info(f"Cleanup completed: {cleaned_resources} resources, {cleaned_sessions} sessions")
            
            self.monitoring.end_operation("cleanup_resources", operation_id, True,
                                        cleaned_resources=cleaned_resources,
                                        cleaned_sessions=cleaned_sessions)
            
        except Exception as e:
            self.monitoring.end_operation("cleanup_resources", operation_id, False, error=str(e))
            self.monitoring.record_error("cleanup_resources", e)
    
    def run(self, output_file: Optional[str] = None) -> bool:
        """Run the complete auto trigger process."""
        overall_operation_id = self.monitoring.start_operation("auto_trigger_run")
        
        try:
            self.monitoring.logger.info("Starting auto trigger system run")
            
            # Check resource limits before proceeding
            within_limits, warnings = self.resource_manager.check_resource_limits()
            if not within_limits:
                for warning in warnings:
                    self.monitoring.logger.warning(f"Resource limit warning: {warning}")
                # Continue but with warnings
            
            # Prepare environment
            if not self.prepare_environment():
                self.monitoring.logger.error("Failed to prepare environment")
                return False
            
            # Scan and categorize files
            categorized_files = self.scan_and_categorize_files()
            
            # Process files and create session commands
            session_commands = self.process_files_by_category(categorized_files)
            
            if not session_commands:
                self.monitoring.logger.info("No files to process")
                self.monitoring.end_operation("auto_trigger_run", overall_operation_id, True,
                                            processed_sessions=0)
                return True
            
            # Write session commands to output file if specified
            if output_file:
                self._write_session_commands_to_file(session_commands, output_file)
            
            # Execute session commands
            session_results = self.execute_session_commands(session_commands)
            self.monitoring.logger.info(f"---- after execute_session_commands {session_commands} {session_results}")
            # Commit changes
            processed_sessions = [session_name for session_name, success in session_results.items() if success]
            self.monitoring.logger.info(f"---- before commit_changes ")
            self.commit_changes(processed_sessions, session_commands)
            self.monitoring.logger.info(f"---- after commit_changes ")
            
            # Cleanup resources
            self.monitoring.logger.info(f"---- before cleanup_resources ")
            self.cleanup_resources()
            self.monitoring.logger.info(f"---- before cleanup_resources ")
            
            successful_sessions = sum(1 for success in session_results.values() if success)
            self.monitoring.logger.info(f"Auto trigger run completed successfully: {successful_sessions} sessions processed")
            
            self.monitoring.end_operation("auto_trigger_run", overall_operation_id, True,
                                        processed_sessions=len(processed_sessions),
                                        successful_sessions=successful_sessions)
            
            return True
            
        except Exception as e:
            self.monitoring.logger.error(f"Auto trigger run failed: {e}")
            self.monitoring.end_operation("auto_trigger_run", overall_operation_id, False, error=str(e))
            self.monitoring.record_error("auto_trigger_run", e)
            return False
    
    def _write_session_commands_to_file(self, session_commands: List[SessionCommand], output_file: str):
        """Write session commands to output file (legacy compatibility)."""
        try:
            with open(output_file, "w", encoding="utf-8") as f:
                for cmd in session_commands:
                    f.write(f"{cmd.session_name}\n")
                    f.write(f"{cmd.startup_command}\n")
                    f.write(f"{cmd.inner_command}\n")
            
            self.monitoring.logger.info(f"Session commands written to {output_file}")
            
        except Exception as e:
            self.monitoring.logger.error(f"Failed to write session commands to {output_file}: {e}")
    
    def get_status(self) -> Dict:
        """Get comprehensive system status."""
        return {
            "system_status": self.monitoring.get_system_status(),
            "resource_stats": self.resource_manager.get_resource_stats(),
            "git_worktrees": len(self.git_manager.list_worktrees()),
            "tmux_sessions": len(self.tmux_manager.list_sessions()),
            "processed_files_count": len(self._processed_files),
            "config_summary": {
                "max_concurrent_operations": self.config.resources.max_concurrent_operations,
                "max_tmux_sessions": self.config.tmux.max_sessions,
                "monitoring_enabled": self.config.monitoring.enable_metrics,
                "trigger_types": list(self.config.trigger_types.keys())
            }
        }


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="Auto Trigger System v2.0")
    parser.add_argument("--config", type=str, help="Path to configuration file")
    parser.add_argument("--output", type=str, help="Output file for session commands")
    parser.add_argument("--status", action="store_true", help="Show system status and exit")
    parser.add_argument("--cleanup", action="store_true", help="Perform cleanup and exit")
    parser.add_argument("--generate-config", type=str, help="Generate default config file")
    
    args = parser.parse_args()
    
    try:
        # Generate default config if requested
        if args.generate_config:
            config_manager = ConfigManager()
            config_manager.save_default_config(args.generate_config)
            print(f"Default configuration saved to: {args.generate_config}")
            return 0
        
        # Initialize system
        system = AutoTriggerSystem(args.config)
        
        # Handle status request
        if args.status:
            status = system.get_status()
            print("=== Auto Trigger System Status ===")
            print(f"System Health: {'OK' if status['system_status']['health']['healthy'] else 'Issues Detected'}")
            print(f"Active Operations: {status['resource_stats']['active_operations']}/{status['resource_stats']['max_operations']}")
            print(f"Git Worktrees: {status['git_worktrees']}")
            print(f"Tmux Sessions: {status['tmux_sessions']}")
            print(f"Processed Files: {status['processed_files_count']}")
            print(f"Monitoring Enabled: {status['config_summary']['monitoring_enabled']}")
            return 0
        
        # Handle cleanup request
        if args.cleanup:
            system.cleanup_resources()
            print("Cleanup completed")
            return 0
        
        # Run normal operation
        success = system.run(args.output)
        return 0 if success else 1
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user")
        return 1
    except Exception as e:
        print(f"Fatal error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())