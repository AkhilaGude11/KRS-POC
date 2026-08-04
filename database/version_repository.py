from .postgresql import get_connection
from .staleness_repository import clear_source_staleness
from .version_id_generator import generate_version_id

def get_next_version_number(document_id,conn):
    """
    Get the next version number for a document.
    
    Args:
        document_id (str): The document ID
    
    Returns:
        int: The next version number (1 if no versions exist, otherwise MAX(version_number) + 1)
    """
    

    try:
        cursor = conn.cursor()
        
        # Query for the maximum version number
        cursor.execute(
            "SELECT MAX(version_number) FROM document_versions WHERE document_id = %s",
            (document_id,)
        )
        result = cursor.fetchone()
        
        max_version = result[0]
        
        if max_version is None:
            return 1
        
        return max_version + 1
    
    finally:
        cursor.close()


def get_version_by_id(version_id):
    """
    Retrieve version details by version ID.
    
    Args:
        version_id (str): The version ID
    
    Returns:
        dict: Dictionary containing version details (is_current, created_at) or None if not found
    """
    conn = get_connection()
    
    try:
        cursor = conn.cursor()
        
        # Query for version details
        cursor.execute(
            """
            SELECT is_current, created_at
            FROM document_versions
            WHERE version_id = %s
            """,
            (version_id,),
        )
        result = cursor.fetchone()
        
        if result is None:
            return None
        
        return {
            "is_current": result[0],
            "created_at": result[1],
        }
    
    finally:
        cursor.close()
        conn.close()


def insert_document_version(document_id, checksum):
    """
    Insert a new document version into the document_versions table.
    
    Args:
        document_id (str): The document ID
        checksum (str): The checksum of the document version
    
    Returns:
        str: The generated version_id
    """
    conn = get_connection()
    
    try:
        cursor = conn.cursor()
        
        # Generate new version ID
        version_id = generate_version_id(conn)
        
        # Get the next version number
        version_number = get_next_version_number(document_id,conn)
        
        # Update existing versions to set is_current = FALSE
        cursor.execute(
            "UPDATE document_versions SET is_current = FALSE WHERE document_id = %s",
            (document_id,)
        )
        
        # Insert new version
        cursor.execute(
            "INSERT INTO document_versions (version_id, document_id, version_number, checksum, is_current) VALUES (%s, %s, %s, %s, TRUE)",
            (version_id, document_id, version_number, checksum)
        )
        
        # Commit the transaction
        conn.commit()

        # FDD §7.5 — re-ingestion clears active staleness on projection update
        clear_source_staleness(document_id)
        
        return version_id
    
    finally:
        cursor.close()
        conn.close()
