def generate_version_id(conn):
    """
    Generate the next version ID in the format KRS-VER-XXXXXX.
    
    Args:
        conn: An existing PostgreSQL database connection
    
    Returns:
        str: The next version ID (e.g., 'KRS-VER-000001', 'KRS-VER-000018')
    """
    cursor = conn.cursor()
    
    try:
        # Retrieve the latest version_id from the document_versions table
        cursor.execute(
            "SELECT version_id FROM document_versions ORDER BY version_id DESC LIMIT 1"
        )
        result = cursor.fetchone()
        
        if result is None:
            # No versions exist, return the first version ID
            return "KRS-VER-000001"
        
        latest_id = result[0]
        
        # Extract the numeric portion from the latest version ID
        # Format is KRS-VER-XXXXXX, so extract the last 6 digits
        numeric_part = int(latest_id.split('-')[-1])
        
        # Increment by one and format with zero padding
        next_number = numeric_part + 1
        next_id = f"KRS-VER-{next_number:06d}"
        
        return next_id
    
    finally:
        cursor.close()
