"""
ProGen Healthcare AI - Enterprise Logging System

Implements:
- Structured logging with JSON support
- Correlation ID tracking for distributed tracing
- Context-aware logging with automatic enrichment
- Performance metrics logging
- Log rotation and management
"""

import logging
import logging.handlers
import json
import sys
import time
import uuid
from datetime import datetime
from typing import Optional, Dict, Any, Union
from contextvars import ContextVar
from functools import wraps
from pathlib import Path
from contextlib import contextmanager

# Context variable for correlation ID (thread-safe)
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="")


@contextmanager
def correlation_context(request_id: Optional[str] = None):
    """
    Context manager for setting correlation ID in a scope.
    
    Usage:
        with correlation_context(request_id="abc-123"):
            logger.info("This log will have correlation ID")
    """
    old_id = correlation_id_var.get()
    new_id = request_id or str(uuid.uuid4())
    token = correlation_id_var.set(new_id)
    try:
        yield new_id
    finally:
        correlation_id_var.reset(token)


class CorrelationIDFilter(logging.Filter):
    """Filter that adds correlation ID to log records"""
    
    def filter(self, record: logging.LogRecord) -> bool:
        record.correlation_id = correlation_id_var.get() or "no-correlation-id"
        return True


class JSONFormatter(logging.Formatter):
    """
    JSON log formatter for production environments.
    
    Produces structured logs that are easily parsed by log aggregation systems
    like ELK Stack, Splunk, or CloudWatch.
    """
    
    def __init__(self, include_extra: bool = True):
        super().__init__()
        self.include_extra = include_extra
        self._skip_fields = {
            'name', 'msg', 'args', 'created', 'filename', 'funcName',
            'levelname', 'levelno', 'lineno', 'module', 'msecs',
            'pathname', 'process', 'processName', 'relativeCreated',
            'stack_info', 'exc_info', 'exc_text', 'thread', 'threadName',
            'correlation_id', 'message', 'taskName'
        }
    
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, 'correlation_id', ''),
            "source": {
                "file": record.filename,
                "function": record.funcName,
                "line": record.lineno
            }
        }
        
        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        # Add extra fields
        if self.include_extra:
            extra = {
                k: v for k, v in record.__dict__.items()
                if k not in self._skip_fields and not k.startswith('_')
            }
            if extra:
                log_data["extra"] = extra
        
        return json.dumps(log_data, default=str)


class ColoredFormatter(logging.Formatter):
    """Colored formatter for console output in development"""
    
    COLORS = {
        'DEBUG': '\033[36m',     # Cyan
        'INFO': '\033[32m',      # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',     # Red
        'CRITICAL': '\033[35m',  # Magenta
    }
    RESET = '\033[0m'
    
    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, '')
        record.levelname = f"{color}{record.levelname}{self.RESET}"
        return super().format(record)


class LoggerFactory:
    """
    Factory for creating configured loggers.
    
    Implements Factory Pattern for consistent logger creation.
    """
    
    _instance: Optional['LoggerFactory'] = None
    _initialized: bool = False
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if LoggerFactory._initialized:
            return
        
        self._loggers: Dict[str, logging.Logger] = {}
        self._root_configured = False
        LoggerFactory._initialized = True
    
    def configure(
        self,
        level: str = "INFO",
        log_file: Optional[str] = None,
        json_format: bool = False,
        max_file_size_mb: int = 100,
        backup_count: int = 5
    ) -> None:
        """
        Configure the logging system.
        
        Should be called once at application startup.
        """
        if self._root_configured:
            return
        
        root_logger = logging.getLogger()
        root_logger.setLevel(getattr(logging, level.upper()))
        
        # Remove existing handlers
        root_logger.handlers = []
        
        # Add correlation ID filter to root
        root_logger.addFilter(CorrelationIDFilter())
        
        # Console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(logging.DEBUG)
        
        if json_format:
            console_handler.setFormatter(JSONFormatter())
        else:
            console_handler.setFormatter(ColoredFormatter(
                '%(asctime)s | %(levelname)s | %(name)s | [%(correlation_id)s] | %(message)s'
            ))
        
        root_logger.addHandler(console_handler)
        
        # File handler with rotation
        if log_file:
            log_path = Path(log_file)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            
            file_handler = logging.handlers.RotatingFileHandler(
                log_file,
                maxBytes=max_file_size_mb * 1024 * 1024,
                backupCount=backup_count,
                encoding='utf-8'
            )
            file_handler.setLevel(logging.DEBUG)
            file_handler.setFormatter(JSONFormatter())
            root_logger.addHandler(file_handler)
        
        self._root_configured = True
    
    def get_logger(self, name: str) -> logging.Logger:
        """Get or create a logger with the given name"""
        if name not in self._loggers:
            logger = logging.getLogger(name)
            self._loggers[name] = logger
        return self._loggers[name]


# Global factory instance
_factory = LoggerFactory()


def get_logger(name: str) -> logging.Logger:
    """Get a logger with the given name"""
    return _factory.get_logger(name)


def configure_logging(**kwargs) -> None:
    """Configure the logging system"""
    _factory.configure(**kwargs)


def set_correlation_id(correlation_id: Optional[str] = None) -> str:
    """Set the correlation ID for the current context"""
    cid = correlation_id or str(uuid.uuid4())
    correlation_id_var.set(cid)
    return cid


def get_correlation_id() -> str:
    """Get the current correlation ID"""
    return correlation_id_var.get() or ""


class LogContext:
    """
    Context manager for adding context to log messages.
    
    Usage:
        with LogContext(request_id="123", user_id="456"):
            logger.info("Processing request")  # Includes context
    """
    
    def __init__(self, **context):
        self.context = context
        self.old_factory = None
    
    def __enter__(self):
        self.old_factory = logging.getLogRecordFactory()
        context = self.context
        
        def factory(*args, **kwargs):
            record = self.old_factory(*args, **kwargs)
            for key, value in context.items():
                setattr(record, key, value)
            return record
        
        logging.setLogRecordFactory(factory)
        return self
    
    def __exit__(self, *args):
        logging.setLogRecordFactory(self.old_factory)


def log_execution_time(logger: Optional[logging.Logger] = None, level: int = logging.INFO):
    """
    Decorator to log function execution time.
    
    Usage:
        @log_execution_time()
        async def my_function():
            ...
    """
    def decorator(func):
        nonlocal logger
        if logger is None:
            logger = get_logger(func.__module__)
        
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            start_time = time.perf_counter()
            try:
                result = await func(*args, **kwargs)
                elapsed = (time.perf_counter() - start_time) * 1000
                logger.log(level, f"{func.__name__} completed in {elapsed:.2f}ms")
                return result
            except Exception as e:
                elapsed = (time.perf_counter() - start_time) * 1000
                logger.error(f"{func.__name__} failed after {elapsed:.2f}ms: {e}")
                raise
        
        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            start_time = time.perf_counter()
            try:
                result = func(*args, **kwargs)
                elapsed = (time.perf_counter() - start_time) * 1000
                logger.log(level, f"{func.__name__} completed in {elapsed:.2f}ms")
                return result
            except Exception as e:
                elapsed = (time.perf_counter() - start_time) * 1000
                logger.error(f"{func.__name__} failed after {elapsed:.2f}ms: {e}")
                raise
        
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper
    
    return decorator


class PerformanceLogger:
    """
    Context manager for detailed performance logging.
    
    Usage:
        with PerformanceLogger("database_query") as perf:
            result = await db.query(...)
            perf.add_metric("rows_returned", len(result))
    """
    
    def __init__(self, operation: str, logger: Optional[logging.Logger] = None):
        self.operation = operation
        self.logger = logger or get_logger(__name__)
        self.metrics: Dict[str, Any] = {}
        self.start_time: float = 0
    
    def add_metric(self, key: str, value: Any) -> None:
        """Add a metric to be logged"""
        self.metrics[key] = value
    
    def __enter__(self) -> 'PerformanceLogger':
        self.start_time = time.perf_counter()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        elapsed = (time.perf_counter() - self.start_time) * 1000
        
        log_data = {
            "operation": self.operation,
            "duration_ms": round(elapsed, 2),
            "success": exc_type is None,
            **self.metrics
        }
        
        if exc_type:
            log_data["error"] = str(exc_val)
            self.logger.error(f"Performance: {self.operation}", extra=log_data)
        else:
            self.logger.info(f"Performance: {self.operation}", extra=log_data)


def setup_logging(
    level: str = "INFO",
    json_format: bool = False,
    log_file: Optional[str] = None
) -> None:
    """
    Setup the logging system for the application.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        json_format: Use JSON formatting for logs (production)
        log_file: Optional file path for log output
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    
    # Clear existing handlers
    root_logger.handlers.clear()
    
    # Add correlation ID filter
    correlation_filter = CorrelationIDFilter()
    
    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.addFilter(correlation_filter)
    
    if json_format:
        console_handler.setFormatter(JSONFormatter())
    else:
        console_handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - [%(correlation_id)s] - %(message)s'
        ))
    
    root_logger.addHandler(console_handler)
    
    # File handler (if specified)
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.handlers.RotatingFileHandler(
            log_file,
            maxBytes=10_000_000,  # 10MB
            backupCount=5
        )
        file_handler.addFilter(correlation_filter)
        file_handler.setFormatter(JSONFormatter() if json_format else logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - [%(correlation_id)s] - %(message)s'
        ))
        root_logger.addHandler(file_handler)
    
    # Suppress noisy loggers
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("urllib3").setLevel(logging.WARNING)
