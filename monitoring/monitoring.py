"""
Monitoring and logging module for auto_trigger system.
Provides structured logging, metrics collection, and health monitoring.
"""

import os
import sys
import logging
import logging.handlers
import json
import time
import psutil
import threading
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, field, asdict
from collections import defaultdict, deque
from enum import Enum
import traceback

from pathlib import Path

# Add parent directory to path for cross-module imports
parent_dir = str(Path(__file__).parent.parent.resolve())
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from config.config_manager import LoggingConfig, MonitoringConfig


class MetricType(Enum):
    """Types of metrics."""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    TIMER = "timer"


@dataclass
class Metric:
    """Represents a metric measurement."""
    name: str
    value: float
    metric_type: MetricType
    labels: Dict[str, str] = field(default_factory=dict)
    timestamp: float = field(default_factory=time.time)


@dataclass
class HealthCheck:
    """Health check result."""
    name: str
    status: bool
    message: str
    timestamp: float = field(default_factory=time.time)
    duration_ms: Optional[float] = None


@dataclass
class OperationStats:
    """Statistics for an operation."""
    operation_name: str
    total_count: int = 0
    success_count: int = 0
    error_count: int = 0
    total_duration: float = 0.0
    avg_duration: float = 0.0
    last_success: Optional[float] = None
    last_error: Optional[float] = None
    error_rate: float = 0.0


class StructuredLogger:
    """Structured logging with JSON output support."""
    
    def __init__(self, name: str, config: LoggingConfig):
        self.logger = logging.getLogger(name)
        self.config = config
        self._setup_logger()
    
    def _setup_logger(self):
        """Setup logger with configuration."""
        # Clear existing handlers
        for handler in self.logger.handlers[:]:
            self.logger.removeHandler(handler)
        
        # Set level
        level = getattr(logging, self.config.level.upper(), logging.INFO)
        self.logger.setLevel(level)
        
        # Create formatter
        if self.config.enable_structured_logging:
            formatter = StructuredFormatter()
        else:
            formatter = logging.Formatter(self.config.format)
        
        # Console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)
        
        # File handler if configured
        if self.config.file:
            try:
                file_handler = logging.handlers.RotatingFileHandler(
                    self.config.file,
                    maxBytes=self.config.max_file_size_mb * 1024 * 1024,
                    backupCount=self.config.backup_count
                )
                file_handler.setFormatter(formatter)
                self.logger.addHandler(file_handler)
            except Exception as e:
                self.logger.error(f"Failed to setup file logging: {e}")
    
    def log(self, level: str, message: str, **kwargs):
        """Log with structured data."""
        extra = {"structured_data": kwargs} if kwargs else {}
        getattr(self.logger, level.lower())(message, extra=extra)
    
    def info(self, message: str, **kwargs):
        """Log info message."""
        self.log("info", message, **kwargs)
    
    def error(self, message: str, **kwargs):
        """Log error message."""
        self.log("error", message, **kwargs)
    
    def warning(self, message: str, **kwargs):
        """Log warning message."""
        self.log("warning", message, **kwargs)
    
    def debug(self, message: str, **kwargs):
        """Log debug message."""
        self.log("debug", message, **kwargs)


class StructuredFormatter(logging.Formatter):
    """JSON formatter for structured logging."""
    
    def format(self, record):
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno
        }
        
        # Add structured data if present
        if hasattr(record, 'structured_data'):
            log_entry.update(record.structured_data)
        
        # Add exception info if present
        if record.exc_info:
            log_entry["exception"] = traceback.format_exception(*record.exc_info)
        
        return json.dumps(log_entry)


class MetricsCollector:
    """Collects and manages metrics."""
    
    def __init__(self, config: MonitoringConfig):
        self.config = config
        self.metrics: List[Metric] = []
        self.operation_stats: Dict[str, OperationStats] = {}
        self._lock = threading.Lock()
        
        # Recent metrics for quick access
        self.recent_metrics = deque(maxlen=1000)
        
        # Start background cleanup if monitoring enabled
        if config.enable_metrics:
            self._start_cleanup_thread()
    
    def _start_cleanup_thread(self):
        """Start background thread for metric cleanup."""
        def cleanup_worker():
            while True:
                try:
                    time.sleep(300)  # Clean every 5 minutes
                    self._cleanup_old_metrics()
                except Exception as e:
                    logging.getLogger(__name__).error(f"Metrics cleanup error: {e}")
        
        thread = threading.Thread(target=cleanup_worker, daemon=True)
        thread.start()
    
    def _cleanup_old_metrics(self):
        """Remove old metrics to prevent memory buildup."""
        cutoff_time = time.time() - 3600  # Keep 1 hour of metrics
        
        with self._lock:
            self.metrics = [m for m in self.metrics if m.timestamp > cutoff_time]
    
    def record_metric(self, name: str, value: float, metric_type: MetricType = MetricType.GAUGE,
                     labels: Optional[Dict[str, str]] = None):
        """Record a metric."""
        if not self.config.enable_metrics:
            return
        
        metric = Metric(
            name=name,
            value=value,
            metric_type=metric_type,
            labels=labels or {}
        )
        
        with self._lock:
            self.metrics.append(metric)
            self.recent_metrics.append(metric)
    
    def increment_counter(self, name: str, value: float = 1.0, labels: Optional[Dict[str, str]] = None):
        """Increment a counter metric."""
        self.record_metric(name, value, MetricType.COUNTER, labels)
    
    def set_gauge(self, name: str, value: float, labels: Optional[Dict[str, str]] = None):
        """Set a gauge metric."""
        self.record_metric(name, value, MetricType.GAUGE, labels)
    
    def record_timer(self, name: str, duration: float, labels: Optional[Dict[str, str]] = None):
        """Record a timer metric."""
        self.record_metric(name, duration, MetricType.TIMER, labels)
    
    def record_operation_start(self, operation: str) -> str:
        """Record start of an operation."""
        operation_id = f"{operation}_{int(time.time() * 1000)}"
        self.record_metric(f"{operation}_started", 1, MetricType.COUNTER, {"operation_id": operation_id})
        return operation_id
    
    def record_operation_end(self, operation: str, operation_id: str, success: bool, duration: float):
        """Record end of an operation."""
        status = "success" if success else "error"
        
        # Record individual metrics
        self.record_metric(f"{operation}_completed", 1, MetricType.COUNTER, {
            "operation_id": operation_id,
            "status": status
        })
        self.record_timer(f"{operation}_duration", duration, {"status": status})
        
        # Update operation statistics
        with self._lock:
            if operation not in self.operation_stats:
                self.operation_stats[operation] = OperationStats(operation_name=operation)
            
            stats = self.operation_stats[operation]
            stats.total_count += 1
            stats.total_duration += duration
            stats.avg_duration = stats.total_duration / stats.total_count
            
            if success:
                stats.success_count += 1
                stats.last_success = time.time()
            else:
                stats.error_count += 1
                stats.last_error = time.time()
            
            stats.error_rate = stats.error_count / stats.total_count if stats.total_count > 0 else 0.0
    
    def get_metrics(self, name_filter: Optional[str] = None, 
                   since: Optional[float] = None) -> List[Metric]:
        """Get metrics with optional filtering."""
        with self._lock:
            metrics = self.metrics.copy()
        
        if name_filter:
            metrics = [m for m in metrics if name_filter in m.name]
        
        if since:
            metrics = [m for m in metrics if m.timestamp >= since]
        
        return metrics
    
    def get_operation_stats(self) -> Dict[str, OperationStats]:
        """Get operation statistics."""
        with self._lock:
            return {k: v for k, v in self.operation_stats.items()}
    
    def get_error_rate(self, operation: Optional[str] = None) -> float:
        """Get error rate for operation or overall."""
        with self._lock:
            if operation and operation in self.operation_stats:
                return self.operation_stats[operation].error_rate
            
            # Calculate overall error rate
            total_operations = sum(s.total_count for s in self.operation_stats.values())
            total_errors = sum(s.error_count for s in self.operation_stats.values())
            
            return total_errors / total_operations if total_operations > 0 else 0.0


class HealthMonitor:
    """Health monitoring system."""
    
    def __init__(self, config: MonitoringConfig):
        self.config = config
        self.health_checks: Dict[str, Callable[[], HealthCheck]] = {}
        self.health_results: Dict[str, HealthCheck] = {}
        self._lock = threading.Lock()
        
        # Register default health checks
        self._register_default_checks()
        
        if config.enable_health_checks:
            self._start_health_check_thread()
    
    def _register_default_checks(self):
        """Register default health checks."""
        self.register_health_check("disk_space", self._check_disk_space)
        self.register_health_check("memory_usage", self._check_memory_usage)
        self.register_health_check("process_count", self._check_process_count)
    
    def _start_health_check_thread(self):
        """Start background health checking."""
        def health_check_worker():
            while True:
                try:
                    time.sleep(self.config.health_check_interval)
                    self.run_all_health_checks()
                except Exception as e:
                    logging.getLogger(__name__).error(f"Health check error: {e}")
        
        thread = threading.Thread(target=health_check_worker, daemon=True)
        thread.start()
    
    def register_health_check(self, name: str, check_func: Callable[[], HealthCheck]):
        """Register a health check function."""
        with self._lock:
            self.health_checks[name] = check_func
    
    def run_health_check(self, name: str) -> HealthCheck:
        """Run a specific health check."""
        if name not in self.health_checks:
            return HealthCheck(
                name=name,
                status=False,
                message=f"Health check '{name}' not found"
            )
        
        try:
            start_time = time.time()
            result = self.health_checks[name]()
            end_time = time.time()
            
            result.duration_ms = (end_time - start_time) * 1000
            
            with self._lock:
                self.health_results[name] = result
            
            return result
            
        except Exception as e:
            result = HealthCheck(
                name=name,
                status=False,
                message=f"Health check failed: {str(e)}"
            )
            
            with self._lock:
                self.health_results[name] = result
            
            return result
    
    def run_all_health_checks(self) -> Dict[str, HealthCheck]:
        """Run all registered health checks."""
        results = {}
        
        for name in self.health_checks:
            results[name] = self.run_health_check(name)
        
        return results
    
    def get_health_status(self) -> Dict[str, Any]:
        """Get overall health status."""
        with self._lock:
            results = self.health_results.copy()
        
        overall_healthy = all(check.status for check in results.values())
        
        return {
            "healthy": overall_healthy,
            "checks": {name: asdict(check) for name, check in results.items()},
            "timestamp": time.time()
        }
    
    def _check_disk_space(self) -> HealthCheck:
        """Check available disk space."""
        try:
            disk_usage = psutil.disk_usage('.')
            free_space_mb = disk_usage.free / (1024 * 1024)
            
            # Consider healthy if more than 1GB free
            healthy = free_space_mb > 1024
            
            return HealthCheck(
                name="disk_space",
                status=healthy,
                message=f"Free disk space: {free_space_mb:.2f} MB"
            )
        except Exception as e:
            return HealthCheck(
                name="disk_space",
                status=False,
                message=f"Failed to check disk space: {e}"
            )
    
    def _check_memory_usage(self) -> HealthCheck:
        """Check memory usage."""
        try:
            memory = psutil.virtual_memory()
            memory_usage_percent = memory.percent
            
            # Consider healthy if less than 90% memory used
            healthy = memory_usage_percent < 90
            
            return HealthCheck(
                name="memory_usage",
                status=healthy,
                message=f"Memory usage: {memory_usage_percent:.1f}%"
            )
        except Exception as e:
            return HealthCheck(
                name="memory_usage",
                status=False,
                message=f"Failed to check memory usage: {e}"
            )
    
    def _check_process_count(self) -> HealthCheck:
        """Check number of running processes."""
        try:
            process_count = len(psutil.pids())
            
            # Consider healthy if less than 1000 processes
            healthy = process_count < 1000
            
            return HealthCheck(
                name="process_count",
                status=healthy,
                message=f"Running processes: {process_count}"
            )
        except Exception as e:
            return HealthCheck(
                name="process_count",
                status=False,
                message=f"Failed to check process count: {e}"
            )


class MonitoringSystem:
    """Main monitoring system combining logging, metrics, and health checks."""
    
    def __init__(self, logging_config: LoggingConfig, monitoring_config: MonitoringConfig):
        self.logging_config = logging_config
        self.monitoring_config = monitoring_config
        
        # Initialize components
        self.logger = StructuredLogger("auto_trigger", logging_config)
        self.metrics = MetricsCollector(monitoring_config)
        self.health = HealthMonitor(monitoring_config)
        
        # Operation tracking
        self._active_operations: Dict[str, float] = {}
        self._operation_lock = threading.Lock()
        
        self.logger.info("Monitoring system initialized", 
                        metrics_enabled=monitoring_config.enable_metrics,
                        health_checks_enabled=monitoring_config.enable_health_checks)
    
    def start_operation(self, operation_name: str, **context) -> str:
        """Start tracking an operation."""
        operation_id = self.metrics.record_operation_start(operation_name)
        
        with self._operation_lock:
            self._active_operations[operation_id] = time.time()
        
        self.logger.info(f"Started operation: {operation_name}", 
                        operation_id=operation_id, **context)
        
        return operation_id
    
    def end_operation(self, operation_name: str, operation_id: str, 
                     success: bool = True, **context):
        """End tracking an operation."""
        end_time = time.time()
        
        with self._operation_lock:
            start_time = self._active_operations.pop(operation_id, end_time)
        
        duration = end_time - start_time
        
        self.metrics.record_operation_end(operation_name, operation_id, success, duration)
        
        log_level = "info" if success else "error"
        self.logger.log(log_level, f"Completed operation: {operation_name}", 
                       operation_id=operation_id, duration=duration, 
                       success=success, **context)
    
    def record_error(self, operation: str, error: Exception, **context):
        """Record an error."""
        self.metrics.increment_counter("errors_total", labels={"operation": operation})
        
        self.logger.error(f"Error in {operation}: {str(error)}", 
                         operation=operation, error_type=type(error).__name__,
                         **context, exc_info=True)
    
    def get_system_status(self) -> Dict[str, Any]:
        """Get comprehensive system status."""
        health_status = self.health.get_health_status()
        operation_stats = self.metrics.get_operation_stats()
        error_rate = self.metrics.get_error_rate()
        
        with self._operation_lock:
            active_operations = len(self._active_operations)
        
        return {
            "timestamp": time.time(),
            "health": health_status,
            "operations": {
                "active_count": active_operations,
                "stats": {name: asdict(stats) for name, stats in operation_stats.items()},
                "overall_error_rate": error_rate
            },
            "alerts": self._generate_alerts(health_status, error_rate)
        }
    
    def _generate_alerts(self, health_status: Dict[str, Any], error_rate: float) -> List[Dict[str, Any]]:
        """Generate alerts based on system status."""
        alerts = []
        
        # Health alerts
        if not health_status["healthy"]:
            for check_name, check_result in health_status["checks"].items():
                if not check_result["status"]:
                    alerts.append({
                        "type": "health_check_failed",
                        "severity": "warning",
                        "message": f"Health check '{check_name}' failed: {check_result['message']}",
                        "timestamp": check_result["timestamp"]
                    })
        
        # Error rate alerts
        if self.monitoring_config.alert_on_failures and error_rate > self.monitoring_config.max_error_rate:
            alerts.append({
                "type": "high_error_rate",
                "severity": "critical",
                "message": f"Error rate ({error_rate:.2%}) exceeds threshold ({self.monitoring_config.max_error_rate:.2%})",
                "timestamp": time.time()
            })
        
        return alerts