# CMS Directory Auto Year Detection Scheduler

## Overview

The CMS Directory PDF generation job has been enhanced with automatic year detection functionality. The scheduler now automatically determines the appropriate year configuration based on the current system date, eliminating the need for manual year specification in scheduled executions.

## Implementation Details

### Auto Year Detection Logic

```python
def run_cms_directory_pdf_generation_with_auto_year():
    # Get current year from system date
    current_year = datetime.now().year
    year_str = str(current_year)
    
    # Apply year validation and fallback logic
    if current_year < 2025:
        year_str = "2025"  # Fallback to 2025 for past years
    elif current_year > 2026:
        year_str = "2026"  # Use 2026 config for future years (HMO-POS)
    
    # Initialize service with auto-detected year
    service = CMSDirectoryService(year=year_str)
    
    # Execute workflow
    result = service.generate_and_upload(upload_to_s3=upload_to_s3)
```

### Year Configuration Mapping

| System Year | Configuration Used | Plan Type | Rationale |
|-------------|-------------------|-----------|-----------|
| < 2025 | 2025 | HMO | Fallback for past years |
| 2025 | 2025 | HMO | Current HMO configuration |
| 2026 | 2026 | HMO-POS | New HMO-POS configuration |
| > 2026 | 2026 | HMO-POS | Future-proof using latest config |

## Scheduler Configuration

### Schedule Times
- **Development**: Daily at 12:15 AM CST
- **Production**: Daily at 12:15 AM CST

### Environment Control
- **Enable Variable**: `ENABLE_CMS_DIRECTORY_JOB=true`
- **Job ID**: `cms_directory_pdf_daily_generation`
- **Trigger**: CronTrigger (daily execution)

### Required Environment Variables
```bash
ENABLE_CMS_DIRECTORY_JOB=true    # Enable scheduled execution
COREAPI_BASE_URL=<api_url>       # Core API endpoint
S3_BUCKET=<bucket_name>          # S3 bucket for uploads (dev/prod)
API_ENV=<environment>            # local/development/production
```

## Usage Examples

### Manual Execution (with specific year)
```bash
# Run with specific year
python -m app.jobs.cms_directory_job 2025
python -m app.jobs.cms_directory_job 2026

# Run with default year (2025)
python -m app.jobs.cms_directory_job
```

### Scheduled Execution
```python
# Scheduler automatically detects year and runs appropriate configuration
# No manual intervention required
```

## Benefits

1. **Automatic Year Transition**: No manual configuration changes needed when transitioning from 2025 to 2026
2. **Future-Proof**: Handles years beyond 2026 using the latest available configuration
3. **Fallback Safety**: Provides safe fallback for unexpected past years
4. **Consistent Scheduling**: Maintains the same daily schedule regardless of year
5. **Environment Awareness**: Respects environment-specific behavior (local vs production)

## Testing

Comprehensive test coverage includes:
- ✅ 2025 year detection and configuration loading
- ✅ 2026 year detection and configuration loading  
- ✅ Future year handling (uses 2026 config)
- ✅ Past year fallback (uses 2025 config)
- ✅ Error handling and logging
- ✅ Environment-specific behavior (S3 upload logic)

## Logging

The enhanced scheduler provides detailed logging:
```
INFO - Starting CMS Provider Directory PDF Generation with auto-detected year: 2026
INFO - Initializing CMS Directory Service for 2026...
INFO - Environment: production
INFO - Upload to S3: True
INFO - ✅ CMS Provider Directory PDF Generation Completed Successfully! (Year: 2026)
```

## Migration Notes

- **Backward Compatibility**: Manual execution with year parameters still works
- **No Breaking Changes**: Existing functionality remains unchanged
- **Enhanced Scheduling**: Scheduled jobs now use auto-detection instead of default year
- **Configuration Files**: Both 2025 and 2026 configurations remain available

## Files Modified

1. `app/jobs/scheduler.py` - Added auto-year detection wrapper function
2. `app/jobs/cms_directory_job.py` - Updated documentation
3. `tests/test_cms_directory_scheduler_auto_year.py` - Comprehensive test coverage
4. `docs/cms_directory_auto_year_scheduler.md` - This documentation

## Next Steps

The system is now ready for automatic year transitions. When the system date changes to 2026, the scheduler will automatically begin using the 2026 HMO-POS configuration without any manual intervention required.
