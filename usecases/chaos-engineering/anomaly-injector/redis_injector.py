import subprocess
import logging
import time
from typing import Dict, Optional, List

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(message)s')

class KubernetesRedisInjector:
    """ 
    Executes commands on Redis instances running in Kubernetes pods to inject failures / attacks 
    """

    def __init__(self, namespace: str):
        self.namespace = namespace
        self.active_operations: Dict[str, str] = {}  # operation_name -> service_name
        self._ensure_kubectl_available()

    def _run_command(self, command: str) -> tuple[bool, str]:
        """Run a shell command and return success status and output"""
        try:
            result = subprocess.run(
                command, 
                shell=True, 
                capture_output=True, 
                text=True, 
                check=False
            )
            return result.returncode == 0, result.stdout + result.stderr
        except Exception as e:
            return False, str(e)

    def _ensure_kubectl_available(self):
        """Ensure kubectl is available and accessible"""
        success, output = self._run_command("kubectl version --client")
        if not success:
            logging.error("❌ kubectl not available or not configured properly")
            logging.error(f"Error: {output}")
            exit(1)
        else:
            logging.info("✅ kubectl is available and configured")

    def _check_redis_service_exists(self, service_name: str) -> bool:
        """Check if the Redis service/deployment exists in the namespace"""
        command = f"kubectl get deployment {service_name} -n {self.namespace}"
        success, output = self._run_command(command)
        if not success:
            logging.error(f"❌ Redis service/deployment '{service_name}' not found in namespace '{self.namespace}'")
            logging.error(f"Error: {output}")
            return False
        return True


    def flush_redis_cache(self, service_name: str, duration_seconds : Optional[int] = 0, operation_name: Optional[str] = None) -> bool:
        """
        Execute FLUSHALL command on Redis to clear all data.
        
        Args:
            service_name (str): Redis service/deployment name
            duration_seconds (int): Keep flushing active for this many seconds
            operation_name (str): Optional custom name for tracking this operation
            
        Returns:
            bool: True if successful, False otherwise
        """
        if operation_name is None:
            operation_name = f"flushall-{service_name}-{int(time.time())}"

        # Check if service exists
        if not self._check_redis_service_exists(service_name):
            return False

        logging.info(f"Executing FLUSHALL on Redis service '{service_name}' in namespace '{self.namespace}'...")

        # Keep executing FLUSHALL command if duration is set
        if duration_seconds and duration_seconds > 0:
            start_time = time.time()
            while (time.time() - start_time) < duration_seconds: 
                command = f"kubectl exec -it -n {self.namespace} deployment/{service_name} -- redis-cli FLUSHALL"
                success, output = self._run_command(command)
                time.sleep(0.05)
        else:
            # one-off execution
            command = f"kubectl exec -it -n {self.namespace} deployment/{service_name} -- redis-cli FLUSHALL"
            success, output = self._run_command(command)
            
        # success if we arrive here
        logging.info(f"✅ Successfully executed FLUSHALL on {service_name} for {duration_seconds if duration_seconds else 'one-off'} seconds")
        logging.info(f"Redis response: {output.strip()}")
        
        # Track the operation
        self.active_operations[operation_name] = service_name
        
        return True
        
    
    
    def disable_caching_memory_limit(self, service_name: str, duration_seconds: int):
        """
        Disable caching by setting memory limit to minimum, forcing immediate eviction
        """
        
        # Store original memory settings
        success, original_memory = self.execute_redis_command(service_name, "CONFIG GET maxmemory")
        success, original_policy = self.execute_redis_command(service_name, "CONFIG GET maxmemory-policy")
        
        try:
            # Set minimal memory limit and aggressive eviction
            self.execute_redis_command(service_name, "CONFIG SET maxmemory 1")
            self.execute_redis_command(service_name, "CONFIG SET maxmemory-policy allkeys-lru")
            
            logging.info(f"Disabled caching for {duration_seconds} seconds using memory limit")
            time.sleep(duration_seconds)
        finally:
            self.execute_redis_command(
                service_name, 
                f"CONFIG SET maxmemory {original_memory.split()[1] if original_memory else '1gb'}"
            )
            self.execute_redis_command(
                service_name, 
                f"CONFIG SET maxmemory-policy {original_policy.split()[1] if original_policy else 'noeviction'}"
            )            
            logging.info("Restored original memory settings")


    
    def execute_redis_command(self, service_name: str, redis_command: str, 
                             operation_name: Optional[str] = None) -> tuple[bool, str]:
        """
        Execute a custom Redis command on the specified service.
        
        Args:
            service_name (str): Redis service/deployment name
            redis_command (str): Redis command to execute (e.g., "INFO", "KEYS '*'", "FLUSHDB")
            operation_name (str): Optional custom name for tracking this operation
            
        Returns:
            tuple[bool, str]: Success status and command output
        """
        if operation_name is None:
            operation_name = f"custom-{service_name}-{int(time.time())}"

        # Check if service exists
        if not self._check_redis_service_exists(service_name):
            return False, "Service not found"

        # Execute custom Redis command
        command = f"kubectl exec -it -n {self.namespace} deployment/{service_name} -- redis-cli {redis_command}"
        logging.info(f"Executing Redis command '{redis_command}' on service '{service_name}' in namespace '{self.namespace}'...")
        logging.info(f"Full command: {command}")
        
        success, output = self._run_command(command)
        
        if success:
            logging.info(f"✅ Successfully executed '{redis_command}' on {service_name}")
            logging.info(f"Redis response: {output.strip()}")
            # Track the operation
            self.active_operations[operation_name] = service_name
            return True, output.strip()
        else:
            logging.error(f"❌ Failed to execute '{redis_command}' on {service_name}")
            logging.error(f"Error: {output}")
            return False, output

    def get_redis_info(self, service_name: str) -> tuple[bool, str]:
        """
        Get Redis server information.
        
        Args:
            service_name (str): Redis service/deployment name
            
        Returns:
            tuple[bool, str]: Success status and Redis info output
        """
        return self.execute_redis_command(service_name, "INFO")

    def get_redis_keys(self, service_name: str, pattern: str = "'*'") -> tuple[bool, List[str]]:
        """
        Get Redis keys matching a pattern.
        
        Args:
            service_name (str): Redis service/deployment name
            pattern (str): Key pattern to match (default: "*" for all keys)
            
        Returns:
            tuple[bool, List[str]]: Success status and list of keys
        """
        success, output = self.execute_redis_command(service_name, f"KEYS {pattern}")
        if success:
            # Parse keys from output (each key on a new line)
            keys = [key.strip() for key in output.split('\n') if key.strip()]
            return True, keys
        return False, []

    def flush_redis_database(self, service_name: str, db_number: int = 0, 
                           operation_name: Optional[str] = None) -> bool:
        """
        Execute FLUSHDB command on a specific Redis database.
        
        Args:
            service_name (str): Redis service/deployment name
            db_number (int): Database number to flush (default: 0)
            operation_name (str): Optional custom name for tracking this operation
            
        Returns:
            bool: True if successful, False otherwise
        """
        if operation_name is None:
            operation_name = f"flushdb-{db_number}-{service_name}-{int(time.time())}"

        # Select database and flush it
        redis_command = f"SELECT {db_number} && redis-cli FLUSHDB"
        command = f"kubectl exec -it -n {self.namespace} deployment/{service_name} -- sh -c \"redis-cli SELECT {db_number} && redis-cli FLUSHDB\""
        
        logging.info(f"Executing FLUSHDB on database {db_number} of Redis service '{service_name}' in namespace '{self.namespace}'...")
        
        success, output = self._run_command(command)
        
        if success:
            logging.info(f"✅ Successfully executed FLUSHDB on database {db_number} of {service_name}")
            logging.info(f"Redis response: {output.strip()}")
            # Track the operation
            self.active_operations[operation_name] = service_name
            return True
        else:
            logging.error(f"❌ Failed to execute FLUSHDB on database {db_number} of {service_name}")
            logging.error(f"Error: {output}")
            return False

    def list_active_operations(self):
        """List all operations tracked by this instance"""
        if not self.active_operations:
            logging.info("No operations tracked")
            return
            
        logging.info("Tracked operations:")
        for operation_name, service_name in self.active_operations.items():
            logging.info(f"  - {operation_name} -> {service_name}")

    def clear_operation_history(self):
        """Clear the operation tracking history"""
        self.active_operations.clear()
        logging.info("Operation history cleared")

    def get_active_operation_count(self) -> int:
        """Get the number of tracked operations"""
        return len(self.active_operations)

    def cleanup_all_experiments(self):
        pass


# Example usage
if __name__ == "__main__":
    namespace = "online-boutique-cornaca"
    redis_service = "redis-cart"
    
    # Initialize the injector
    injector = KubernetesRedisInjector(namespace)
    
    try:
        # Get Redis info
        logging.info("Getting Redis info...")
        success, info = injector.get_redis_info(redis_service)
        if success:
            logging.info("Redis server info retrieved successfully")
        
        # Get current keys
        logging.info("Getting current Redis keys...")
        success, keys = injector.get_redis_keys(redis_service)
        if success:
            logging.info(f"Found {len(keys)} keys in Redis")
            if keys:
                logging.info(f"Sample keys: {keys[:5]}")  # Show first 5 keys
        
        # Flush all data
        logging.info("Flushing all Redis data...")
        success = injector.flush_redis_cache(redis_service)
        if success:
            logging.info("Redis cache flushed successfully")
        
        # Verify flush worked
        logging.info("Verifying flush...")
        success, keys_after = injector.get_redis_keys(redis_service)
        if success:
            logging.info(f"Keys after flush: {len(keys_after)}")
        
        # Show operation history
        injector.list_active_operations()
        logging.info(f"Total tracked operations: {injector.get_active_operation_count()}")
        
    except KeyboardInterrupt:
        logging.info("Interrupted by user")
    except Exception as e:
        logging.error(f"Unexpected error: {e}")
