from .postgresql import get_connection

def get_next_document_id():
    """
    Generate the next document ID in the format KRS-DOC-XXXXXX.
    
    Returns:
        str: The next document ID (e.g., 'KRS-DOC-000001', 'KRS-DOC-000018')
    """

    conn = get_connection()

    try:
        cursor = conn.cursor()
        
        # Retrieve the latest document_id from the documents table
        cursor.execute(
            "SELECT document_id FROM documents ORDER BY document_id DESC LIMIT 1"
        )
        result = cursor.fetchone()
        
        if result is None:
            # Table is empty, return the first document ID
            return "KRS-DOC-000001"
        
        latest_id = result[0]
        
        # Extract the numeric portion from the latest document ID
        # Format is KRS-DOC-XXXXXX, so extract the last 6 digits
        numeric_part = int(latest_id.split('-')[-1])
        
        # Increment by one and format with zero padding
        next_number = numeric_part + 1
        next_id = f"KRS-DOC-{next_number:06d}"
        
        return next_id
    
    finally:
        cursor.close()
        conn.close()
