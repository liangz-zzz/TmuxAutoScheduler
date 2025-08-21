"""
Resource management module for auto_trigger system.
Handles resource tracking, cleanup, and limits enforcement.
"""

import os
import shutil
import threading
import time
import psutil
import signal
import subprocess
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set, Tuple, Any
from dataclasses import dataclass, field
from pathlib import Path
from collections import defaultdict
import logging

import sys
from pathlib import Path

# Add parent directory to path for cross-module imports
parent_dir = str(Path(__file__).parent.parent.resolve())
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from config.config_manager import ResourceConfig
from monitoring.monitoring import MonitoringSystem
from error_handler import ErrorContext, AutoTriggerError

logger = logging.getLogger(__name__)


@dataclass
class ResourceUsage:
    """Resource usage information."""
    memory_mb: float = 0.0
    disk_mb: float = 0.0
    cpu_percent: float = 0.0
    process_count: int = 0
    open_files: int = 0
    timestamp: float = field(default_factory=time.time)


@dataclass
class ManagedResource:
    """Represents a managed resource."""
    resource_id: str
    resource_type: str  # 'worktree', 'tmux_session', 'temp_file', 'process'
    path: Optional[str] = None
    pid: Optional[int] = None
    session_name: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    last_accessed: float = field(default_factory=time.time)
    metadata: Dict[str, Any] = field(default_factory=dict)
    auto_cleanup: bool = True


class ResourceTracker:
    """Tracks system resource usage."""
    
    def __init__(self, monitoring_system: Optional[MonitoringSystem] = None):
        self.monitoring = monitoring_system
        self._lock = threading.Lock()
        self.usage_history: List[ResourceUsage] = []
        self.max_history_size = 100
    
    def get_current_usage(self) -> ResourceUsage:
        """Get current resource usage."""
        try:
            # Memory usage
            memory = psutil.virtual_memory()
            memory_mb = memory.used / (1024 * 1024)
            
            # Disk usage
            disk = psutil.disk_usage('.')
            disk_mb = disk.used / (1024 * 1024)
            
            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=0.1)
            
            # Process count
            process_count = len(psutil.pids())
            
            # Open files (approximate)
            try:
                current_process = psutil.Process()
                open_files = len(current_process.open_files())
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                open_files = 0
            
            usage = ResourceUsage(
                memory_mb=memory_mb,
                disk_mb=disk_mb,
                cpu_percent=cpu_percent,
                process_count=process_count,
                open_files=open_files
            )
            
            # Record metrics if monitoring is available
            if self.monitoring:
                self.monitoring.metrics.set_gauge("system_memory_mb", memory_mb)
                self.monitoring.metrics.set_gauge("system_disk_mb", disk_mb)
                self.monitoring.metrics.set_gauge("system_cpu_percent", cpu_percent)
                self.monitoring.metrics.set_gauge("system_process_count", process_count)
                self.monitoring.metrics.set_gauge("system_open_files", open_files)
            
            # Store in history
            with self._lock:
                self.usage_history.append(usage)
                if len(self.usage_history) > self.max_history_size:
                    self.usage_history.pop(0)
            
            return usage
            
        except Exception as e:
            logger.error(f"Error getting resource usage: {e}")
            return ResourceUsage()  # Return empty usage on error
    
    def get_usage_trend(self, minutes: int = 10) -> Dict[str, float]:
        """Get resource usage trend over specified minutes."""
        cutoff_time = time.time() - (minutes * 60)
        
        with self._lock:
            recent_usage = [u for u in self.usage_history if u.timestamp >= cutoff_time]
        
        if len(recent_usage) < 2:
            return {"memory_trend": 0.0, "disk_trend": 0.0, "cpu_trend": 0.0}
        
        # Calculate trends (positive = increasing, negative = decreasing)
        first = recent_usage[0]
        last = recent_usage[-1]
        
        memory_trend = last.memory_mb - first.memory_mb
        disk_trend = last.disk_mb - first.disk_mb
        cpu_trend = last.cpu_percent - first.cpu_percent
        
        return {
            "memory_trend": memory_trend,
            "disk_trend": disk_trend,
            "cpu_trend": cpu_trend,
            "samples": len(recent_usage)
        }


class ResourceManager:
    """Manages system resources and enforces limits."""
    
    def __init__(self, config: ResourceConfig, monitoring_system: Optional[MonitoringSystem] = None):
        self.config = config
        self.monitoring = monitoring_system
        self.tracker = ResourceTracker(monitoring_system)
        
        # Resource tracking
        self._resources: Dict[str, ManagedResource] = {}
        self._resource_lock = threading.Lock()
        
        # Cleanup tracking
        self._last_cleanup = time.time()
        self._cleanup_interval = config.cleanup_interval_hours * 3600
        
        # Operation limits
        self._active_operations = 0
        self._operations_lock = threading.Lock()
        
        # Start background monitoring if enabled
        if config.enable_resource_monitoring:
            self._start_monitoring_thread()
    
    def _start_monitoring_thread(self):
        """Start background resource monitoring."""
        def monitoring_worker():
            while True:
                try:
                    time.sleep(60)  # Monitor every minute
                    self._check_resource_limits()
                    self._periodic_cleanup()
                except Exception as e:
                    logger.error(f"Resource monitoring error: {e}")
        
        thread = threading.Thread(target=monitoring_worker, daemon=True)
        thread.start()
        logger.info("Started resource monitoring thread")
    
    def register_resource(self, resource: ManagedResource) -> bool:
        """Register a resource for management."""
        with self._resource_lock:
            if resource.resource_id in self._resources:
                logger.warning(f"Resource already registered: {resource.resource_id}")
                return False
            
            self._resources[resource.resource_id] = resource
            
        if self.monitoring:
            self.monitoring.metrics.increment_counter("resources_registered",
                labels={"type": resource.resource_type})
        
        logger.debug(f"Registered resource: {resource.resource_id} ({resource.resource_type})")
        return True
    
    def unregister_resource(self, resource_id: str) -> bool:
        """Unregister a resource."""
        with self._resource_lock:
            resource = self._resources.pop(resource_id, None)
        
        if resource:
            if self.monitoring:
                self.monitoring.metrics.increment_counter("resources_unregistered",
                    labels={"type": resource.resource_type})
            
            logger.debug(f"Unregistered resource: {resource_id}")
            return True
        
        return False
    
    def update_resource_access(self, resource_id: str):
        """Update last accessed time for a resource."""
        with self._resource_lock:
            if resource_id in self._resources:
                self._resources[resource_id].last_accessed = time.time()
    
    def get_resource(self, resource_id: str) -> Optional[ManagedResource]:
        """Get a managed resource by ID."""
        with self._resource_lock:
            return self._resources.get(resource_id)
    
    def list_resources(self, resource_type: Optional[str] = None) -> List[ManagedResource]:
        """List managed resources, optionally filtered by type."""
        with self._resource_lock:
            resources = list(self._resources.values())
        
        if resource_type:
            resources = [r for r in resources if r.resource_type == resource_type]
        
        return resources
    
    def acquire_operation_slot(self) -> bool:
        """Acquire a slot for running an operation."""
        with self._operations_lock:
            if self._active_operations >= self.config.max_concurrent_operations:
                logger.warning(f"Operation slot limit reached: {self._active_operations}")
                return False
            
            self._active_operations += 1
        
        if self.monitoring:
            self.monitoring.metrics.set_gauge("active_operations", self._active_operations)
        
        return True
    
    def release_operation_slot(self):
        """Release an operation slot."""
        with self._operations_lock:
            if self._active_operations > 0:
                self._active_operations -= 1
        
        if self.monitoring:
            self.monitoring.metrics.set_gauge("active_operations", self._active_operations)
    
    def check_resource_limits(self) -> Tuple[bool, List[str]]:
        """Check if system is within resource limits."""
        usage = self.tracker.get_current_usage()
        warnings = []
        within_limits = True
        
        # Check disk usage
        if self.config.max_disk_usage_mb > 0 and usage.disk_mb > self.config.max_disk_usage_mb:
            warnings.append(f"Disk usage ({usage.disk_mb:.1f} MB) exceeds limit ({self.config.max_disk_usage_mb} MB)")
            within_limits = False
        
        # Check memory usage (80% of available)
        available_memory = psutil.virtual_memory().available / (1024 * 1024)
        if available_memory < 500:  # Less than 500MB available
            warnings.append(f"Low memory: only {available_memory:.1f} MB available")
            within_limits = False
        
        # Check CPU usage
        if usage.cpu_percent > 90:
            warnings.append(f"High CPU usage: {usage.cpu_percent:.1f}%")
            within_limits = False
        
        # Check operation slots
        with self._operations_lock:
            if self._active_operations >= self.config.max_concurrent_operations:
                warnings.append(f"Operation limit reached: {self._active_operations}/{self.config.max_concurrent_operations}")
                within_limits = False
        
        return within_limits, warnings
    
    def _check_resource_limits(self):
        """Periodic resource limit checking."""
        within_limits, warnings = self.check_resource_limits()
        
        if not within_limits:
            for warning in warnings:
                logger.warning(warning)
            
            if self.monitoring:
                self.monitoring.metrics.increment_counter("resource_limit_warnings")
                self.monitoring.record_error("resource_limits", 
                    AutoTriggerError("Resource limits exceeded", 
                                   context=ErrorContext(operation="resource_check")))
    
    def cleanup_stale_resources(self, max_age_hours: Optional[int] = None) -> int:
        """Clean up stale resources."""
        if max_age_hours is None:
            max_age_hours = 24  # Default 24 hours
        
        max_age_seconds = max_age_hours * 3600
        current_time = time.time()
        cleaned_count = 0
        
        with self._resource_lock:
            stale_resources = []
            
            for resource_id, resource in self._resources.items():
                if not resource.auto_cleanup:
                    continue
                
                age = current_time - resource.last_accessed
                if age > max_age_seconds:
                    stale_resources.append((resource_id, resource))
            
            # Remove stale resources from tracking
            for resource_id, resource in stale_resources:
                del self._resources[resource_id]
        
        # Clean up the actual resources
        for resource_id, resource in stale_resources:
            try:
                if self._cleanup_resource(resource):
                    cleaned_count += 1
                    logger.info(f"Cleaned up stale resource: {resource_id} (age: {age/3600:.1f}h)")
            except Exception as e:
                logger.error(f"Error cleaning up resource {resource_id}: {e}")
        
        if self.monitoring and cleaned_count > 0:
            self.monitoring.metrics.increment_counter("resources_cleaned", cleaned_count)
        
        return cleaned_count
    
    def _cleanup_resource(self, resource: ManagedResource) -> bool:
        """Clean up a specific resource."""
        try:
            if resource.resource_type == "worktree":
                return self._cleanup_worktree(resource)
            elif resource.resource_type == "tmux_session":
                return self._cleanup_tmux_session(resource)
            elif resource.resource_type == "temp_file":
                return self._cleanup_temp_file(resource)
            elif resource.resource_type == "process":
                return self._cleanup_process(resource)
            else:
                logger.warning(f"Unknown resource type for cleanup: {resource.resource_type}")
                return False
                
        except Exception as e:
            logger.error(f"Error cleaning up {resource.resource_type} {resource.resource_id}: {e}")
            return False
    
    def _cleanup_worktree(self, resource: ManagedResource) -> bool:
        """Clean up a git worktree."""
        if not resource.path or not os.path.exists(resource.path):
            return True
        
        try:
            # Try git worktree remove first
            subprocess.run(["git", "worktree", "remove", resource.path, "--force"],
                         check=True, capture_output=True, timeout=30)
            return True
        except subprocess.CalledProcessError:
            # Fall back to manual removal
            try:
                shutil.rmtree(resource.path, ignore_errors=True)
                return True
            except Exception as e:
                logger.error(f"Failed to manually remove worktree {resource.path}: {e}")
                return False
    
    def _cleanup_tmux_session(self, resource: ManagedResource) -> bool:
        """Clean up a tmux session."""
        if not resource.session_name:
            return True
        
        try:
            subprocess.run(["tmux", "kill-session", "-t", resource.session_name],
                         check=True, capture_output=True, timeout=10)
            return True
        except subprocess.CalledProcessError:
            # Session might already be dead
            return True
        except Exception as e:
            logger.error(f"Failed to kill tmux session {resource.session_name}: {e}")
            return False
    
    def _cleanup_temp_file(self, resource: ManagedResource) -> bool:
        """Clean up temporary files."""
        if not resource.path or not os.path.exists(resource.path):
            return True
        
        try:
            if os.path.isfile(resource.path):
                os.remove(resource.path)
            elif os.path.isdir(resource.path):
                shutil.rmtree(resource.path, ignore_errors=True)
            return True
        except Exception as e:
            logger.error(f"Failed to remove temp file {resource.path}: {e}")
            return False
    
    def _cleanup_process(self, resource: ManagedResource) -> bool:
        """Clean up a process."""
        if not resource.pid:
            return True
        
        try:
            process = psutil.Process(resource.pid)
            
            # Try graceful termination first
            process.terminate()
            
            # Wait up to 10 seconds for graceful shutdown
            try:
                process.wait(timeout=10)
            except psutil.TimeoutExpired:
                # Force kill if still running
                process.kill()
                process.wait(timeout=5)
            
            return True
            
        except psutil.NoSuchProcess:
            # Process already terminated
            return True
        except Exception as e:
            logger.error(f"Failed to cleanup process {resource.pid}: {e}")
            return False
    
    def _periodic_cleanup(self):
        """Perform periodic cleanup if needed."""
        current_time = time.time()
        
        if current_time - self._last_cleanup >= self._cleanup_interval:
            logger.info("Starting periodic resource cleanup")
            
            try:
                cleaned = self.cleanup_stale_resources()
                logger.info(f"Periodic cleanup completed: {cleaned} resources cleaned")
                self._last_cleanup = current_time
                
            except Exception as e:
                logger.error(f"Error during periodic cleanup: {e}")
    
    def force_cleanup_all(self) -> Dict[str, int]:
        """Force cleanup of all managed resources."""
        logger.warning("Starting forced cleanup of all resources")
        
        cleanup_stats = defaultdict(int)
        
        with self._resource_lock:
            resources_to_cleanup = list(self._resources.items())
            self._resources.clear()
        
        for resource_id, resource in resources_to_cleanup:
            try:
                if self._cleanup_resource(resource):
                    cleanup_stats[resource.resource_type] += 1
                    cleanup_stats["total"] += 1
            except Exception as e:
                logger.error(f"Error in forced cleanup of {resource_id}: {e}")
                cleanup_stats["errors"] += 1
        
        logger.warning(f"Forced cleanup completed: {dict(cleanup_stats)}")
        return dict(cleanup_stats)
    
    def get_resource_stats(self) -> Dict[str, Any]:
        """Get resource management statistics."""
        with self._resource_lock:
            resources = list(self._resources.values())
        
        with self._operations_lock:
            active_operations = self._active_operations
        
        # Count by type
        type_counts = defaultdict(int)
        for resource in resources:
            type_counts[resource.resource_type] += 1
        
        # Current usage
        usage = self.tracker.get_current_usage()
        within_limits, warnings = self.check_resource_limits()
        
        return {
            "resource_counts": dict(type_counts),
            "total_resources": len(resources),
            "active_operations": active_operations,
            "max_operations": self.config.max_concurrent_operations,
            "current_usage": {
                "memory_mb": usage.memory_mb,
                "disk_mb": usage.disk_mb,
                "cpu_percent": usage.cpu_percent,
                "process_count": usage.process_count
            },
            "within_limits": within_limits,
            "warnings": warnings,
            "last_cleanup": self._last_cleanup,
            "next_cleanup": self._last_cleanup + self._cleanup_interval
        }