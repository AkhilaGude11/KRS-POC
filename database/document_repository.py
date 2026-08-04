from .postgresql import get_connection
from .document_id_generator import get_next_document_id


def insert_document(document_name, tier, source):
    """
    Insert a new document into the documents table.
    
    Args:
        document_name (str): The name of the document
        tier (str): The tier level ('Universal', 'Enterprise', or 'Team')
        source (str): The source of the document
    
    Returns:
        str: The generated document_id
    """
    conn = get_connection()
    
    try:
        cursor = conn.cursor()
        
        # Generate the next document ID
        document_id = get_next_document_id()
        
        # Insert the document into the documents table
        cursor.execute(
            "INSERT INTO documents (document_id, document_name, tier, source) VALUES (%s, %s, %s, %s)",
            (document_id, document_name, tier, source)
        )
        
        # Commit the transaction
        conn.commit()
        
        return document_id
    
    finally:
        cursor.close()
        conn.close()


def get_document_by_name(document_name):
    """
    Retrieve a document ID by document name.
    
    Args:
        document_name (str): The name of the document to search for
    
    Returns:
        str: The document_id if found, None otherwise
    """
    conn = get_connection()
    
    try:
        cursor = conn.cursor()
        
        # Query for the document by name
        cursor.execute(
            "SELECT document_id FROM documents WHERE document_name = %s",
            (document_name,)
        )
        result = cursor.fetchone()
        
        if result is None:
            return None
        
        return result[0]
    
    finally:
        cursor.close()
        conn.close()


def get_document_by_id(document_id):
    """
    Retrieve document details by document ID.

    Args:
        document_id (str): The document ID to search for

    Returns:
        dict: Document fields if found, None otherwise
    """
    conn = get_connection()

    try:
        cursor = conn.cursor()

        cursor.execute(
            "SELECT document_id, document_name, tier, source FROM documents WHERE document_id = %s",
            (document_id,)
        )
        result = cursor.fetchone()

        if result is None:
            return None

        return {
            "document_id": result[0],
            "document_name": result[1],
            "tier": result[2],
            "source": result[3],
        }

    finally:
        cursor.close()
        conn.close()
