"""
SFTP utility for file operations with SSH key authentication from AWS Secrets Manager.
"""

import io
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any, Union

import paramiko
from paramiko import SSHClient, AutoAddPolicy
from stat import S_ISDIR

from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.constants import SFTP_DEFAULT_PORT, SFTP_DEFAULT_TIMEOUT, SFTP_CONNECTION_RETRIES


logger = logging.getLogger(__name__)


class SFTPError(Exception):
    """Custom exception for SFTP operations."""
    pass


class SFTPUtil:
    """SFTP utility class with AWS Secrets Manager integration."""
    
    def __init__(self, host: str, username: str, secret_name: str, private_key_field: str = 'qualexa_key1',
                 password_field: str = 'password', use_password: bool = False,
                 port: int = SFTP_DEFAULT_PORT, timeout: int = SFTP_DEFAULT_TIMEOUT):
        """
        Initialize SFTP utility.

        Args:
            host: SFTP server hostname or IP
            username: SFTP username
            secret_name: AWS Secrets Manager secret name containing SSH private key or password
            private_key_field: Field name in secret containing the private key
            password_field: Field name in secret containing the password
            use_password: If True, use password authentication instead of private key
            port: SFTP port (default: 22)
            timeout: Connection timeout in seconds
        """
        self.host = host
        self.username = username
        self.secret_name = secret_name
        self.private_key_field = private_key_field
        self.password_field = password_field
        self.use_password = use_password
        self.port = port
        self.timeout = timeout

        self._ssh_client = None
        self._sftp_client = None
        self._private_key = None
        self._password = None

    def _get_password(self) -> str:
        """
        Retrieve password from AWS Secrets Manager.

        Returns:
            Password string

        Raises:
            SFTPError: If password retrieval fails
        """
        if self._password is None:
            try:
                logger.info(f"Retrieving password from secret: {self.secret_name}")

                # Get the password from secrets manager
                secrets_manager = SecretsManagerUtils()
                secret_data = secrets_manager.get_secret(self.secret_name)
                password = secret_data.get(self.password_field)

                if not password:
                    raise SFTPError(f"Password '{self.password_field}' not found in secret")

                self._password = password
            except SFTPError:
                raise
            except Exception as e:
                logger.exception(f"Failed to retrieve password from secret '{self.secret_name}'")
                raise SFTPError(f"Password retrieval failed: {str(e)}") from e

        return self._password

    def _get_private_key(self) -> paramiko.PKey:
        """
        Retrieve SSH private key from AWS Secrets Manager.

        Returns:
            Paramiko private key object

        Raises:
            SFTPError: If key retrieval or parsing fails
        """
        if self._private_key is None:
            try:
                logger.info(f"Retrieving SSH private key from secret: {self.secret_name}")

                # Get the private key from secrets manager
                secrets_manager = SecretsManagerUtils()
                secret_data = secrets_manager.get_secret(self.secret_name)
                private_key_str = secret_data.get(self.private_key_field)

                if not private_key_str:
                    raise SFTPError(f"Private key '{self.private_key_field}' not found in secret")

                # Normalize the private key format
                normalized_key = self._normalize_private_key(private_key_str)

                # Try different key types
                key_types = [
                    paramiko.RSAKey,
                    paramiko.ECDSAKey,
                    paramiko.Ed25519Key
                ]

                for key_type in key_types:
                    try:
                        key_file = io.StringIO(normalized_key)
                        self._private_key = key_type.from_private_key(key_file)
                        logger.info(f"Loaded {key_type.__name__} private key")
                        break
                    except paramiko.SSHException:
                        continue

                if self._private_key is None:
                    raise SFTPError("Unsupported private key type")
                    
            except SFTPError:
                raise
            except Exception as e:
                logger.exception(f"Failed to retrieve private key from secret '{self.secret_name}'")
                raise SFTPError(f"Private key retrieval failed: {str(e)}") from e
        
        return self._private_key
    
    def _normalize_private_key(self, private_key_str: str) -> str:
        """
        Normalize private key format for paramiko parsing.
        
        Args:
            private_key_str: Raw private key string from secrets manager
            
        Returns:
            Properly formatted private key string
        """
        try:
            # Remove any extra whitespace and normalize line endings
            key_lines = []
            
            # Split by potential line breaks and clean each line
            raw_lines = private_key_str.strip().split()
            
            current_line = ""
            for part in raw_lines:
                if part.startswith('-----BEGIN'):
                    # Start of key header
                    if current_line:
                        key_lines.append(current_line.strip())
                    current_line = part
                elif part.endswith('-----'):
                    # End of header or footer
                    current_line += " " + part if current_line else part
                    key_lines.append(current_line.strip())
                    current_line = ""
                elif part.startswith('-----END'):
                    # Start of footer
                    if current_line:
                        key_lines.append(current_line.strip())
                    current_line = part
                else:
                    # Key data
                    if current_line and not current_line.startswith('-----'):
                        current_line += part
                    elif current_line.startswith('-----'):
                        # This is part of header/footer
                        current_line += " " + part
                    else:
                        current_line = part
            
            # Add any remaining line
            if current_line:
                key_lines.append(current_line.strip())
            
            # Rebuild the key with proper formatting
            formatted_lines = []
            for line in key_lines:
                line = line.strip()
                if not line:
                    continue
                    
                if line.startswith('-----BEGIN') or line.startswith('-----END'):
                    # Header and footer lines
                    formatted_lines.append(line)
                else:
                    # Key data - split into 64-character lines
                    while len(line) > 64:
                        formatted_lines.append(line[:64])
                        line = line[64:]
                    if line:
                        formatted_lines.append(line)
            
            normalized_key = '\n'.join(formatted_lines)
            
            # Validate key format
            if not normalized_key.startswith('-----BEGIN') or not normalized_key.endswith('-----'):
                raise SFTPError("Invalid private key format")
            
            return normalized_key
            
        except Exception as e:
            logger.exception("Private key normalization failed")
            raise SFTPError(f"Private key normalization failed: {str(e)}") from e

    def connect(self) -> None:
        """
        Establish SFTP connection using either password or private key authentication.

        Raises:
            SFTPError: If connection fails
        """
        try:
            if self._ssh_client is not None:
                return

            auth_method = "password" if self.use_password else "private key"
            logger.info(f"Connecting to {self.username}@{self.host}:{self.port} using {auth_method}")

            # Create SSH client
            self._ssh_client = SSHClient()
            self._ssh_client.set_missing_host_key_policy(AutoAddPolicy())

            # Connect with retries
            for attempt in range(SFTP_CONNECTION_RETRIES):
                try:
                    if self.use_password:
                        # Password authentication
                        password = self._get_password()
                        self._ssh_client.connect(
                            hostname=self.host,
                            port=self.port,
                            username=self.username,
                            password=password,
                            timeout=self.timeout,
                            compress=True,
                            look_for_keys=False,
                            allow_agent=False
                        )
                    else:
                        # Private key authentication
                        private_key = self._get_private_key()
                        self._ssh_client.connect(
                            hostname=self.host,
                            port=self.port,
                            username=self.username,
                            pkey=private_key,
                            timeout=self.timeout,
                            compress=True
                        )
                    break
                except Exception as e:
                    if attempt == SFTP_CONNECTION_RETRIES - 1:
                        raise
                    logger.warning(f"Connection attempt {attempt + 1} failed: {str(e)}")

            # Open SFTP channel
            self._sftp_client = self._ssh_client.open_sftp()
            logger.info(f"SFTP connection established using {auth_method}")

        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"SFTP connection failed to {self.host}: {e}")
            self.disconnect()
            raise SFTPError(f"Connection failed: {str(e)}") from e
    
    def disconnect(self) -> None:
        """Close SFTP connection."""
        try:
            if self._sftp_client:
                self._sftp_client.close()
                self._sftp_client = None
                
            if self._ssh_client:
                self._ssh_client.close()
                self._ssh_client = None
                
        except Exception as e:
            logger.warning(f"Error during disconnect: {str(e)}")
    
    def __enter__(self):
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.disconnect()
    
    def _ensure_connected(self) -> None:
        """Ensure SFTP connection is active."""
        if self._sftp_client is None:
            self.connect()
    
    def list_files(self, remote_path: str = ".") -> List[Dict[str, Any]]:
        """
        List files in remote directory.
        
        Args:
            remote_path: Remote directory path
            
        Returns:
            List of file information dictionaries
            
        Raises:
            SFTPError: If listing fails
        """
        try:
            self._ensure_connected()
            
            files = []
            for entry in self._sftp_client.listdir_attr(remote_path):
                file_info = {
                    'name': entry.filename,
                    'size': entry.st_size,
                    'modified_time': entry.st_mtime,
                    'is_directory': S_ISDIR(entry.st_mode),
                    'permissions': oct(entry.st_mode)[-3:],
                    'full_path': f"{remote_path.rstrip('/')}/{entry.filename}"
                }
                files.append(file_info)
            
            logger.info(f"Listed {len(files)} items in {remote_path}")
            return files
            
        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Failed to list files in {remote_path}")
            raise SFTPError(f"List files failed: {str(e)}") from e
    
    def download_file(self, remote_path: str, local_path: str) -> bool:
        """
        Download file from SFTP server.
        
        Args:
            remote_path: Remote file path
            local_path: Local file path to save
            
        Returns:
            True if download successful
            
        Raises:
            SFTPError: If download fails
        """
        try:
            self._ensure_connected()
            
            # Ensure local directory exists
            local_dir = Path(local_path).parent
            local_dir.mkdir(parents=True, exist_ok=True)
            
            # Download file
            self._sftp_client.get(remote_path, local_path)
            
            # Verify file was downloaded
            if not Path(local_path).exists():
                raise SFTPError("File download verification failed")
            
            file_size = Path(local_path).stat().st_size
            logger.info(f"Downloaded {remote_path} ({file_size} bytes)")
            return True
            
        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Failed to download {remote_path}")
            raise SFTPError(f"Download failed: {str(e)}") from e
    
    def upload_file(self, local_path: str, remote_path: str) -> bool:
        """
        Upload file to SFTP server.

        Args:
            local_path: Local file path
            remote_path: Remote file path

        Returns:
            True if upload successful

        Raises:
            SFTPError: If upload fails
        """
        try:
            self._ensure_connected()

            if not Path(local_path).exists():
                raise SFTPError(f"Local file does not exist: {local_path}")

            remote_dir = remote_path.rsplit('/', 1)[0] if '/' in remote_path else ''
            if remote_dir:
                self._create_remote_directory(remote_dir)

            file_size = Path(local_path).stat().st_size
            self._sftp_client.put(local_path, remote_path)

            logger.info(f"Uploaded {remote_path} ({file_size} bytes)")
            return True

        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Failed to upload {local_path}: {e}")
            raise SFTPError(f"Upload failed: {str(e)}") from e

    def upload_file_content(self, content: str, remote_path: str) -> bool:
        """
        Upload file content directly to SFTP server without requiring a local file.

        Args:
            content: File content as string
            remote_path: Remote file path

        Returns:
            True if upload successful

        Raises:
            SFTPError: If upload fails
        """
        try:
            self._ensure_connected()

            remote_dir = remote_path.rsplit('/', 1)[0] if '/' in remote_path else ''
            if remote_dir:
                self._create_remote_directory(remote_dir)

            file_obj = io.StringIO(content)
            content_size = len(content)
            self._sftp_client.putfo(file_obj, remote_path)

            logger.info(f"Uploaded content to {remote_path} ({content_size} bytes)")
            return True

        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Failed to upload content to {remote_path} : {e}")
            raise SFTPError(f"Upload content failed: {str(e)}") from e
    
    def delete_file(self, remote_path: str) -> bool:
        """
        Delete file from SFTP server.
        
        Args:
            remote_path: Remote file path to delete
            
        Returns:
            True if deletion successful
            
        Raises:
            SFTPError: If deletion fails
        """
        try:
            self._ensure_connected()
            self._sftp_client.remove(remote_path)
            logger.info(f"Deleted {remote_path}")
            return True
            
        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Failed to delete {remote_path}")
            raise SFTPError(f"Delete failed: {str(e)}") from e
    
    def file_exists(self, remote_path: str) -> bool:
        """
        Check if file exists on SFTP server.
        
        Args:
            remote_path: Remote file path to check
            
        Returns:
            True if file exists
        """
        try:
            self._ensure_connected()
            self._sftp_client.stat(remote_path)
            return True
        except FileNotFoundError:
            return False
        except Exception as e:
            logger.exception(f"Error checking existence of {remote_path}")
            return False
    
    def get_file_info(self, remote_path: str) -> Dict[str, Any]:
        """
        Get information about a remote file.
        
        Args:
            remote_path: Remote file path
            
        Returns:
            File information dictionary
            
        Raises:
            SFTPError: If getting file info fails
        """
        try:
            self._ensure_connected()
            stat = self._sftp_client.stat(remote_path)
            
            file_info = {
                'path': remote_path,
                'size': stat.st_size,
                'modified_time': stat.st_mtime,
                'is_directory': S_ISDIR(stat.st_mode),
                'permissions': oct(stat.st_mode)[-3:]
            }
            
            return file_info
            
        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Failed to get file info for {remote_path}")
            raise SFTPError(f"Get file info failed: {str(e)}") from e
    
    def _create_remote_directory(self, remote_path: str) -> None:
        """
        Create remote directory recursively.
        
        Args:
            remote_path: Remote directory path to create
        """
        # Normalize the path (remove trailing slashes)
        remote_path = remote_path.rstrip('/')
        if not remote_path or remote_path == '/':
            return
        
        # Check if directory already exists
        try:
            stat = self._sftp_client.stat(remote_path)
            if S_ISDIR(stat.st_mode):
                return
            else:
                # Path exists but is not a directory
                raise SFTPError(f"Path exists but is not a directory: {remote_path}")
        except FileNotFoundError:
            # Directory doesn't exist, need to create it
            pass
        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Error checking directory {remote_path}")
            raise SFTPError(f"Directory check failed: {str(e)}") from e
        
        # Split path using forward slash (SFTP/POSIX standard)
        parent_dir = remote_path.rsplit('/', 1)[0] if '/' in remote_path else ''
        
        # Recursively create parent directory first
        if parent_dir and parent_dir != remote_path:
            self._create_remote_directory(parent_dir)
        
        # Check again if current directory exists (parent creation might have been needed)
        try:
            stat = self._sftp_client.stat(remote_path)
            if S_ISDIR(stat.st_mode):
                return
        except FileNotFoundError:
            # Still doesn't exist, now we can create it
            pass
        
        # Create the current directory
        try:
            self._sftp_client.mkdir(remote_path)
            logger.info(f"Created directory: {remote_path}")
        except OSError as e:
            # Check if it was created by another process in the meantime
            try:
                stat = self._sftp_client.stat(remote_path)
                if S_ISDIR(stat.st_mode):
                    return
            except:
                pass
            logger.exception(f"Failed to create directory {remote_path}")
            raise SFTPError(f"Directory creation failed: {str(e)}") from e
    
    def create_directory(self, remote_path: str) -> bool:
        """
        Create directory on SFTP server.
        
        Args:
            remote_path: Remote directory path to create
            
        Returns:
            True if directory creation successful
            
        Raises:
            SFTPError: If directory creation fails
        """
        try:
            self._ensure_connected()
            self._create_remote_directory(remote_path)
            return True
            
        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Failed to create directory {remote_path}")
            raise SFTPError(f"Create directory failed: {str(e)}") from e
    
    def delete_directory(self, remote_path: str, recursive: bool = False) -> bool:
        """
        Delete directory from SFTP server.
        
        Args:
            remote_path: Remote directory path to delete
            recursive: If True, delete directory and all contents
            
        Returns:
            True if deletion successful
            
        Raises:
            SFTPError: If deletion fails
        """
        try:
            self._ensure_connected()
            
            if recursive:
                # Delete all contents first
                for item in self.list_files(remote_path):
                    item_path = item['full_path']
                    if item['is_directory']:
                        self.delete_directory(item_path, recursive=True)
                    else:
                        self.delete_file(item_path)
            
            self._sftp_client.rmdir(remote_path)
            logger.info(f"Deleted directory: {remote_path}")
            return True
            
        except SFTPError:
            raise
        except Exception as e:
            logger.exception(f"Failed to delete directory {remote_path}")
            raise SFTPError(f"Delete directory failed: {str(e)}") from e


def create_sftp_client(host: str, username: str, secret_name: str,
                      port: int = SFTP_DEFAULT_PORT, 
                      timeout: int = SFTP_DEFAULT_TIMEOUT) -> SFTPUtil:
    """
    Factory function to create SFTP client.
    
    Args:
        host: SFTP server hostname
        username: SFTP username
        secret_name: AWS Secrets Manager secret name
        port: SFTP port
        timeout: Connection timeout
        
    Returns:
        Configured SFTPUtil instance
    """
    return SFTPUtil(
        host=host,
        username=username,
        secret_name=secret_name,
        port=port,
        timeout=timeout
    )

def create_sftp_client_from_vendor_config(vendor_config: Dict[str, Any],
                                         secrets_data: Dict[str, Any]) -> SFTPUtil:
    """
    Factory function to create SFTP client from vendor configuration.
    Supports both password and private key authentication.

    Args:
        vendor_config: Vendor SFTP configuration
        secrets_data: Secret data from AWS Secrets Manager

    Returns:
        Configured SFTPUtil instance

    Raises:
        SFTPError: If configuration is invalid
    """
    try:
        secret_keys = vendor_config['secret_keys']
        sftp_settings = vendor_config['sftp_settings']

        # Extract connection details from secrets
        host = secrets_data.get(secret_keys['host'])
        username = secrets_data.get(secret_keys['username'])
        private_key_field = secret_keys.get('private_key', '')
        password_field = secret_keys.get('password', 'password')

        if not host or not username:
            raise SFTPError("Missing required SFTP connection details in secrets")

        # Determine authentication method
        # If private_key_field is empty or not provided, use password authentication
        use_password = not private_key_field or private_key_field == ''

        logger.info(f"Creating SFTP client with {'password' if use_password else 'private key'} authentication")

        return SFTPUtil(
            host=host,
            username=username,
            secret_name=vendor_config['secret_name'],
            private_key_field=private_key_field if private_key_field else 'private_key',
            password_field=password_field,
            use_password=use_password,
            port=sftp_settings.get('port', SFTP_DEFAULT_PORT),
            timeout=sftp_settings.get('timeout', SFTP_DEFAULT_TIMEOUT)
        )

    except KeyError as e:
        raise SFTPError(f"Invalid vendor configuration: missing key {e}")
    except Exception as e:
        raise SFTPError(f"Error creating SFTP client from vendor config: {e}")
