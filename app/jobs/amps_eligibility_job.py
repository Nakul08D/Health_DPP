import logging
import sys
import os
import argparse
from pathlib import Path
from datetime import datetime

# Add the app directory to the Python path
sys.path.append(str(Path(__file__).parent.parent))

from app.services.amps_eligibility_service import AMPSEligibilityService
from app.constants import API_ENV, ENV_S3_BUCKET

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)

logger = logging.getLogger(__name__)

def parse_arguments():
    """Parse command line arguments for date filtering."""
    parser = argparse.ArgumentParser(description='AMPS Eligibility File Generation')
    
    # Date filtering options
    parser.add_argument('--effective-date-from', 
                       help='Filter effective_date >= this date (YYYY-MM-DD)',
                       type=str)
    parser.add_argument('--effective-date-to',
                       help='Filter effective_date <= this date (YYYY-MM-DD)', 
                       type=str)
    parser.add_argument('--term-date-from',
                       help='Filter term_date >= this date (YYYY-MM-DD)',
                       type=str)
    parser.add_argument('--term-date-to',
                       help='Filter term_date <= this date (YYYY-MM-DD)',
                       type=str)
    
    # Pagination options
    parser.add_argument('--limit',
                       help='Results per page (max 10000)',
                       type=int,
                       default=1000)
    
    # Output directory
    parser.add_argument('--output-dir',
                       help='Output directory for local files',
                       type=str)
    
    return parser.parse_known_args()[0]  # Use parse_known_args to ignore unknown arguments

def validate_date_format(date_string, param_name):
    """Validate date format and return formatted date or None if invalid."""
    if not date_string:
        return None
        
    try:
        # Validate date format
        datetime.strptime(date_string, '%Y-%m-%d')
        return date_string
    except ValueError:
        logger.error(f"Invalid date format for {param_name}: {date_string}. Expected YYYY-MM-DD format.")
        return None

def main():
    """
    Main function to execute AMPS eligibility file generation.
    
    Returns:
        int: Exit code (0 for success, 1 for failure) - ALWAYS returns integer
    """
    try:
        logger.info("Starting AMPS eligibility file generation job")
        
        # Parse command line arguments - use parse_known_args to handle scheduler execution
        try:
            args = parse_arguments()
        except SystemExit:
            # If argument parsing fails (e.g., when called from scheduler), use defaults
            logger.info("Using default parameters (scheduler mode)")
            args = argparse.Namespace()
            args.effective_date_from = None
            args.effective_date_to = None
            args.term_date_from = None
            args.term_date_to = None
            args.limit = 1000
            args.output_dir = None
        
        # Log environment information
        api_env = os.getenv(API_ENV, 'production')
        s3_bucket = os.getenv(ENV_S3_BUCKET)
        logger.info(f"Running in environment: {api_env}")
        
        if api_env not in ['local']:
            if s3_bucket:
                logger.info(f"S3 bucket configured: {s3_bucket}")
            else:
                logger.warning("S3_BUCKET not configured - S3 upload will be skipped")
        
        # Initialize service
        service = AMPSEligibilityService()
        
        # Build API parameters from command line arguments
        api_params = {}
        
        # Add date filters if provided and valid
        date_mappings = {
            'effective_date_from': getattr(args, 'effective_date_from', None),
            'effective_date_to': getattr(args, 'effective_date_to', None),
            'term_date_from': getattr(args, 'term_date_from', None),
            'term_date_to': getattr(args, 'term_date_to', None)
        }
        
        for param_name, date_value in date_mappings.items():
            validated_date = validate_date_format(date_value, param_name)
            if validated_date:
                api_params[param_name] = validated_date
        
        # Add limit if specified
        if hasattr(args, 'limit') and args.limit:
            api_params['limit'] = min(args.limit, 10000)  # Respect API maximum
        
        # Use different output directory for local vs remote environments
        if hasattr(args, 'output_dir') and args.output_dir:
            output_dir = args.output_dir
        elif api_env.lower() in ['local']:
            output_dir = os.getenv("LOCAL_OUTPUT_DIR", "app/output/amps_eligibility")
        else:
            output_dir = "temp/amps_eligibility"
        
        # Log parameters being used
        if api_params:
            logger.info(f"API parameters: {api_params}")
        
        # Execute the job (will generate file even if no data found)
        logger.info(f"Processing eligibility file (will generate file with headers even if no data)")
        success = service.process_eligibility_file(
            api_params=api_params if api_params else None,
            output_dir=output_dir
        )
        
        if success:
            logger.info("AMPS eligibility file generation completed successfully")
            return 0
        else:
            logger.error("AMPS eligibility file generation failed")
            return 1
            
    except Exception as e:
        logger.error(f"Unexpected error in AMPS eligibility job: {e}")
        return 1

if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
