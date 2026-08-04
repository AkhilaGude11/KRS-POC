import hashlib


def generate_checksum(file_path):
    """
    Generate a SHA-256 checksum for a file.
    
    Args:
        file_path (str): Path to the file
    
    Returns:
        str: SHA-256 checksum as a hexadecimal string
    """
    sha256_hash = hashlib.sha256()
    
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(4096), b""):
            sha256_hash.update(chunk)
    
    return sha256_hash.hexdigest()
