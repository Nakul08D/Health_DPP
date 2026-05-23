"""
SMTP Email Utility

This module provides utilities for sending emails via SMTP with attachments.
It supports environment-specific configurations and AWS Secrets Manager integration.
"""

import json
import os
import smtplib
from datetime import datetime
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Dict, List, Optional, Any

from app.utils.logging_utils import get_logger
from app.utils.secrets_manager_utils import SecretsManagerUtils
from app.constants import API_ENV

logger = get_logger(__name__)


class SMTPError(Exception):
    """Custom exception for SMTP-related errors."""
    pass


class SMTPEmailClient:
    """Client for sending emails via SMTP."""
    
    def __init__(self, config_path: Optional[str] = None, api_env: Optional[str] = None):
        """
        Initialize SMTP email client.
        
        Args:
            config_path: Path to SMTP configuration JSON file
            api_env: API environment (local, development, production)
        """
        self.config_path = config_path or "app/config/smtp_config.json"
        self.api_env = api_env or os.getenv(API_ENV, 'local')
        self.config = self._load_config()
        self.smtp_credentials = None
        self._initialize_credentials()
        logger.info(f"Initialized SMTPEmailClient for environment: {self.api_env}")
    
    def _load_config(self) -> Dict:
        """Load SMTP configuration from JSON file."""
        try:
            with open(self.config_path, 'r', encoding='utf-8') as file:
                config = json.load(file)
                logger.info("Successfully loaded SMTP configuration")
                return config.get('smtp_settings', {})
        except FileNotFoundError:
            logger.error(f"SMTP config file not found: {self.config_path}")
            raise SMTPError(f"SMTP config file not found: {self.config_path}")
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON in SMTP config file: {e}")
            raise SMTPError(f"Invalid JSON in SMTP config file: {e}")
    
    def _initialize_credentials(self):
        """Initialize SMTP credentials from AWS Secrets Manager."""
        try:
            secret_name = self.config.get('secret_name')
            if not secret_name:
                logger.warning("No secret_name configured for SMTP")
                return
            
            # Get credentials from Secrets Manager
            secrets_manager = SecretsManagerUtils()
            secret_data = secrets_manager.get_secret(secret_name)
            
            if not secret_data:
                logger.error(f"Failed to retrieve secret: {secret_name}")
                raise SMTPError(f"Failed to retrieve SMTP credentials from secret: {secret_name}")
            
            # Map secret keys to credentials
            secret_keys = self.config.get('secret_keys', {})
            self.smtp_credentials = {
                'host': secret_data.get(secret_keys.get('smtp_host', 'smtp_host')),
                'port': int(secret_data.get(secret_keys.get('smtp_port', 'smtp_port'), 587)),
                'username': secret_data.get(secret_keys.get('smtp_username', 'smtp_username')),
                'password': secret_data.get(secret_keys.get('smtp_password', 'smtp_password')),
                'use_tls': secret_data.get(secret_keys.get('use_tls', 'use_tls'), 'true').lower() == 'true'
            }
            
            logger.info(f"Successfully initialized SMTP credentials from secret: {secret_name}")
            
        except Exception as e:
            logger.error(f"Error initializing SMTP credentials: {e}", exc_info=True)
            raise SMTPError(f"Failed to initialize SMTP credentials: {e}")
    
    def _get_environment_config(self) -> Dict:
        """Get environment-specific email configuration."""
        env_config = self.config.get('environment_specific', {}).get(self.api_env, {})
        base_config = self.config.get('email_settings', {})
        
        # Merge environment-specific config with base config
        merged_config = base_config.copy()
        merged_config.update(env_config)
        
        return merged_config
    
    def _create_email_message(
        self,
        to_emails: List[str],
        subject: str,
        body: str,
        from_email: Optional[str] = None,
        from_name: Optional[str] = None,
        cc_emails: Optional[List[str]] = None,
        attachments: Optional[List[str]] = None
    ) -> MIMEMultipart:
        """
        Create email message with optional attachments.

        Args:
            to_emails: List of recipient email addresses
            subject: Email subject
            body: Email body text
            from_email: Sender email address
            from_name: Sender name
            cc_emails: List of CC email addresses
            attachments: List of file paths to attach

        Returns:
            MIMEMultipart email message
        """
        # Create message
        msg = MIMEMultipart()
        
        # Set sender
        if from_name:
            msg['From'] = f"{from_name} <{from_email}>"
        else:
            msg['From'] = from_email
        
        # Set recipients
        msg['To'] = ', '.join(to_emails)
        
        if cc_emails:
            msg['Cc'] = ', '.join(cc_emails)
        
        # Set subject
        msg['Subject'] = subject
        
        # Add body
        msg.attach(MIMEText(body, 'plain'))
        
        # Add attachments
        if attachments:
            for file_path in attachments:
                if not os.path.exists(file_path):
                    logger.warning(f"Attachment file not found: {file_path}")
                    continue
                
                try:
                    with open(file_path, 'rb') as file:
                        part = MIMEBase('application', 'octet-stream')
                        part.set_payload(file.read())
                    
                    encoders.encode_base64(part)
                    filename = os.path.basename(file_path)
                    part.add_header('Content-Disposition', f'attachment; filename= {filename}')
                    msg.attach(part)
                    logger.info(f"Attached file: {filename}")
                    
                except Exception as e:
                    logger.error(f"Error attaching file {file_path}: {e}")
        
        return msg
    
    def send_email(
        self,
        to_emails: Optional[List[str]] = None,
        subject: Optional[str] = None,
        body: Optional[str] = None,
        attachments: Optional[List[str]] = None,
        **kwargs
    ) -> bool:
        """
        Send email via SMTP.

        Args:
            to_emails: List of recipient email addresses (overrides config)
            subject: Email subject (overrides config template)
            body: Email body (overrides config template)
            attachments: List of file paths to attach
            **kwargs: Additional parameters for template formatting (e.g., date, record_count)

        Returns:
            True if email sent successfully, False otherwise
        """
        try:
            if not self.smtp_credentials:
                logger.error("SMTP credentials not initialized")
                return False

            # Get environment-specific configuration
            env_config = self._get_environment_config()

            # Determine recipients
            recipients = to_emails or env_config.get('to_emails', [])
            if not recipients:
                logger.error("No recipient email addresses configured")
                return False

            cc_emails = env_config.get('cc_emails', [])
            bcc_emails = env_config.get('bcc_emails', [])

            # Format subject
            if not subject:
                subject_template = env_config.get('subject_template', 'Diagnosis Procedure Claim Report')
                subject_prefix = env_config.get('subject_prefix', '')
                subject = subject_prefix + subject_template.format(**kwargs)

            # Format body
            if not body:
                body_template = env_config.get('body_template', 'Please find attached the report.')
                body = body_template.format(**kwargs)

            # Get sender info
            from_email = env_config.get('from_email', 'noreply@healthy-ms.com')
            from_name = env_config.get('from_name', 'Qualexa Data Pipeline')

            # Create email message
            msg = self._create_email_message(
                to_emails=recipients,
                subject=subject,
                body=body,
                from_email=from_email,
                from_name=from_name,
                cc_emails=cc_emails,
                attachments=attachments
            )

            # Send email
            all_recipients = recipients + cc_emails + bcc_emails

            logger.info(f"Connecting to SMTP server: {self.smtp_credentials['host']}:{self.smtp_credentials['port']}")

            with smtplib.SMTP(self.smtp_credentials['host'], self.smtp_credentials['port']) as server:
                if self.smtp_credentials['use_tls']:
                    server.starttls()
                    logger.info("TLS enabled")

                server.login(self.smtp_credentials['username'], self.smtp_credentials['password'])
                logger.info("SMTP authentication successful")

                server.send_message(msg, from_addr=from_email, to_addrs=all_recipients)
                logger.info(f"Email sent successfully to {len(all_recipients)} recipient(s)")

            return True

        except smtplib.SMTPAuthenticationError as e:
            logger.error(f"SMTP authentication failed: {e}")
            return False
        except smtplib.SMTPException as e:
            logger.error(f"SMTP error occurred: {e}")
            return False
        except Exception as e:
            logger.error(f"Error sending email: {e}", exc_info=True)
            return False
    
    def send_file_via_email(
        self,
        file_path: str,
        record_count: int = 0,
        date_str: Optional[str] = None,
        **kwargs
    ) -> bool:
        """
        Send a file via email with default formatting.
        
        Args:
            file_path: Path to file to send
            record_count: Number of records in the file
            date_str: Date string for email subject/body
            **kwargs: Additional parameters for template formatting
            
        Returns:
            True if email sent successfully, False otherwise
        """
        if not os.path.exists(file_path):
            logger.error(f"File not found: {file_path}")
            return False
        
        # Use current date if not provided
        if not date_str:
            date_str = datetime.now().strftime("%Y-%m-%d")
        
        # Send email with attachment
        return self.send_email(
            attachments=[file_path],
            date=date_str,
            record_count=record_count,
            **kwargs
        )


def create_smtp_client(config_path: Optional[str] = None, api_env: Optional[str] = None) -> SMTPEmailClient:
    """
    Factory function to create SMTP email client.
    
    Args:
        config_path: Path to SMTP configuration JSON file
        api_env: API environment
        
    Returns:
        Configured SMTPEmailClient instance
    """
    return SMTPEmailClient(config_path=config_path, api_env=api_env)

