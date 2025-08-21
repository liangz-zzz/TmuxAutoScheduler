"""
Scheduler module for auto trigger system.
Provides flexible scheduling mechanisms including cron-style and interval-based scheduling.
"""

import os
import sys
import time
import signal
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Callable
import subprocess
import threading
from pathlib import Path

# Add parent directory to path for cross-module imports
parent_dir = str(Path(__file__).parent.parent.resolve())
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from config.config_manager import ConfigManager, SchedulingConfig
from monitoring.monitoring import MonitoringSystem


logger = logging.getLogger(__name__)


class SchedulerError(Exception):
    """Scheduler specific errors."""
    pass


class AutoTriggerScheduler:
    """Scheduler for auto trigger system with multiple scheduling strategies."""
    
    def __init__(self, config_path: Optional[str] = None):
        # Load configuration
        self.config_path = config_path
        self.config_manager = ConfigManager(config_path)
        self.config = self.config_manager.get_config()
        self.scheduling_config = self.config.scheduling
        
        # Initialize monitoring
        self.monitoring = MonitoringSystem(
            self.config.logging,
            self.config.monitoring
        )
        
        # Scheduler state
        self._running = False
        self._thread = None
        self._stop_event = threading.Event()
        
        # Track last run
        self._last_run = None
        self._run_count = 0
        self._error_count = 0
        
        self.monitoring.logger.info("Auto Trigger Scheduler initialized")
    
    def _get_auto_trigger_command(self) -> List[str]:
        """Get the command to run auto trigger system."""
        script_dir = Path(__file__).parent.parent
        auto_trigger_script = script_dir / "core" / "auto_trigger_v2.py"
        
        cmd = [sys.executable, str(auto_trigger_script)]
        
        # Add config if specified
        if hasattr(self, 'config_path') and self.config_path:
            cmd.extend(["--config", self.config_path])
        
        return cmd
    
    def _run_auto_trigger(self) -> bool:
        """Execute the auto trigger system."""
        operation_id = self.monitoring.start_operation("scheduled_run")
        
        try:
            cmd = self._get_auto_trigger_command()
            
            self.monitoring.logger.info(f"Running scheduled auto trigger: {' '.join(cmd)}")
            
            # Run with timeout
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.config.resources.operation_timeout_seconds,
                cwd=Path(__file__).parent
            )
            
            success = result.returncode == 0
            
            if success:
                self.monitoring.logger.info(f"Scheduled run completed successfully")
                self._run_count += 1
                self._last_run = datetime.now()
            else:
                self.monitoring.logger.error(f"Scheduled run failed: {result.stderr}")
                self._error_count += 1
            
            # Log output if in debug mode
            if self.config.logging.level.upper() == "DEBUG":
                if result.stdout:
                    self.monitoring.logger.debug(f"Auto trigger stdout: {result.stdout}")
                if result.stderr:
                    self.monitoring.logger.debug(f"Auto trigger stderr: {result.stderr}")
            
            self.monitoring.end_operation("scheduled_run", operation_id, success,
                                        return_code=result.returncode)
            
            return success
            
        except subprocess.TimeoutExpired:
            self.monitoring.logger.error("Scheduled run timed out")
            self.monitoring.end_operation("scheduled_run", operation_id, False, 
                                        error="timeout")
            self._error_count += 1
            return False
            
        except Exception as e:
            self.monitoring.logger.error(f"Error running scheduled auto trigger: {e}")
            self.monitoring.end_operation("scheduled_run", operation_id, False, 
                                        error=str(e))
            self._error_count += 1
            return False
    
    def _should_run_now(self, cron_expression: str) -> bool:
        """Check if we should run based on simplified cron expression."""
        try:
            # Simplified cron parsing for common cases
            # Format: "minute hour day month dayofweek"
            # Example: "0 */1 * * *" means every hour at minute 0
            
            now = datetime.now()
            
            # Parse the cron expression
            parts = cron_expression.split()
            if len(parts) != 5:
                self.monitoring.logger.error(f"Invalid cron expression: {cron_expression}")
                return False
            
            minute_spec, hour_spec, day_spec, month_spec, dow_spec = parts
            
            # Check minute
            if not self._matches_cron_field(minute_spec, now.minute, 0, 59):
                return False
            
            # Check hour
            if not self._matches_cron_field(hour_spec, now.hour, 0, 23):
                return False
            
            # For simplicity, we'll focus on minute and hour matching
            # and ignore day, month, dayofweek for common use cases
            
            # Don't run if we've already run in the last 50 seconds
            # (to avoid running multiple times in the same minute)
            if (self._last_run and 
                (now - self._last_run).total_seconds() < 50):
                return False
            
            return True
            
        except Exception as e:
            self.monitoring.logger.error(f"Error parsing cron expression '{cron_expression}': {e}")
            return False
    
    def _matches_cron_field(self, field_spec: str, current_value: int, min_val: int, max_val: int) -> bool:
        """Check if current value matches cron field specification."""
        # Handle wildcard
        if field_spec == "*":
            return True
        
        # Handle step values like */2
        if field_spec.startswith("*/"):
            try:
                step = int(field_spec[2:])
                return current_value % step == 0
            except ValueError:
                return False
        
        # Handle single value
        try:
            target_value = int(field_spec)
            return current_value == target_value
        except ValueError:
            pass
        
        # Handle ranges like 1-5
        if "-" in field_spec:
            try:
                start, end = map(int, field_spec.split("-"))
                return start <= current_value <= end
            except ValueError:
                pass
        
        # Handle lists like 1,3,5
        if "," in field_spec:
            try:
                values = [int(v.strip()) for v in field_spec.split(",")]
                return current_value in values
            except ValueError:
                pass
        
        return False
    
    def _scheduler_loop(self):
        """Main scheduler loop."""
        self.monitoring.logger.info("Scheduler loop started")
        
        while not self._stop_event.is_set():
            try:
                if self.scheduling_config.enable_scheduling:
                    if self._should_run_now(self.scheduling_config.check_interval_cron):
                        self.monitoring.logger.info("Cron schedule triggered, running auto trigger")
                        self._run_auto_trigger()
                
                # Sleep for 60 seconds before next check
                self._stop_event.wait(60)
                
            except KeyboardInterrupt:
                self.monitoring.logger.info("Scheduler interrupted by user")
                break
            except Exception as e:
                self.monitoring.logger.error(f"Error in scheduler loop: {e}")
                self._stop_event.wait(10)  # Wait 10 seconds before retry
    
    def start(self, daemon: bool = True):
        """Start the scheduler."""
        if self._running:
            raise SchedulerError("Scheduler is already running")
        
        self._running = True
        self._stop_event.clear()
        
        self.monitoring.logger.info(f"Starting scheduler with cron: {self.scheduling_config.check_interval_cron}")
        
        if daemon:
            self._thread = threading.Thread(target=self._scheduler_loop, daemon=True)
            self._thread.start()
        else:
            self._scheduler_loop()
    
    def stop(self):
        """Stop the scheduler."""
        if not self._running:
            return
        
        self.monitoring.logger.info("Stopping scheduler")
        self._running = False
        self._stop_event.set()
        
        if self._thread:
            self._thread.join(timeout=10)
            if self._thread.is_alive():
                self.monitoring.logger.warning("Scheduler thread did not stop gracefully")
    
    def run_once(self) -> bool:
        """Run auto trigger once immediately."""
        self.monitoring.logger.info("Running auto trigger once")
        return self._run_auto_trigger()
    
    def get_status(self) -> Dict:
        """Get scheduler status."""
        return {
            "running": self._running,
            "cron_expression": self.scheduling_config.check_interval_cron,
            "scheduling_enabled": self.scheduling_config.enable_scheduling,
            "last_run": self._last_run.isoformat() if self._last_run else None,
            "run_count": self._run_count,
            "error_count": self._error_count,
            "error_rate": self._error_count / max(self._run_count + self._error_count, 1),
            "next_run_estimate": self._get_next_run_estimate()
        }
    
    def _get_next_run_estimate(self) -> Optional[str]:
        """Estimate next run time based on cron expression."""
        try:
            # Simple estimation for common patterns
            cron_expr = self.scheduling_config.check_interval_cron
            if cron_expr == "0 */1 * * *":  # Every hour
                now = datetime.now()
                next_hour = now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
                return next_hour.isoformat()
            elif cron_expr.startswith("*/"):  # Every N minutes
                try:
                    minutes = int(cron_expr.split()[0][2:])
                    now = datetime.now()
                    next_run = now + timedelta(minutes=minutes - (now.minute % minutes))
                    next_run = next_run.replace(second=0, microsecond=0)
                    return next_run.isoformat()
                except:
                    pass
            
            return "Based on cron expression (estimation unavailable)"
        except:
            return None


def main():
    """Main entry point for standalone scheduler."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Auto Trigger Scheduler")
    parser.add_argument("--config", type=str, help="Path to configuration file")
    parser.add_argument("--daemon", action="store_true", help="Run as daemon")
    parser.add_argument("--run-once", action="store_true", help="Run once and exit")
    parser.add_argument("--status", action="store_true", help="Show scheduler status")
    
    args = parser.parse_args()
    
    try:
        scheduler = AutoTriggerScheduler(args.config)
        
        if args.status:
            status = scheduler.get_status()
            print("=== Auto Trigger Scheduler Status ===")
            print(f"Running: {status['running']}")
            print(f"Cron Expression: {status['cron_expression']}")
            print(f"Scheduling Enabled: {status['scheduling_enabled']}")
            print(f"Last Run: {status['last_run'] or 'Never'}")
            print(f"Run Count: {status['run_count']}")
            print(f"Error Count: {status['error_count']}")
            print(f"Error Rate: {status['error_rate']:.2%}")
            print(f"Next Run (est.): {status['next_run_estimate'] or 'Unknown'}")
            return 0
        
        if args.run_once:
            success = scheduler.run_once()
            return 0 if success else 1
        
        # Setup signal handlers
        def signal_handler(signum, frame):
            print(f"\nReceived signal {signum}, shutting down...")
            scheduler.stop()
            sys.exit(0)
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # Start scheduler
        scheduler.start(daemon=args.daemon)
        
        if not args.daemon:
            # Keep main thread alive
            try:
                while scheduler._running:
                    time.sleep(1)
            except KeyboardInterrupt:
                print("\nShutdown requested...")
                scheduler.stop()
        else:
            print("Scheduler started as daemon. Use Ctrl+C to stop.")
            try:
                while True:
                    time.sleep(1)
            except KeyboardInterrupt:
                scheduler.stop()
        
        return 0
        
    except Exception as e:
        print(f"Error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())