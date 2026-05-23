def ensure_directory_exists(directory_path: str) -> None:
    """Ensure directory exists, create if it doesn't"""
    import os
    os.makedirs(directory_path, exist_ok=True)